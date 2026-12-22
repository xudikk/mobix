"""The preview in a browser window, for computers where Mobix's own window can't open.

Windows' Smart App Control (and the app rules of some companies and schools) stops programs without
a signature, and mobix_client.exe has none. A browser is signed, so there the same Flutter client,
built for the web, is shown in an app window of Microsoft Edge or Chrome: no tabs, no address bar.
It is also the way out when the window's download is missing for a system.

The page is served by this computer to this computer only:

* it opens with a key that works once (``/_mobix/open/<key>``) and turns into a cookie JavaScript can't read;
* the WebSocket needs that cookie, and must come from this very page (``Origin`` and ``Host`` are
  checked), so another website open in the browser can't reach the app, also not by DNS rebinding;
* everything else about the connection is the same as for the window: the messages in wire.py.
"""

from __future__ import annotations

import asyncio
import hmac
import os
import secrets
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

BASE = "/_mobix/"
MAX_FRAME = 9 * 1024 * 1024      # a little more than the largest message server.py takes
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json",
         ".css": "text/css; charset=utf-8", ".wasm": "application/wasm", ".png": "image/png", ".ttf": "font/ttf",
         ".otf": "font/otf", ".bin": "application/octet-stream", ".frag": "application/octet-stream"}


class BrowserPage:
    """The files of the web client and the way in, for one run of ``runserver``."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.port = 0
        self.secret = secrets.token_urlsafe(32)
        self.keys: set[str] = set()      # unused ways in
        self.loads = 0                   # how often the page was opened (F5 counts)
        self.open = 0                    # how many windows are connected now

    def address(self) -> str:
        """A new address that lets one browser in, once."""
        key = secrets.token_urlsafe(24)
        self.keys.add(key)
        return f"http://127.0.0.1:{self.port}{BASE}open/{key}"

    @property
    def cookie(self) -> str:
        return f"mobix_{self.port}"      # cookies don't know ports: two projects must not swap theirs

    def _allowed(self, headers: dict[str, str]) -> bool:
        cookies = dict(p.strip().partition("=")[::2] for p in headers.get("cookie", "").split(";"))
        return hmac.compare_digest(cookies.get(self.cookie, "").encode(), self.secret.encode())

    def _reply(self, status: str, body: bytes = b"", kind: str = "text/plain; charset=utf-8",
               *more: str) -> bytes:
        policy = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                  "img-src * data: blob:; font-src 'self' data: https:; "
                  f"connect-src 'self' ws://127.0.0.1:{self.port} data: blob: https: http:; worker-src 'self' blob:; "
                  "frame-ancestors 'none'; base-uri 'self'; form-action 'none'")
        lines = [f"HTTP/1.1 {status}", f"Content-Type: {kind}", f"Content-Length: {len(body)}",
                 "Cache-Control: no-store", "X-Content-Type-Options: nosniff", "Referrer-Policy: no-referrer",
                 "Cross-Origin-Resource-Policy: same-origin", f"Content-Security-Policy: {policy}",
                 "Connection: close", *more]
        return ("\r\n".join(lines) + "\r\n\r\n").encode() + body

    async def answer(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, method: str, path: str,
                     headers: dict[str, str], address: str) -> "tuple[WebSocketReader, WebSocketWriter] | None":
        """Answer one request. A WebSocket that may talk to the app comes back as its two ends."""
        path = path.split("?")[0]
        here = f"127.0.0.1:{self.port}"
        if address not in ("127.0.0.1", "::1") or headers.get("host") != here or method != "GET":
            writer.write(self._reply("403 Forbidden", b"Only for the browser on this computer."))
        elif path.startswith(BASE + "open/"):
            key = path[len(BASE) + 5:]
            if key in self.keys:
                self.keys.discard(key)
                writer.write(self._reply("302 Found", b"", "text/plain", f"Location: {BASE}",
                                         f"Set-Cookie: {self.cookie}={self.secret}; Path={BASE}; HttpOnly; SameSite=Strict"))
            else:
                writer.write(self._reply("403 Forbidden", b"This address worked once. Run runserver again for a new one."))
        elif not self._allowed(headers):
            writer.write(self._reply("403 Forbidden", b"Open the preview with: python manage.py runserver"))
        elif path == BASE + "ws":
            key = headers.get("sec-websocket-key", "")
            if headers.get("origin") != f"http://{here}" or not key or headers.get("upgrade", "").lower() != "websocket":
                writer.write(self._reply("403 Forbidden"))
            else:
                from ..realtime import accept_key

                writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                              f"Sec-WebSocket-Accept: {accept_key(key)}\r\n\r\n").encode())
                await writer.drain()
                ws = WebSocketWriter(writer)
                return WebSocketReader(reader, ws), ws
        else:
            name = path[len(BASE):] or "index.html"
            f = (self.root / name).resolve()
            if name == "index.html":
                self.loads += 1
            if self.root in f.parents and f.is_file():
                body = await asyncio.to_thread(f.read_bytes)
                writer.write(self._reply("200 OK", body, TYPES.get(f.suffix, "application/octet-stream")))
            else:
                writer.write(self._reply("404 Not Found"))
        await writer.drain()
        return None


class WebSocketWriter:
    """Looks like a StreamWriter; every write is one binary message."""

    def __init__(self, writer: asyncio.StreamWriter) -> None:
        self._w = writer

    def write(self, data: bytes) -> None:
        from ..realtime import OP_BIN, encode_frame

        self._w.write(encode_frame(OP_BIN, data, mask=False))

    def control(self, op: int, data: bytes) -> None:
        from ..realtime import encode_frame

        if not self._w.is_closing():
            self._w.write(encode_frame(op, data[:125], mask=False))

    async def drain(self) -> None:
        await self._w.drain()

    def is_closing(self) -> bool:
        return self._w.is_closing()

    def close(self) -> None:
        from ..realtime import OP_CLOSE

        self.control(OP_CLOSE, b"\x03\xe8")
        self._w.close()


class WebSocketReader:
    """The bytes inside a browser's messages, read like a socket (``readexactly``)."""

    def __init__(self, reader: asyncio.StreamReader, writer: WebSocketWriter) -> None:
        self._r = reader
        self._w = writer
        self._have = bytearray()

    async def _more(self) -> None:
        from ..realtime import OP_CLOSE, OP_PING, OP_PONG, _mask

        b1, b2 = await self._r.readexactly(2)
        op, n = b1 & 0x0F, b2 & 0x7F
        if n == 126:
            (n,) = struct.unpack("!H", await self._r.readexactly(2))
        elif n == 127:
            (n,) = struct.unpack("!Q", await self._r.readexactly(8))
        if n > MAX_FRAME or not b2 & 0x80:       # a browser always masks
            raise ConnectionError("a WebSocket message that doesn't fit")
        key = await self._r.readexactly(4)
        data = _mask(await self._r.readexactly(n), key)
        if op == OP_CLOSE:
            raise ConnectionError("closed")
        if op == OP_PING:
            self._w.control(OP_PONG, data)
        elif op != OP_PONG:
            self._have += data

    async def readexactly(self, n: int) -> bytes:
        while len(self._have) < n:
            await self._more()
        out = bytes(self._have[:n])
        del self._have[:n]
        return out


