"""mobix.realtime: the WebSocket client (RFC 6455, no extra packages) against the built-in relay."""

import socket
import struct
import threading
import time

import pytest

from mobix import _ft as ft
from mobix import realtime
from mobix.app import MobixApp

from .test_app import texts


def wait(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def relay():
    port, stop = realtime.start_relay()
    yield port
    stop()


@pytest.fixture(autouse=True)
def _close_all():
    yield
    realtime.close_all()


def test_frames_round_trip():
    for size in (0, 5, 125, 126, 65535, 65536, 200_000):
        payload = bytes(range(256)) * (size // 256) + bytes(size % 256)
        a, b = socket.socketpair()
        a.sendall(realtime.encode_frame(realtime.OP_BIN, payload, mask=True))
        fin, op, data = realtime._Reader(b).frame()
        assert fin and op == realtime.OP_BIN and data == payload
        a.close(), b.close()


def test_accept_key_from_the_rfc():
    assert realtime.accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_two_clients_talk_through_the_relay(relay):
    url = f"ws://127.0.0.1:{relay}/room"
    a = realtime.WebSocket(url).connect()
    b = realtime.WebSocket(url, headers={"X-Who": "b"}).connect()
    assert a is not b and wait(lambda: a.connected and b.connected)
    a.send({"text": "salom", "n": 1})
    assert wait(lambda: b.last == {"text": "salom", "n": 1})   # JSON in, dict out
    b.send("plain text")
    assert wait(lambda: a.last == "plain text")
    big = "x" * 300_000                                         # 64-bit length, many TCP pieces
    a.send(big)
    assert wait(lambda: b.last == big)
    b.send(b"\x00\x01bin")
    assert wait(lambda: a.last == b"\x00\x01bin")


def test_same_url_same_connection(relay):
    url = f"ws://127.0.0.1:{relay}/"
    assert realtime.WebSocket(url) is realtime.WebSocket(url)    # a hot reload does not open a second one


def test_messages_sent_offline_go_out_when_connected(relay):
    url = f"ws://127.0.0.1:{relay}/"
    other = realtime.WebSocket(url, headers={"X": "other"}).connect()
    assert wait(lambda: other.connected)
    ws = realtime.WebSocket(url)
    assert ws.send("early") is False                             # not connected yet: kept, and connecting
    assert wait(lambda: other.last == "early")


def test_reconnects_after_the_server_restarts():
    port, stop = realtime.start_relay()
    ws = realtime.WebSocket(f"ws://127.0.0.1:{port}/")
    ws.connect()
    assert wait(lambda: ws.connected)
    stop()
    assert wait(lambda: not ws.connected)
    port2, stop2 = realtime.start_relay(port=port)                 # same address comes back
    try:
        assert wait(lambda: ws.connected, timeout=8)
        ws.send("back")
        assert wait(lambda: ws.last == "back")
    finally:
        stop2()


def test_wrong_handshake_is_an_error():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]

    def answer():
        conn, _ = srv.accept()
        conn.recv(4096)
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: wrong\r\n\r\n")
        conn.close()
    threading.Thread(target=answer, daemon=True).start()
    with pytest.raises(realtime.WebSocketError, match="Accept"):
        realtime._connect(f"ws://127.0.0.1:{port}/", {}, 5, [])
    srv.close()


def test_ping_is_answered_and_close_is_noticed():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]
    got = {}

    def server():
        conn, _ = srv.accept()
        head = conn.recv(4096).decode()
        key = next(line.split(":", 1)[1].strip() for line in head.split("\r\n") if line.lower().startswith("sec-websocket-key"))
        conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {realtime.accept_key(key)}\r\n\r\n").encode())
        conn.sendall(realtime.encode_frame(realtime.OP_PING, b"hi", mask=False))
        got["pong"] = realtime._Reader(conn).frame()
        # a message in two pieces (fragmented)
        conn.sendall(realtime.encode_frame(realtime.OP_TEXT, b"hel", mask=False, fin=False))
        conn.sendall(realtime.encode_frame(realtime.OP_CONT, b"lo", mask=False))
        time.sleep(0.2)
        conn.sendall(realtime.encode_frame(realtime.OP_CLOSE, struct.pack("!H", 1001), mask=False))
        time.sleep(0.2)
        conn.close()
    threading.Thread(target=server, daemon=True).start()
    ws = realtime.WebSocket(f"ws://127.0.0.1:{port}/", reconnect=False).connect()
    assert wait(lambda: ws.last == "hello")
    assert got["pong"][1] == realtime.OP_PONG and got["pong"][2] == b"hi"
    assert wait(lambda: ws.status == realtime.CLOSED) and "1001" in (ws.error or "")
    srv.close()


def test_listen_redraws_the_open_screen(project, fake_page, relay):
    """A message reaches the screen's function on the UI thread, then the screen redraws."""
    url = f"ws://127.0.0.1:{relay}/"
    room = realtime.WebSocket(url)
    seen = []
    app = MobixApp(fake_page, dev=True)
    app.start()
    route = next(r for r in app.router.patterns if r.name == "about")
    good = route.view

    def view(request, **kw):
        room.listen(request, lambda msg: seen.append(msg))
        screen = good(request, **kw)
        screen.body = [ft.Text(f"last: {room.last}")]
        return screen
    route.view = view
    app.navigate("about")
    sender = realtime.WebSocket(url, headers={"who": "sender"}).connect()
    assert wait(lambda: room.connected and sender.connected)
    sender.send({"n": 1})
    assert wait(lambda: seen == [{"n": 1}])
    assert wait(lambda: "last: {'n': 1}" in texts(fake_page.views[-1]))
    assert len(room._listeners) == 1                               # redraws replace the listener
    app.back()                                                     # the screen closes: it stops hearing
    sender.send({"n": 2})
    assert wait(lambda: room.last == {"n": 2})
    time.sleep(0.1)
    assert seen == [{"n": 1}]
    home = next(r for r in app.router.patterns if r.name == "home")
    good_home = home.view
    home.view = lambda request, **kw: (room.listen(request), good_home(request, **kw))[1]
    app.refresh()                                                  # another screen listens: the old one is gone
    assert [k[1] for k in room._listeners] == ["/"]
    realtime.close_all()          # before the project goes away: no late redraw may import it again
