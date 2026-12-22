"""Real-time messages over WebSocket: live chats, prices, scores, notifications.

    from mobix import realtime

    room = realtime.WebSocket("wss://example.com/ws/chat/")   # one connection for the whole app

    def chat(request):
        room.listen(request, lambda msg: Message.objects.create(text=msg["text"]))
        ...
        room.send({"text": "salom"})       # dicts and lists go as JSON, str as text, bytes as binary

``listen`` calls your function on the UI thread for every message and then redraws that
screen, like ``request.refresh()``. A screen that is closed stops listening by itself, and
calling ``listen`` again on a redraw replaces the old listener (no duplicates).

The connection opens on the first ``listen``/``send``, comes back by itself after a lost
network (1, 2, 4 … 30 s), sends a ping every 20 s, and keeps what you ``send`` while it is
offline until it is back. It works the same in ``mobix runserver`` and in the APK, with no
extra packages (the protocol, RFC 6455, is written in this file).

A server to try it with: ``mobix realtime`` starts a small relay on ws://0.0.0.0:8765 that
passes every message to everyone connected (a chat room). In production use your own server:
Django Channels, FastAPI, Node, Go… anything that speaks WebSocket (see docs/guide/realtime.md).
"""

from __future__ import annotations

import base64
import collections
import hashlib
import json as _json
import logging
import os
import random
import socket
import struct
import threading
import time
from typing import Any, Callable
from urllib.parse import urlsplit

log = logging.getLogger("mobix.realtime")

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONT, OP_TEXT, OP_BIN, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA
MAX_MESSAGE = 16 * 1024 * 1024    # a bigger message closes the connection (a broken or hostile server)

CONNECTING, OPEN, CLOSED = "connecting", "open", "closed"

_registry: dict[tuple, "WebSocket"] = {}
_registry_lock = threading.Lock()


class WebSocketError(Exception):
    pass


def accept_key(key: str | bytes) -> str:
    if isinstance(key, str):
        key = key.encode()
    return base64.b64encode(hashlib.sha1(key + GUID).digest()).decode()


def _mask(data: bytes, key: bytes) -> bytes:
    if not data:
        return data
    n = len(data)
    whole = (key * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(whole, "big")).to_bytes(n, "big")


def encode_frame(opcode: int, payload: bytes, mask: bool = True, fin: bool = True) -> bytes:
    head = bytearray([(0x80 if fin else 0) | opcode])
    n = len(payload)
    bit = 0x80 if mask else 0
    if n < 126:
        head.append(bit | n)
    elif n < 1 << 16:
        head.append(bit | 126)
        head += struct.pack("!H", n)
    else:
        head.append(bit | 127)
        head += struct.pack("!Q", n)
    if mask:
        key = os.urandom(4)
        return bytes(head) + key + _mask(payload, key)
    return bytes(head) + payload