# ---------------------------------------------------------------- the browser
def browsers() -> list[tuple[str, str]]:
    """(name, program) of the browsers here that can show a page as an app window. Edge first: it is on every Windows."""
    if os.name == "nt":
        roots = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432", "LOCALAPPDATA")]
        found = [(name, os.path.join(root, *sub)) for name, sub in (
            ("Microsoft Edge", ("Microsoft", "Edge", "Application", "msedge.exe")),
            ("Google Chrome", ("Google", "Chrome", "Application", "chrome.exe"))) for root in roots if root]
        found += [(name, p) for name, exe in (("Microsoft Edge", "msedge.exe"), ("Google Chrome", "chrome.exe"))
                  if (p := _registered(exe))]
        found = [b for b in found if os.path.isfile(b[1])]
        found.sort(key=lambda b: b[0] != "Microsoft Edge")
    elif sys.platform == "darwin":
        found = [(name, p) for name in ("Google Chrome", "Microsoft Edge")
                 for root in ("/Applications", os.path.expanduser("~/Applications"))
                 if os.path.isfile(p := f"{root}/{name}.app/Contents/MacOS/{name}")]
    else:
        found = [(name, p) for name, exe in (("Google Chrome", "google-chrome"), ("Google Chrome", "google-chrome-stable"),
                                             ("Microsoft Edge", "microsoft-edge"), ("Chromium", "chromium"),
                                             ("Chromium", "chromium-browser")) if (p := shutil.which(exe))]
    seen: set[str] = set()
    return [b for b in found if b[0] not in seen and not seen.add(b[0])]      # type: ignore[func-returns-value]


def _registered(exe: str) -> str | None:
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            return winreg.QueryValue(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
        except OSError:
            pass
    return None


def open_window(page: BrowserPage, size: tuple[int, int]) -> tuple[str, subprocess.Popen | None]:
    """Show the page in an app window. Returns the browser's name ("" when none could be started) and its process."""
    for name, exe in browsers():
        # A profile of its own: no extensions, no sign-in, and the window never becomes a tab of an open browser.
        profile = Path.home() / ".mobix" / "browser" / name.split()[-1].lower()
        args = [exe, f"--app={page.address()}", f"--user-data-dir={profile}", f"--window-size={size[0]},{size[1]}",
                "--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--disable-extensions",
                "--disable-sync", "--disable-component-update",
                # a save must show at once, also while the editor covers the window
                "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                *os.environ.get("MOBIX_BROWSER_ARGS", "").split()]
        try:
            profile.mkdir(parents=True, exist_ok=True)
            return name, subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
        except OSError:
            continue
    import webbrowser

    try:
        return ("your browser" if webbrowser.open(page.address()) else ""), None
    except Exception:
        return "", None


def why(error: OSError | int | None) -> str:
    """Why Mobix's own window did not open, in words. ``error``: from starting it, its exit code, None: no answer."""
    name = "mobix_client.exe" if os.name == "nt" else "mobix_client"
    if isinstance(error, OSError):
        code = getattr(error, "winerror", None)
        if code is not None and (4550 <= code <= 4562 or code == 1260):     # Smart App Control, App Control, AppLocker
            return f"Windows blocked Mobix's own window ({name} has no signature)"
        if code in (225, 226):
            return f"The antivirus blocked Mobix's own window ({name})"
        return f"Mobix's own window could not start ({error.strerror or error})"
    if error is None:
        return "Mobix's own window did not open in time"
    code = error & 0xFFFFFFFF
    if os.name == "nt" and code in (0xC0E90002, 0xC0000428, 0xC0000022):    # a DLL next to it was refused
        return f"Windows blocked Mobix's own window (a file of {name} has no signature)"
    return f"Mobix's own window closed before it opened (code {f'0x{code:08X}' if code > 255 else error})"


__all__ = ["BrowserPage", "WebSocketReader", "WebSocketWriter", "browsers", "open_window", "why", "BASE"]
