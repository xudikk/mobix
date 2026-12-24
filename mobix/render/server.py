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

from .browser import BASE, BrowserPage, open_window, why
from .page import Page, Session
from .wire import decode, frame

log = logging.getLogger("mobix.render")

PROTOCOL = 1

# A client message is an event: a few bytes, a long text at most. Anything bigger is refused,
# so a stranger on the Wi-Fi can't make Python allocate gigabytes with one 4-byte header.
MAX_MESSAGE = 8 * 1024 * 1024
HELLO_TIMEOUT = 10.0
WINDOW_TIMEOUT = 25.0         # Mobix's own window says hello within a second or two; an antivirus can look at it first
BROWSER_TIMEOUT = 40.0


_CODE = "abcdefghjkmnpqrstuvwxyz23456789"   # no 0/o, 1/l/i: easy to type from the screen


def new_token(length: int = 10) -> str:
    """A random pairing code the client must show before it gets the app (about 50 bits)."""
    import secrets     # here, not at the top: an APK gets its code from Android and skips this import

    return "".join(secrets.choice(_CODE) for _ in range(length))


def token_ok(expected: str | None, hello: dict) -> bool:
    if not expected:
        return True
    given = hello.get("token")
    if not isinstance(given, str) or len(given) != len(expected):
        return False
    diff = 0                     # constant time: every character is compared, whatever matches
    for a, b in zip(given, expected):
        diff |= ord(a) ^ ord(b)
    return diff == 0


def project_token(project: str | os.PathLike, new: bool = False) -> str:
    """The pairing code of a project, kept on this computer: the phone finds the app again after
    `runserver` is stopped and started, without scanning the QR code each time."""
    import hashlib

    name = hashlib.sha256(os.path.normcase(os.path.abspath(project)).encode()).hexdigest()[:20]
    f = Path.home() / ".mobix" / "pairing" / name
    try:
        if not new:
            code = f.read_text().strip()
            if len(code) == 10 and all(c in _CODE for c in code):
                return code
    except OSError:
        pass
    code = new_token()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(code)
        f.chmod(0o600)
    except OSError:
        pass
    return code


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


def _download(asset: str, dest: Path, what: str, quiet: bool) -> str | None:
    """Unpack a file of this version's GitHub Release into ``dest``. Returns why it did not work, or None."""
    import tarfile
    import zipfile

    from .. import __version__
    from .._download import fetch_archive, replace, rmtree

    tmp = dest.with_name(f".{dest.name}-download")
    url = f"{RELEASES}/v{__version__}/{asset}"
    if not quiet:
        print(f"  Downloading {what} ({asset}), once...", flush=True)
    try:
        rmtree(tmp)
        archive = fetch_archive(url, tmp / asset, what[0].upper() + what[1:], quiet=quiet)
        out = tmp / "client"         # moved into place when complete: never half a client
        if asset.endswith(".tar.gz"):
            with tarfile.open(archive, mode="r:gz") as tar:
                tar.extractall(out, filter="data")
        else:
            with zipfile.ZipFile(archive) as z:
                z.extractall(out)
        for exe in (out / "mobix_client", out / "mobix_client.app" / "Contents" / "MacOS" / "mobix_client"):
            if exe.exists():
                exe.chmod(0o755)
        replace(out, dest)
        rmtree(tmp)
    except Exception as exc:
        if getattr(exc, "code", None) == 404 or "404" in str(exc):
            return f"Mobix {__version__} was released without {asset}"
        return f"{asset} could not be downloaded: {exc}"
    return None