class _Reader:
    """Reads whole frames from a socket (it may deliver them in any number of pieces)."""

    def __init__(self, sock: socket.socket, buffered: bytes = b"") -> None:
        self.sock = sock
        self.buf = bytearray(buffered)

    def exactly(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                raise ConnectionError("the server closed the connection")
            self.buf += chunk
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def frame(self) -> tuple[bool, int, bytes]:
        b1, b2 = self.exactly(2)
        fin, opcode, masked, n = bool(b1 & 0x80), b1 & 0x0F, bool(b2 & 0x80), b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self.exactly(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self.exactly(8))[0]
        if n > MAX_MESSAGE:
            raise WebSocketError(f"message of {n} bytes is too big")
        key = self.exactly(4) if masked else b""
        data = self.exactly(n)
        return fin, opcode, _mask(data, key) if masked else data


def _connect(url: str, headers: dict[str, str], timeout: float, protocols: list[str]) -> tuple[socket.socket, bytes]:
    """Open the TCP (and TLS) connection and do the HTTP upgrade. Returns the socket and any bytes read after it."""
    parts = urlsplit(url)
    if parts.scheme not in ("ws", "wss"):
        raise WebSocketError(f"WebSocket URLs start with ws:// or wss://, not {url!r}")
    secure = parts.scheme == "wss"
    host = parts.hostname or ""
    port = parts.port or (443 if secure else 80)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    sock = socket.create_connection((host, port), timeout=timeout)
    try:
        if secure:
            from ._tls import context

            sock = context().wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode()
        default_port = port == (443 if secure else 80)
        lines = [f"GET {path} HTTP/1.1", f"Host: {host if default_port else f'{host}:{port}'}",
                 "Upgrade: websocket", "Connection: Upgrade", f"Sec-WebSocket-Key: {key}",
                 "Sec-WebSocket-Version: 13", "User-Agent: mobix"]
        if protocols:
            lines.append("Sec-WebSocket-Protocol: " + ", ".join(protocols))
        lines += [f"{k}: {v}" for k, v in headers.items()]
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        raw = b""
        while b"\r\n\r\n" not in raw:
            chunk = sock.recv(4096)
            if not chunk:
                raise WebSocketError("the server closed the connection during the handshake")
            raw += chunk
            if len(raw) > 65536:
                raise WebSocketError("the handshake answer is too long")
        head, rest = raw.split(b"\r\n\r\n", 1)
        status, *fields = head.decode("latin-1").split("\r\n")
        if " 101 " not in status + " ":
            raise WebSocketError(f"the server did not switch to WebSocket: {status}")
        answer = {k.strip().lower(): v.strip() for k, _, v in (f.partition(":") for f in fields)}
        if answer.get("sec-websocket-accept") != accept_key(key):
            raise WebSocketError("the server's handshake answer is wrong (Sec-WebSocket-Accept)")
        return sock, rest
    except BaseException:
        sock.close()
        raise


class WebSocket:
    """A WebSocket connection that keeps itself open. Make it once, at module level.

    ``WebSocket(url)`` with the same URL and headers returns the same connection, so a
    hot reload of your code in ``mobix runserver`` does not open a second one.

    status: "connecting", "open" or "closed".  ``last``: the newest message.
    ``messages``: the newest messages (``keep``, 50 by default).
    """

    def __new__(cls, url: str, *args: Any, headers: dict[str, str] | None = None, **kw: Any) -> "WebSocket":
        key = (cls, url, tuple(sorted((headers or {}).items())))
        with _registry_lock:
            found = _registry.get(key)
            if found is not None and not found._closed_by_user:
                found._configure(*args, **kw)
                return found
            obj = super().__new__(cls)
            obj._new = True
            _registry[key] = obj
            return obj

    def __init__(self, url: str, *, headers: dict[str, str] | None = None, json: bool = True,
                 reconnect: bool = True, ping_interval: float = 20, timeout: float = 10, keep: int = 50,
                 protocols: list[str] | None = None) -> None:
        if not getattr(self, "_new", False):
            return
        self._new = False
        self.url = url
        self.headers = dict(headers or {})
        self.status = CLOSED
        self.error: str | None = None
        self.last: Any = None
        self.messages: collections.deque = collections.deque(maxlen=keep)
        self._listeners: dict[tuple, tuple[Any, Callable | None, Callable | None]] = {}
        self._outbox: collections.deque = collections.deque(maxlen=100)
        self._lock = threading.RLock()
        self._send_lock = threading.Lock()
        self._flush_lock = threading.Lock()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._closed_by_user = False
        self._configure(json=json, reconnect=reconnect, ping_interval=ping_interval, timeout=timeout,
                        protocols=protocols)

    def _configure(self, json: bool = True, reconnect: bool = True, ping_interval: float = 20,
                   timeout: float = 10, keep: int | None = None, protocols: list[str] | None = None) -> None:
        self.json, self.reconnect = json, reconnect
        self.ping_interval, self.timeout = ping_interval, timeout
        self.protocols = list(protocols or [])

    def __repr__(self) -> str:
        return f"<WebSocket {self.url} {self.status}>"

    # ------------------------------------------------------------------ public API
    @property
    def connected(self) -> bool:
        return self.status == OPEN

    def connect(self) -> "WebSocket":
        """Start connecting in the background (``listen`` and ``send`` do this for you)."""
        with self._lock:
            self._closed_by_user = False
            if self._thread is None or not self._thread.is_alive():
                self._stop.clear()
                self.status = CONNECTING
                self._thread = threading.Thread(target=self._run, name=f"mobix-ws {self.url}", daemon=True)
                self._thread.start()
        return self

    def listen(self, request: Any, on_message: Callable[[Any], Any] | None = None,
               on_status: Callable[[str], Any] | None = None) -> "WebSocket":
        """Call ``on_message(msg)`` for each message while this screen is open, then redraw the screen.

        Return False from ``on_message`` to skip the redraw. The screen also redraws when the
        connection opens or closes (show ``ws.status``); ``on_status(status)`` is told too.
        Called again on a redraw, it replaces the old listener.
        """
        app = request.app
        key = (id(app), _path(request.url))
        for other, (req, _m, _s) in list(self._listeners.items()):   # screens of this app that were closed
            if other != key and req.app is app and not _open(app, req):
                self._listeners.pop(other, None)
        self._listeners[key] = (request, on_message, on_status)
        return self.connect()

    def send(self, data: Any) -> bool:
        """Send now, or keep it until the connection is back. True if it went out at once."""
        if isinstance(data, bytes):
            frame = (OP_BIN, data)
        elif isinstance(data, str):
            frame = (OP_TEXT, data.encode())
        else:
            frame = (OP_TEXT, _json.dumps(data, ensure_ascii=False).encode())
        if self.status == OPEN and self._write(*frame):
            return True
        self._outbox.append(frame)
        if self.status == OPEN:      # it opened just now, maybe after the waiting messages had gone out
            self._flush()
        if self._thread is None or not self._thread.is_alive():
            self.connect()
        return False

    def close(self) -> None:
        """Close for good (no reconnect). ``connect`` opens it again."""
        with self._lock:
            self._closed_by_user = True
            self._stop.set()
            sock = self._sock
        if sock is not None:
            try:
                self._write(OP_CLOSE, struct.pack("!H", 1000))
            except Exception:
                pass
            _shutdown(sock)
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)
        self._set_status(CLOSED)

    # ------------------------------------------------------------------ the connection thread
    def _write(self, opcode: int, payload: bytes) -> bool:
        sock = self._sock
        if sock is None:
            return False
        try:
            with self._send_lock:
                sock.sendall(encode_frame(opcode, payload))
            return True
        except OSError:
            return False

    def _flush(self) -> None:
        """Send what waited for the connection, in order."""
        with self._flush_lock:
            while self._outbox and self._write(*self._outbox[0]):
                self._outbox.popleft()

    def _run(self) -> None:
        delay = 1.0
        while not self._stop.is_set():
            self._set_status(CONNECTING)
            try:
                sock, rest = _connect(self.url, self.headers, self.timeout, self.protocols)
            except Exception as exc:   # offline, wrong address, server down
                self.error = str(exc)
                log.info("WebSocket %s: %s", self.url, exc)
            else:
                delay = 1.0
                self.error = None
                with self._lock:
                    self._sock = sock
                self._set_status(OPEN)
                self._flush()
                try:
                    self._read_loop(sock, rest)
                except Exception as exc:
                    if not self._stop.is_set():
                        self.error = str(exc)
                        log.info("WebSocket %s lost: %s", self.url, exc)
                finally:
                    with self._lock:
                        self._sock = None
                    _shutdown(sock)
            if self._stop.is_set() or not self.reconnect:
                break
            self._set_status(CLOSED)
            if self._stop.wait(delay * (0.75 + random.random() / 2)):
                break
            delay = min(delay * 2, 30.0)
        self._set_status(CLOSED)

    def _read_loop(self, sock: socket.socket, rest: bytes) -> None:
        reader = _Reader(sock, rest)
        sock.settimeout(self.ping_interval or None)
        parts: list[bytes] = []
        kind = OP_TEXT
        waiting_pong = False
        while not self._stop.is_set():
            try:
                fin, op, data = reader.frame()
            except socket.timeout:
                if waiting_pong:
                    raise ConnectionError("no answer to ping") from None
                self._write(OP_PING, b"mobix")
                waiting_pong = True
                continue
            waiting_pong = False
            if op == OP_PING:
                self._write(OP_PONG, data)
            elif op == OP_PONG:
                pass
            elif op == OP_CLOSE:
                code = struct.unpack("!H", data[:2])[0] if len(data) >= 2 else 1005
                self._write(OP_CLOSE, data[:2])
                raise ConnectionError(f"closed by the server ({code})")
            elif op in (OP_TEXT, OP_BIN, OP_CONT):
                if op != OP_CONT:
                    kind, parts = op, []
                parts.append(data)
                if sum(map(len, parts)) > MAX_MESSAGE:
                    raise WebSocketError("message too big")
                if fin:
                    raw = b"".join(parts)
                    parts = []
                    self._received(raw.decode("utf-8", "replace") if kind == OP_TEXT else raw)

    def _received(self, msg: Any) -> None:
        if self.json and isinstance(msg, str) and msg.lstrip()[:1] in ("{", "["):   # JSON objects and lists
            try:
                msg = _json.loads(msg)
            except ValueError:
                pass
        self.last = msg
        self.messages.append(msg)
        self._notify(lambda req, on_msg, on_status: on_msg(msg) if on_msg else None)

    def _set_status(self, status: str) -> None:
        if status == self.status:
            return
        self.status = status
        if status in (OPEN, CLOSED):
            self._notify(lambda req, on_msg, on_status: on_status(status) if on_status else None)

    def _notify(self, call: Callable[[Any, Any, Any], Any]) -> None:
        """Run ``call`` for each open screen that listens, on that app's UI thread, then redraw it."""
        for key, (request, on_msg, on_status) in list(self._listeners.items()):
            app = request.app

            def deliver(_arg: Any = None, key=key) -> None:
                current = self._listeners.get(key)
                if current is None:
                    return
                req, m, s = current
                # A closed screen hears nothing (its listener goes at the app's next listen()). Not dropped
                # here: the screen may be being built right now, listening before it is on the stack.
                if not _open(req.app, req):
                    return
                try:
                    redraw = call(req, m, s)
                except Exception as exc:   # the listener's own bug: say so, keep the connection
                    log.exception("WebSocket listener failed")
                    failed = getattr(req.app, "handler_failed", None)
                    if failed:
                        failed(exc)
                    return
                if redraw is not False:
                    req.app.refresh(req)

            try:
                app._call_ui(deliver, None)
            except Exception:   # the window or phone went away
                self._listeners.pop(key, None)


