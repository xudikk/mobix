"""The renderer's connection, pairing code, closing and press handling (no Flutter client needed)."""

import asyncio
import struct
import threading

import pytest

from mobix.render import controls as c
from mobix.render import server
from mobix.render.page import Session
from mobix.render.wire import decode, encode, frame


def _session(loop=None):
    sent = []
    s = Session(lambda b: sent.append(decode(b[4:])), loop)
    return s, sent


# ------------------------------------------------------------------ closing
def test_closed_session_sends_nothing_and_tells_the_app():
    s, sent = _session()
    label = c.Text("a")
    s.page.views.append(c.View("/", [label]))
    s.flush()
    seen, hooks = [], []
    s.page.on_disconnect = lambda e: seen.append(e.name)
    s.add_close_hook(lambda: hooks.append("stopped"))
    s.close()
    s.close()                                    # twice is harmless
    assert seen == ["disconnect"] and hooks == ["stopped"]
    n = len(sent)
    label.value = "b"
    s.flush()
    assert len(sent) == n                        # nothing written to a closed connection
    late = []
    s.add_close_hook(lambda: late.append(1))     # added after closing: runs at once
    assert late == [1]


def test_closed_session_starts_no_more_work():
    async def main():
        s, _ = _session(asyncio.get_running_loop())
        s.close()
        ran = []

        async def job():
            ran.append(1)
        assert s.run_task(job) is None
        s.run_thread(lambda: ran.append(2))
        await asyncio.sleep(0.05)
        return ran
    assert asyncio.run(main()) == []


def test_sync_handler_returning_a_coroutine_is_flushed_when_it_ends():
    async def main():
        s, sent = _session(asyncio.get_running_loop())
        label = c.Text("before")
        s.page.views.append(c.View("/", [label]))
        s.flush()

        async def load(e):
            await asyncio.sleep(0)
            label.value = "after"            # no update() call: Mobix sends it when the task ends

        btn = c.ElevatedButton("go", on_click=lambda e: load(e))
        s.page.views[0].controls.append(btn)
        s.flush()
        s.handle(["e", btn._id, "click", None])
        for _ in range(5):
            await asyncio.sleep(0)
        return sent, label
    sent, label = asyncio.run(main())
    assert any(u[0] == label._id and u[1] == {"value": "after"} for m in sent for u in m[2])


def test_properties_set_from_another_thread_while_sending():
    s, _ = _session()
    box = c.Container()
    s.page.views.append(c.View("/", [box]))
    stop = threading.Event()

    def writer():
        i = 0
        while not stop.is_set():
            setattr(box, f"extra_{i % 500}", i)
            i += 1
    t = threading.Thread(target=writer)
    t.start()
    try:
        for _ in range(300):      # used to fail with "dictionary changed size during iteration"
            s._props(box)
            s.flush()
    finally:
        stop.set()
        t.join()


# ------------------------------------------------------------------ pairing code and limits
def test_pairing_codes():
    a, b = server.new_token(), server.new_token()
    assert a != b and len(a) == 10 and set(a) <= set(server._CODE)
    assert server.token_ok(None, {})
    assert server.token_ok(a, {"token": a})
    assert not server.token_ok(a, {"token": b})
    assert not server.token_ok(a, {})
    assert not server.token_ok(a, {"token": 123})


async def _hello(port, info, extra=None):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(frame(["hello", info]))
    if extra:
        writer.write(extra)
    await writer.drain()
    try:
        head = await asyncio.wait_for(reader.readexactly(4), 2)
        (n,) = struct.unpack(">I", head)
        return decode(await reader.readexactly(n))
    except (asyncio.IncompleteReadError, ConnectionError):
        return None
    finally:
        writer.close()


def _with_server(check, token="right-code"):
    async def main():
        ports = []
        started = []

        def app(page):
            started.append(page)
            page.views.append(c.View("/", [c.Text("secret balance: 100")]))
        task = asyncio.create_task(server._serve(app, "127.0.0.1", 0, ".", False, ports.append, token=token))
        while not ports:
            await asyncio.sleep(0.01)
        try:
            return await check(ports[0], started)
        finally:
            task.cancel()
    return asyncio.run(main())


def test_a_client_without_the_pairing_code_gets_nothing():
    async def check(port, started):
        assert await _hello(port, {"platform": "android"}) == ["x", "code"]
        assert await _hello(port, {"token": "wrong"}) == ["x", "code"]
        assert started == []                       # the app never ran for them
        first = await _hello(port, {"token": "right-code"})
        assert first[0] == "p" and len(started) == 1
        return True
    assert _with_server(check)


def test_huge_message_headers_are_refused():
    async def check(port, started):
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(struct.pack(">I", 3_000_000_000))      # "3 GB coming"
        await writer.drain()
        data = await asyncio.wait_for(reader.read(), 2)     # closed without reading or allocating
        writer.close()
        return data == b"" and started == []
    assert _with_server(check)


def test_garbage_hello_does_not_break_the_server():
    async def check(port, started):
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(struct.pack(">I", 3) + b"\xc1\xc1\xc1")
        await writer.drain()
        await asyncio.wait_for(reader.read(), 2)
        writer.close()
        first = await _hello(port, {"token": "right-code"})   # still serving the real client
        return first is not None and first[0] == "p"
    assert _with_server(check)


def test_disconnect_closes_the_session():
    async def check(port, started):
        await _hello(port, {"token": "right-code"})
        for _ in range(50):
            if started and started[0]._session.closed:
                break
            await asyncio.sleep(0.01)
        return started[0]._session.closed
    assert _with_server(check)


