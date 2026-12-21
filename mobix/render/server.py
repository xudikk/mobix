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
    repo = Path(__file__).resolve().parents[2] / "client" / "build"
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


async def _serve(main: Callable[[Page], Any], host: str, port: int, assets_dir: str,
                 launch: bool, ready: Callable[[int], None] | None) -> None:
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
            if launch and not done.done():
                done.set_result(None)       # the preview window was closed: stop

    server = await asyncio.start_server(handle, host, port)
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
            if not done.done():
                done.set_result(None)
        clients.append(asyncio.create_task(watch()))
    try:
        if launch:
            await done
        else:
            await asyncio.Future()
    finally:
        server.close()
        if proc is not None and proc.poll() is None:
            proc.terminate()


def run(main: Callable[[Page], Any], view: Any = None, port: int = 0, host: str | None = None,
        assets_dir: str = "assets", ready: Callable[[int], None] | None = None, **_: Any) -> None:
    """Start the app: listen, open the client window and serve it until it closes."""
    launch = os.environ.get("MOBIX_NO_LAUNCH") != "1"
    try:
        asyncio.run(_serve(main, host or "127.0.0.1", port, assets_dir, launch, ready))
    except KeyboardInterrupt:
        pass


def available() -> bool:
    return client_path() is not None


__all__ = ["run", "available", "client_path", "PROTOCOL", "sys"]