def get_client(quiet: bool = False) -> tuple[Path | None, str]:
    """The desktop client, downloaded once from the GitHub Release of this Mobix version if needed.

    Without one, the second value says why: the caller goes on with the browser window."""
    from .. import __version__

    found = client_path()
    if found is not None:
        return found, ""
    asset = _asset()
    if asset is None:
        return None, f"Mobix has no window of its own for {platform.system()} on {platform.machine()}"
    if os.environ.get("MOBIX_NO_DOWNLOAD") == "1":
        return None, "Mobix's own window is not downloaded (MOBIX_NO_DOWNLOAD=1)"
    problem = _download(asset, Path.home() / ".mobix" / "client" / __version__, "the Mobix preview window", quiet)
    found = client_path()
    if found is None and not problem:        # an antivirus can take the program out of the folder
        problem = f"Mobix's own window disappeared after it was unpacked from {asset} (an antivirus?)"
    return found, problem or ""


def ensure_client(quiet: bool = False) -> Path | None:
    found, problem = get_client(quiet)
    if problem and not quiet:
        print(f"  ({problem})", flush=True)
    return found


def web_client_path() -> Path | None:
    """The folder of the client built for browsers: MOBIX_WEB_CLIENT, a downloaded one, or a local build."""
    from .. import __version__

    env = os.environ.get("MOBIX_WEB_CLIENT")
    places = [Path(env)] if env else [Path.home() / ".mobix" / "client" / f"{__version__}-web",
                                      Path(__file__).resolve().parents[1] / "client" / "build" / "web"]
    return next((p for p in places if (p / "main.dart.js").is_file()), None)


def get_web_client(quiet: bool = False) -> tuple[Path | None, str]:
    """The browser client, downloaded once when it is needed for the first time, or why there is none."""
    from .. import __version__

    found = web_client_path()
    if found is not None:
        return found, ""
    if os.environ.get("MOBIX_NO_DOWNLOAD") == "1":
        return None, "the browser preview is not downloaded (MOBIX_NO_DOWNLOAD=1)"
    problem = _download("mobix-client-web.zip", Path.home() / ".mobix" / "client" / f"{__version__}-web",
                        "the Mobix preview for the browser", quiet)
    return web_client_path(), problem or ""


def _mark(what: str) -> None:
    """A line in Android's log (logcat) at the steps of start-up, to measure them."""
    if sys.platform == "android":
        print(f"mobix: {what}", flush=True)