# ------------------------------------------------------------------ press feedback on the phone
def test_pressable_plays_the_press_on_the_phone():
    from mobix import _ft
    if _ft.RENDERER != "native":
        pytest.skip("Flet renderer")
    from mobix.motion import Pressable

    taps = []
    g = Pressable(c.Text("x"), on_click=lambda e: taps.append(e))
    assert g.press_scale == 0.97
    assert g.on_tap_down is None and g.on_tap_up is None and g.on_tap_cancel is None
    s, sent = _session()
    s.page.views.append(c.View("/", [g]))
    s.flush()
    props = next(d[2] for d in sent[0][1] if d[1] == "gesturedetector")
    assert props["press_scale"] == 0.97 and props["on_tap"] is True and "on_tap_down" not in props
    s.handle(["e", g._id, "tap", None])
    assert len(taps) == 1


def test_wire_rejects_unknown_types_clearly():
    with pytest.raises(TypeError):
        encode(object())


# ------------------------------------------------------------------ pictures for Mobix Preview
def test_preview_phone_gets_asset_pictures_but_nothing_outside(tmp_path):
    assets = tmp_path / "assets"
    (assets / "img").mkdir(parents=True)
    (assets / "img" / "logo.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "secret.txt").write_text("password")
    sent = []
    s = Session(lambda b: sent.append(decode(b[4:])), None, {"remote": True})
    s.page.assets_dir = str(assets)
    assert s.asset_bytes("img/logo.png") == b"\x89PNG fake"
    assert s.asset_bytes("/img/logo.png") == b"\x89PNG fake"
    assert s.asset_bytes("../secret.txt") is None
    assert s.asset_bytes(str(tmp_path / "secret.txt")) is None
    assert s.asset_bytes("img/missing.png") is None
    s.handle(["a", "img/logo.png"])
    assert sent[-1] == ["a", "img/logo.png", b"\x89PNG fake"]
    local = Session(lambda b: None, None, {})            # the desktop window reads files itself
    local.page.assets_dir = str(assets)
    assert local.asset_bytes("img/logo.png") is None


def test_downloads_trust_this_computer_and_certifi(tmp_path, monkeypatch):
    """A network that inspects HTTPS has its own certificate (SSL_CERT_FILE): certifi alone missed it."""
    import ssl

    from mobix import _tls

    loaded = []
    real = ssl.SSLContext.load_verify_locations
    monkeypatch.setattr(ssl.SSLContext, "load_verify_locations",
                        lambda self, *a, **kw: loaded.append(a or kw) or real(self, *a, **kw))
    defaults = []
    real_default = ssl.SSLContext.load_default_certs
    monkeypatch.setattr(ssl.SSLContext, "load_default_certs",
                        lambda self, *a, **kw: defaults.append(1) or real_default(self, *a, **kw))
    ctx = _tls.context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert defaults                              # the computer's own store (and SSL_CERT_FILE)
    import certifi
    assert any(certifi.where() in map(str, a) for a in loaded if isinstance(a, tuple))


def test_asset_on_another_windows_drive_is_refused(tmp_path, monkeypatch):
    import os
    (tmp_path / "a.png").write_bytes(b"x")
    s = Session(lambda b: None, None, {"remote": True})
    s.page.assets_dir = str(tmp_path)

    def other_drive(paths):
        raise ValueError("Paths don't have the same drive")
    monkeypatch.setattr(os.path, "commonpath", other_drive)
    assert s.asset_bytes("D:\\\\secret.png") is None       # refused, not a crash


def test_own_client_is_the_default_even_with_flet_installed(monkeypatch):
    import importlib

    from mobix import _ft
    monkeypatch.delenv("MOBIX_RENDERER", raising=False)
    assert _ft._default() == "native"


def test_failing_handler_is_reported_not_swallowed():
    s, _ = _session()
    seen = []
    object.__setattr__(s.page, "_mobix_on_error", seen.append)

    def bad(e):
        raise ValueError("nope")
    s.call(bad, None)
    assert [str(x) for x in seen] == ["nope"]


def test_failing_async_handler_is_reported():
    async def main():
        s, _ = _session(asyncio.get_running_loop())
        seen = []
        object.__setattr__(s.page, "_mobix_on_error", seen.append)

        async def bad(e):
            raise ValueError("later")
        s.call(bad, None)
        await asyncio.sleep(0.01)
        return seen
    assert [str(x) for x in asyncio.run(main())] == ["later"]


def test_android_output_goes_to_logcat(monkeypatch):
    """On the phone print() and tracebacks reach logcat (python.stdout / python.stderr), in 4000-byte lines."""
    import sys

    from mobix import _android

    lines = []

    class LibLog:
        def __init__(self, name):
            assert name == "liblog.so"

        def __getattr__(self, name):
            def write(prio, tag, msg):
                lines.append((prio, tag, msg))
            return write

    monkeypatch.setattr(sys, "getandroidapilevel", lambda: 34, raising=False)
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    assert _android.log_to_logcat(cdll=LibLog)
    print("salom\nikkinchi", end="")
    sys.stdout.flush()
    sys.stderr.write("x" * 9000 + "\n")
    assert lines[0] == (4, b"python.stdout", b"salom") and lines[1] == (4, b"python.stdout", b"ikkinchi")
    assert [len(m) for _, t, m in lines if t == b"python.stderr"] == [4000, 4000, 1000]