def _path(url: str) -> str:
    return url.split("?")[0]


def _open(app: Any, request: Any) -> bool:
    """Is this request's screen still on the app's back stack?"""
    path = _path(request.url)
    return any(_path(req.url) == path for req, _ in getattr(app, "stack", []))


def _shutdown(sock: socket.socket) -> None:
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def connections() -> list[WebSocket]:
    """Every WebSocket this app made (for tests and debugging)."""
    return list(_registry.values())


def close_all() -> None:
    for ws in connections():
        ws.close()
    _registry.clear()


# ---------------------------------------------------------------------------- a relay server

def serve(host: str = "0.0.0.0", port: int = 8765, echo: bool = True,
          ready: threading.Event | None = None, stop: threading.Event | None = None) -> None:
    """A small WebSocket relay for development: every message goes to every connected client.

    ``echo=False`` leaves out the sender. Not for production: no accounts, no rooms, no limits
    beyond the message size. Runs until Ctrl+C (or until ``stop`` is set).
    """
    import asyncio

    async def main() -> None:
        clients: set[asyncio.StreamWriter] = set()

        async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
                fields = {k.strip().lower(): v.strip() for k, _, v in
                          (line.partition(":") for line in head.decode("latin-1").split("\r\n")[1:])}
                key = fields.get("sec-websocket-key")
                if not key or "websocket" not in fields.get("upgrade", "").lower():
                    writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
                    await writer.drain()
                    return
                writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                              f"Sec-WebSocket-Accept: {accept_key(key)}\r\n\r\n").encode())
                await writer.drain()
                clients.add(writer)
                parts: list[bytes] = []
                kind = OP_TEXT
                while True:
                    b1, b2 = await reader.readexactly(2)
                    fin, op, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
                    if n == 126:
                        n = struct.unpack("!H", await reader.readexactly(2))[0]
                    elif n == 127:
                        n = struct.unpack("!Q", await reader.readexactly(8))[0]
                    if n > MAX_MESSAGE:
                        return
                    mask = await reader.readexactly(4) if b2 & 0x80 else b""
                    data = await reader.readexactly(n)
                    if mask:
                        data = _mask(data, mask)
                    if op == OP_CLOSE:
                        writer.write(encode_frame(OP_CLOSE, data[:2], mask=False))
                        await writer.drain()
                        return
                    if op == OP_PING:
                        writer.write(encode_frame(OP_PONG, data, mask=False))
                        await writer.drain()
                        continue
                    if op == OP_PONG:
                        continue
                    if op != OP_CONT:
                        kind, parts = op, []
                    parts.append(data)
                    if not fin:
                        continue
                    frame = encode_frame(kind, b"".join(parts), mask=False)
                    for other in list(clients):
                        if other is writer and not echo:
                            continue
                        try:
                            other.write(frame)
                            await other.drain()
                        except Exception:
                            clients.discard(other)
            except (asyncio.IncompleteReadError, ConnectionError, asyncio.TimeoutError, asyncio.LimitOverrunError):
                pass
            finally:
                clients.discard(writer)
                writer.close()

        server = await asyncio.start_server(handle, host, port)
        if ready is not None:
            ready.port = server.sockets[0].getsockname()[1]   # type: ignore[attr-defined]
            ready.set()
        async with server:
            while stop is None or not stop.is_set():
                await asyncio.sleep(0.05)
            for w in list(clients):
                w.close()

    asyncio.run(main())


def start_relay(host: str = "127.0.0.1", port: int = 0, echo: bool = True) -> tuple[int, Callable[[], None]]:
    """Run ``serve`` in a background thread: returns its port and a function that stops it (tests, demos)."""
    ready, stop = threading.Event(), threading.Event()
    thread = threading.Thread(target=serve, args=(host, port, echo, ready, stop), daemon=True, name="mobix-relay")
    thread.start()
    if not ready.wait(10):
        raise WebSocketError("the relay did not start")

    def stopper() -> None:
        stop.set()
        thread.join(timeout=5)
    return ready.port, stopper   # type: ignore[attr-defined]


__all__ = ["WebSocket", "WebSocketError", "serve", "start_relay", "connections", "close_all", "CONNECTING", "OPEN", "CLOSED"]
