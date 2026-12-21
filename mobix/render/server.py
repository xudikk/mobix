"""Runs a Mobix app with its own Flutter client.

Python listens on a local socket and starts the client (the preview window on a
computer, the app itself on a phone). The client connects, says hello, and from
then on Python sends patches and the client sends events. Nothing else is
installed or downloaded for this: the wire format is in mobix/render/wire.py.
"""

from __future__ import annotations

import asyncio
import logging
import os
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from .page import Page, Session
from .wire import decode

log = logging.getLogger("mobix.render")

PROTOCOL = 1


def client_path() -> Path | None:
    """The desktop client: MOBIX_CLIENT, a downloaded one in ~/.mobix/client, or a local build."""
    env = os.environ.get("MOBIX_CLIENT")
    if env:
        p = Path(env)
        return p if p.exists() else None
    from .. import __version__

    exe = "mobix_client.exe" if os.name == "nt" else "mobix_client"
    system = platform.system().lower()
    candidates = [Path.home() / ".mobix" / "client" / __version__ / exe,
                  Path.home() / ".mobix" / "client" / __version__ / "mobix_client.app" / "Contents" / "MacOS" /
                  "mobix_client"]
    repo = Path(__file__).resolve().parents[1] / "client" / "build"
    if system == "linux":
        candidates += sorted(repo.glob("linux/*/release/bundle/mobix_client"))
    elif system == "windows":
        candidates += sorted(repo.glob("windows/*/runner/Release/mobix_client.exe"))
    elif system == "darwin":
        candidates += sorted(repo.glob("macos/Build/Products/Release/mobix_client.app/Contents/MacOS/mobix_client"))
    for c in candidates:
        if c.exists():
            return c
    found = shutil.which("mobix_client")
    return Path(found) if found else None


RELEASES = "https://github.com/xudikk/mobix/releases/download"


def _asset() -> str | None:
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "linux" and machine in ("x86_64", "amd64"):
        return "mobix-client-linux-x64.tar.gz"
    if system == "windows":
        return "mobix-client-windows-x64.zip"
    if system == "darwin":
        return "mobix-client-macos.zip"
    return None


def ensure_client(quiet: bool = False) -> Path | None:
    """The desktop client, downloaded once from the GitHub Release of this Mobix version if needed."""
    found = client_path()
    if found is not None:
        return found
    asset = _asset()
    if asset is None or os.environ.get("MOBIX_NO_DOWNLOAD") == "1":
        return None
    import io
    import ssl
    import tarfile
    import urllib.request
    import zipfile

    from .. import __version__

    dest = Path.home() / ".mobix" / "client" / __version__
    url = f"{RELEASES}/v{__version__}/{asset}"
    if not quiet:
        print(f"  Downloading the Mobix preview window ({asset}), once...", flush=True)
    try:
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            ctx = ssl.create_default_context()
        with urllib.request.urlopen(url, timeout=60, context=ctx) as res:
            data = res.read()
        dest.mkdir(parents=True, exist_ok=True)
        if asset.endswith(".tar.gz"):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                tar.extractall(dest, filter="data")
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                z.extractall(dest)
        for exe in (dest / "mobix_client", dest / "mobix_client.app" / "Contents" / "MacOS" / "mobix_client"):
            if exe.exists():
                exe.chmod(0o755)
    except Exception as exc:  # offline, or this version has no client yet: Flet draws the app instead
        if not quiet:
            print(f"  (download failed: {exc})", flush=True)
        return None
    return client_path()


def _mark(what: str) -> None:
    """A line in Android's log (logcat) at the steps of start-up, to measure them."""
    if sys.platform == "android":
        print(f"mobix: {what}", flush=True)


async def _serve(main: Callable[[Page], Any], host: str, port: int, assets_dir: str,
                 launch: bool, ready: Callable[[int], None] | None, stay: bool = False) -> None:
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    clients: list[asyncio.Task] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def send(data: bytes) -> None:
            if loop.is_closed():
                return
            try:
                in_loop = asyncio.get_running_loop() is loop
            except RuntimeError:
                in_loop = False
            if in_loop:
                writer.write(data)
            else:
                loop.call_soon_threadsafe(writer.write, data)

        async def read_msg() -> Any:
            head = await reader.readexactly(4)
            (n,) = struct.unpack(">I", head)
            return decode(await reader.readexactly(n))

        try:
            hello = await read_msg()
            if not (isinstance(hello, list) and hello and hello[0] == "hello"):
                writer.close()
                return
            info = hello[1] if len(hello) > 1 and isinstance(hello[1], dict) else {}
            session = Session(send, loop, info)
            session.page.assets_dir = os.path.abspath(assets_dir)
            try:
                main(session.page)
            except Exception:
                log.exception("The app failed to start")
            session.flush()
            _mark("first page sent")
            while True:
                msg = await read_msg()
                if isinstance(msg, list) and msg:
                    session.handle(msg)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass
            if launch and not stay and not done.done():
                done.set_result(None)       # the preview window was closed: stop

    server = await asyncio.start_server(handle, host, port)
    _mark("python listening")
    real_port = server.sockets[0].getsockname()[1]
    if ready:
        ready(real_port)
    proc = None
    if launch:
        exe = client_path()
        if exe is None:
            raise FileNotFoundError("Mobix client not found")
        args = [str(exe), "--server", f"127.0.0.1:{real_port}", "--assets", os.path.abspath(assets_dir)]
        proc = subprocess.Popen(args)

        async def watch() -> None:
            while proc.poll() is None:
                await asyncio.sleep(0.3)
            if not stay and not done.done():
                done.set_result(None)
        clients.append(asyncio.create_task(watch()))
    try:
        if launch and not stay:
            await done
        else:
            await asyncio.Future()
    finally:
        server.close()
        if proc is not None and proc.poll() is None:
            proc.terminate()


def run(main: Callable[[Page], Any], view: Any = None, port: int = 0, host: str | None = None,
        assets_dir: str = "assets", ready: Callable[[int], None] | None = None, phones: bool = False,
        **_: Any) -> None:
    """Start the app: listen, open the client window and serve it until it closes.

    ``phones=True`` (``mobix runserver --phone``) also serves Mobix Preview on phones in the
    same Wi-Fi, and keeps running when the window closes (Ctrl+C stops it).
    """
    launch = os.environ.get("MOBIX_NO_LAUNCH") != "1" and (not phones or os.environ.get("MOBIX_WINDOW", "1") == "1")
    try:
        asyncio.run(_serve(main, host or "127.0.0.1", port, assets_dir, launch, ready, stay=phones))
    except KeyboardInterrupt:
        pass


def available() -> bool:
    return client_path() is not None


__all__ = ["run", "available", "client_path", "ensure_client", "PROTOCOL"]