PHONE_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>:root{{color-scheme:light dark}}body{{font:17px/1.5 system-ui,sans-serif;max-width:26rem;margin:0 auto;padding:2rem 1.25rem}}
a.b{{display:block;text-align:center;padding:.95rem;border-radius:.9rem;text-decoration:none;font-weight:600;margin:.75rem 0;
background:#4f46e5;color:#fff}}a.s{{background:none;color:inherit;border:1px solid #8888}}small{{opacity:.75}}</style>
<h1>{title}</h1>{body}</html>"""


def phone_page(path: str, host: str, token: str | None, version: str) -> tuple[int, str]:
    """What the phone's browser shows at the address in the QR code: the way into Mobix Preview.

    Any camera app opens an http:// link, while many ignore mobix://. That this page loads at all
    also proves that the Wi-Fi, the address and the firewall are fine.
    """
    import html
    import re

    if not re.fullmatch(r"[\w.\-]{1,253}(:\d{1,5})?", host):
        return 400, PHONE_PAGE.format(title="Mobix", body="<p>Bad request.</p>")
    code = path.split("?")[0].strip("/")
    if not token_ok(token, {"token": code}):
        return 403, PHONE_PAGE.format(title="Mobix is here", body="<p>The computer answers, but the code after the / is "
                                      "missing or old. Scan the QR code in the terminal again.</p>")
    target = html.escape(f"{host}/{code}", quote=True)
    apk = html.escape(f"{RELEASES}/v{version}/mobix-preview.apk", quote=True)
    return 200, PHONE_PAGE.format(title="Your phone reached the computer", body=(
        f'<a class="b" href="intent://{target}#Intent;scheme=mobix;package=dev.mobix.preview;end">Open the app</a>'
        f'<a class="b s" href="{apk}">Install Mobix Preview (once)</a>'
        "<p><small>If nothing opens, install Mobix Preview first. If Android says that the app was not installed, "
        "remove the old Mobix Preview from the phone and install it again.</small></p>"
        f"<p><small>Or type this address in Mobix Preview:<br><b>{target}</b></small></p>"))


async def _read_head(reader: asyncio.StreamReader, first: bytes) -> tuple[str, str, dict[str, str]] | None:
    """Method, path and headers of an HTTP request whose first bytes are already read."""
    try:
        head = first + await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), HELLO_TIMEOUT)
    except (asyncio.TimeoutError, asyncio.LimitOverrunError):
        return None
    lines = head.decode("latin-1").split("\r\n")
    method, path = (lines[0].split(" ") + ["/", ""])[:2]
    return method, path, {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:]) if k}


async def _answer_http(writer: asyncio.StreamWriter, method: str, path: str, host: str, token: str | None) -> None:
    from .. import __version__

    if path.startswith("/favicon"):
        status, page = 404, ""
    else:
        status, page = phone_page(path, host, token, __version__)
    body = page.encode()
    writer.write(f"HTTP/1.1 {status} {'OK' if status == 200 else 'No'}\r\nContent-Type: text/html; charset=utf-8\r\n"
                 f"Content-Length: {len(body)}\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n"
                 "Connection: close\r\n\r\n".encode() + (b"" if method == "HEAD" else body))
    await writer.drain()


async def _answer_job(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, token: str | None,
                      job: Callable[[str], str]) -> None:
    """Android woke the app without a screen (SyncJob.kt) and asks for work: "JOB <code> <what>", one word back."""
    line = (await asyncio.wait_for(reader.readline(), HELLO_TIMEOUT)).decode("ascii", "replace").split()
    if len(line) != 2 or not token_ok(token, {"token": line[0]}):
        return
    try:
        answer = await asyncio.to_thread(job, line[1])
    except Exception:
        log.exception("Work in the background failed")
        answer = "done"
    writer.write(answer.encode() + b"\n")
    await writer.drain()


async def _serve(main: Callable[[Page], Any], host: str, port: int, assets_dir: str,
                 launch: bool, ready: Callable[[int], None] | None, stay: bool = False,
                 token: str | None = None, prepare: Callable[[], Any] | None = None,
                 watch_phones: Callable[[str, str, str], None] | None = None, browser: str | None = None,
                 size: tuple[int, int] = (460, 960), job: Callable[[str], str] | None = None) -> None:
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    tasks: list[asyncio.Task] = []
    writers: list[Any] = []
    page: BrowserPage | None = None      # the client in a browser window, once it is needed
    window_opened = asyncio.Event()      # some window of this computer said hello

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def send(data: bytes) -> None:
            if loop.is_closed() or writer.is_closing():
                return
            try:
                in_loop = asyncio.get_running_loop() is loop
            except RuntimeError:
                in_loop = False
            if in_loop:
                writer.write(data)
            else:
                loop.call_soon_threadsafe(_write_open, writer, data)

        async def read_msg(head: bytes | None = None) -> Any:
            head = head or await reader.readexactly(4)
            (n,) = struct.unpack(">I", head)
            if n > MAX_MESSAGE:
                raise ConnectionError(f"message of {n} bytes refused")
            return decode(await reader.readexactly(n))

        session: Session | None = None
        peer = writer.get_extra_info("peername")
        address = peer[0] if peer else "?"
        phone = in_browser = False
        try:
            try:
                first = await asyncio.wait_for(reader.readexactly(4), HELLO_TIMEOUT)
                if job is not None and first == b"JOB ":        # as a length it would be far over MAX_MESSAGE
                    return await _answer_job(reader, writer, token, job)
                if (stay or page is not None) and first in (b"GET ", b"HEAD"):
                    head = await _read_head(reader, first)
                    if head is None:
                        return
                    method, path, headers = head
                    if page is not None and path.startswith(BASE):       # the preview window in a browser
                        ends = await page.answer(reader, writer, method, path, headers, address)
                        if ends is None:
                            return
                        reader, writer = ends        # type: ignore[assignment]
                        in_browser, first = True, None
                    elif stay:                       # a phone's browser: the address from the QR code
                        if watch_phones:
                            watch_phones("browser", address, "")
                        await _answer_http(writer, method, path, headers.get("host", ""), token)
                        return
                    else:
                        return
                hello = await asyncio.wait_for(read_msg(first), HELLO_TIMEOUT)
            except (asyncio.TimeoutError, ValueError, IndexError, UnicodeDecodeError, struct.error):
                return
            if not (isinstance(hello, list) and hello and hello[0] == "hello"):
                return
            info = hello[1] if len(hello) > 1 and isinstance(hello[1], dict) else {}
            if not in_browser and not token_ok(token, info):     # the browser showed its cookie already
                log.debug("Refused a client without the right token from %s", peer)
                print(f"  ! Refused a connection from {address}: wrong or missing pairing code.", flush=True)
                writer.write(frame(["x", "code"]))      # Mobix Preview says so on the phone
                await writer.drain()
                return
            if info.get("protocol", PROTOCOL) != PROTOCOL:
                from .. import __version__
                print(f"  ! {address} has a Mobix Preview that doesn't fit Mobix {__version__}: install the one of "
                      "this version.", flush=True)
                writer.write(frame(["x", "version", __version__]))
                await writer.drain()
                return
            phone = bool(info.get("remote")) and not in_browser
            if in_browser and page is not None:
                page.open += 1
            if not phone:
                window_opened.set()
            writers.append(writer)
            if phone and watch_phones:
                watch_phones("connected", address, str(info.get("device") or info.get("platform") or ""))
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
        except (asyncio.IncompleteReadError, ConnectionError, ValueError, IndexError, UnicodeDecodeError):
            pass
        finally:
            if session is not None:
                session.close()
                if phone and watch_phones:
                    watch_phones("left", address, "")
            try:
                writer.close()
            except Exception:
                pass
            if session is not None and in_browser and page is not None:
                page.open -= 1
                if launch and not stay and await _really_closed(page) and not done.done():
                    done.set_result(None)
            elif session is not None and launch and not stay and not done.done():
                done.set_result(None)       # the preview window was closed: stop

    server = await asyncio.start_server(handle, host, port)
    _mark("python listening")
    real_port = server.sockets[0].getsockname()[1]
    if ready:
        ready(real_port)
    procs: list[subprocess.Popen] = []

    async def in_browser_window(reason: str) -> None:
        """The client in a browser window: Mobix's own window is blocked, missing, or not wanted (--web)."""
        nonlocal page
        root, problem = await asyncio.to_thread(get_web_client)
        if root is None:
            print(f"  ! {reason + ', and ' if reason else ''}{problem}.\n    Check the internet connection and run it "
                  "again, or use your phone: python manage.py runserver --phone --no-window", flush=True)
            if not stay and not done.done():
                done.set_result(None)
            return
        page = BrowserPage(root)
        page.port = real_port
        name, proc = open_window(page, size)
        if proc is not None:
            procs.append(proc)
        if name and reason:
            print(f"  {reason}, so the phone opens in {name} instead.", flush=True)
        try:
            await asyncio.wait_for(window_opened.wait(), BROWSER_TIMEOUT if name else 0.01)
        except asyncio.TimeoutError:
            print(f"  No browser window opened. Open this address in a browser yourself (it works once):\n"
                  f"  {page.address()}", flush=True)

    async def own_window() -> None:
        exe = client_path()
        if exe is None:
            return await in_browser_window("Mobix's own window is not here")
        args = [str(exe), "--server", f"127.0.0.1:{real_port}", "--assets", os.path.abspath(assets_dir)]
        env = dict(os.environ)
        if token:
            env["MOBIX_TOKEN"] = token      # an environment variable, not an argument: `ps` shows arguments
        try:
            proc = _start(args, env)
        except OSError as exc:
            return await in_browser_window(why(exc))
        procs.append(proc)
        started = loop.time()
        while proc.poll() is None:
            if not window_opened.is_set() and loop.time() - started > WINDOW_TIMEOUT:
                proc.terminate()                # hanging at an error message of Windows, most likely
                return await in_browser_window(why(None))
            await asyncio.sleep(0.1 if not window_opened.is_set() else 0.3)
        if not window_opened.is_set():
            return await in_browser_window(why(proc.returncode))
        if not stay and not done.done():
            done.set_result(None)

    if launch:
        tasks.append(asyncio.create_task(own_window() if browser is None else in_browser_window(browser)))
    if watch_phones:
        watch_phones("listening", "", "")
    if prepare is not None:
        # The client is still starting (a phone needs about a second for Flutter): load the
        # project meanwhile, so its connection gets the first screen sooner.
        try:
            prepare()
        except Exception:
            log.exception("Preparing the app failed")
        _mark("app prepared")
    try:
        if launch and not stay:
            await done
        else:
            await asyncio.Future()
    finally:
        server.close()
        for t in tasks:
            t.cancel()
        if page is not None and page.open:      # the page closes its window when the connection ends
            for w in list(writers):
                w.close()
            await asyncio.sleep(0.6)
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()


def _start(args: list[str], env: dict[str, str]) -> subprocess.Popen:
    """Start the window. When Windows refuses one of its files, it ends at once instead of asking with a dialog."""
    if os.name != "nt":
        return subprocess.Popen(args, env=env)
    import ctypes

    kernel = ctypes.windll.kernel32
    old = kernel.SetErrorMode(0x0001 | 0x0002)      # SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX: inherited
    try:
        return subprocess.Popen(args, env=env)
    finally:
        kernel.SetErrorMode(old)


async def _really_closed(page: BrowserPage) -> bool:
    """A browser window went away: closed, or only loaded again (F5)?"""
    loads = page.loads
    await asyncio.sleep(1.5)
    if page.loads > loads:                  # it is loading: give it time to come back
        for _ in range(150):
            if page.open:
                return False
            await asyncio.sleep(0.1)
    return not page.open


def _write_open(writer: asyncio.StreamWriter, data: bytes) -> None:
    if not writer.is_closing():
        writer.write(data)


def run(main: Callable[[Page], Any], view: Any = None, port: int = 0, host: str | None = None,
        assets_dir: str = "assets", ready: Callable[[int], None] | None = None, phones: bool = False,
        prepare: Callable[[], Any] | None = None, watch_phones: Callable[[str, str, str], None] | None = None,
        browser: str | None = None, size: tuple[int, int] = (460, 960), job: Callable[[str], str] | None = None,
        **_: Any) -> None:
    """Start the app: listen, open the client window and serve it until it closes.

    ``phones=True`` (``mobix runserver --phone``) also serves Mobix Preview on phones in the
    same Wi-Fi, and keeps running when the window closes (Ctrl+C stops it).

    When Mobix's own window can't start, the same client opens in a browser window. ``browser``
    skips the own window: "" because it was asked for (``--web``), or the reason to print.
    ``size`` is how big that window starts. ``job`` does what Android asks for while no screen is open.
    """
    launch = os.environ.get("MOBIX_NO_LAUNCH") != "1" and (not phones or os.environ.get("MOBIX_WINDOW", "1") == "1")
    # Every client shows a secret first: the window gets it from here, an APK from its own
    # Android code, Mobix Preview from the QR code or the address `runserver --phone` prints.
    # Without it any other app on the phone, or anyone on the Wi-Fi, could open the app.
    token = os.environ.get("MOBIX_TOKEN") or new_token()
    try:
        asyncio.run(_serve(main, host or "127.0.0.1", port, assets_dir, launch, ready, stay=phones,
                           token=token, prepare=prepare, watch_phones=watch_phones, browser=browser, size=size,
                           job=job))
    except KeyboardInterrupt:
        pass


def available() -> bool:
    return client_path() is not None


__all__ = ["run", "available", "client_path", "ensure_client", "get_client", "get_web_client", "web_client_path", "new_token", "project_token", "PROTOCOL"]
