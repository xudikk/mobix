"""The preview in a browser window: who gets in, and when Mobix goes over to it by itself."""
import asyncio
import os
import re
import struct
import sys

import pytest

from mobix.realtime import accept_key, encode_frame
from mobix.render import browser, server
from mobix.render.controls import Text, View
from mobix.render.wire import decode, frame

CODE = "abcdefghjk"


@pytest.fixture
def web(tmp_path):
    root = tmp_path / "web"
    root.mkdir()
    for name in ("index.html", "main.dart.js"):
        (root / name).write_text(name)
    (tmp_path / "secret.txt").write_text("secret")
    return root


def app(page):
    page.views.append(View("/", [Text("hello from python")]))


async def ask(port, path, cookie=None, host=None, method="GET", **more):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    head = [f"{method} {path} HTTP/1.1", f"Host: {host or f'127.0.0.1:{port}'}"]
    if cookie:
        head.append(f"Cookie: other=1; {cookie}")
    head += [f"{k.replace('_', '-')}: {v}" for k, v in more.items()]
    w.write(("\r\n".join(head) + "\r\n\r\n").encode())
    answer = (await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 5)).decode()
    return answer, r, w


def run(monkeypatch, web, check, reason="Why", **kw):
    """Serve ``app`` with the browser window, and let ``check(address, port)`` be the browser."""
    opened = []
    monkeypatch.setattr(server, "get_web_client", lambda quiet=False: (web, ""))
    monkeypatch.setattr(server, "open_window", lambda page, size: (opened.append(page.address()) or "Test browser", None))

    async def go():
        ports = []
        task = asyncio.create_task(server._serve(app, "127.0.0.1", 0, ".", True, ports.append, token=CODE, browser=reason, **kw))
        for _ in range(200):
            if opened or task.done():
                break
            await asyncio.sleep(0.02)
        try:
            return await asyncio.wait_for(check(opened[0], ports[0]), 15), task
        finally:
            await asyncio.sleep(0)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    return asyncio.run(go())[0]


async def enter(address, port):
    answer, _, _ = await ask(port, address.split(str(port), 1)[1])
    assert " 302 " in answer and "HttpOnly; SameSite=Strict" in answer
    return re.search(r"Set-Cookie: ([^;]+)", answer).group(1)


SOCKET = dict(Upgrade="websocket", Connection="Upgrade", Sec_WebSocket_Version="13", Sec_WebSocket_Key="dGhlIHNhbXBsZSBub25jZQ==")


def test_the_address_works_once_and_the_page_needs_its_cookie(monkeypatch, web, capsys):
    async def check(address, port):
        assert " 403 " in (await ask(port, "/_mobix/"))[0]
        cookie = await enter(address, port)
        assert " 403 " in (await ask(port, address.split(str(port), 1)[1]))[0]            # a second time
        ok, r, _ = await ask(port, "/_mobix/", cookie)
        assert " 200 " in ok and "frame-ancestors 'none'" in ok and await r.read() == b"index.html"
        assert " 403 " in (await ask(port, "/_mobix/", cookie[:-1] + "x"))[0]
        assert " 403 " in (await ask(port, "/_mobix/", cookie, host=f"evil.example:{port}"))[0]   # DNS rebinding
        for path in ("/_mobix/../secret.txt", "/_mobix/..%2fsecret.txt", "/_mobix//etc/passwd", "/_mobix/nothing"):
            assert " 404 " in (await ask(port, path, cookie))[0], path
    run(monkeypatch, web, check)
    assert "Why, so the phone opens in Test browser instead." in capsys.readouterr().out


def test_only_this_page_opens_the_websocket(monkeypatch, web):
    async def check(address, port):
        cookie = await enter(address, port)
        here = f"http://127.0.0.1:{port}"
        for origin, c in (("https://evil.example", cookie), ("http://127.0.0.1:9999", cookie), ("null", cookie), (here, None)):
            assert " 403 " in (await ask(port, "/_mobix/ws", c, Origin=origin, **SOCKET))[0], origin
        answer, r, w = await ask(port, "/_mobix/ws", cookie, Origin=here, **SOCKET)
        assert " 101 " in answer and accept_key(SOCKET["Sec_WebSocket_Key"]) in answer
        hello = frame(["hello", {"platform": "windows", "web": True, "remote": True}])
        w.write(encode_frame(2, hello[:7], mask=True) + encode_frame(2, hello[7:], mask=True))     # cut anywhere
        b = await r.readexactly(2)
        n = b[1] if b[1] < 126 else struct.unpack("!H", await r.readexactly(2))[0]
        first = decode((await r.readexactly(n))[4:])
        assert first[0] == "p" and "hello from python" in str(first)
        w.close()
    run(monkeypatch, web, check)


def test_a_browser_needs_no_way_in_to_the_plain_socket(monkeypatch, web):
    """The socket for windows and phones still asks for its code while the browser page is served."""
    async def check(address, port):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        w.write(frame(["hello", {"web": True, "remote": True}]))
        (n,) = struct.unpack(">I", await r.readexactly(4))
        assert decode(await r.readexactly(n)) == ["x", "code"]
    run(monkeypatch, web, check)


def fallback(monkeypatch, web, tmp_path, start):
    """What is said and done when Mobix's own window ``start``s like this."""
    exe = tmp_path / "mobix_client"
    exe.write_text("")
    monkeypatch.setattr(server, "client_path", lambda: exe)
    monkeypatch.setattr(server, "_start", start)

    async def check(address, port):
        cookie = await enter(address, port)
        _, _, w = await ask(port, "/_mobix/ws", cookie, Origin=f"http://127.0.0.1:{port}", **SOCKET)
        w.write(encode_frame(2, frame(["hello", {"web": True, "remote": True}]), mask=True))
        await asyncio.sleep(0.3)
        w.close()
        return True
    return run(monkeypatch, web, check, reason=None)


def windows_error(code):
    e = OSError(22, "blocked")
    e.winerror = code
    return e


def test_a_blocked_program_goes_to_the_browser(monkeypatch, web, tmp_path, capsys):
    def start(args, env):
        raise windows_error(4551)       # "An Application Control policy has blocked this file"
    assert fallback(monkeypatch, web, tmp_path, start)
    out = capsys.readouterr().out
    assert re.search(r"Windows blocked Mobix's own window \(mobix_client\S* has no signature\), so the phone opens in", out)
    assert "Traceback" not in out


def test_a_program_that_ends_at_once_goes_to_the_browser(monkeypatch, web, tmp_path, capsys):
    import subprocess
    assert fallback(monkeypatch, web, tmp_path, lambda a, env: subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"]))
    assert "closed before it opened (code 3), so the phone opens in" in capsys.readouterr().out


def test_a_program_that_hangs_goes_to_the_browser(monkeypatch, web, tmp_path, capsys):
    import subprocess
    procs = []

    def start(args, env):
        procs.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]))
        return procs[-1]
    monkeypatch.setattr(server, "WINDOW_TIMEOUT", 0.5)
    assert fallback(monkeypatch, web, tmp_path, start)
    assert "did not open in time, so the phone opens in" in capsys.readouterr().out
    assert procs[0].wait(5) is not None


def test_reasons_in_words():
    assert "antivirus" in browser.why(windows_error(225))
    assert "could not start (blocked)" in browser.why(windows_error(5))
    assert "0xC0000135" in browser.why(-1073741515)


def test_a_release_without_the_window_says_so(monkeypatch, tmp_path, capsys):
    """0.9.0 has no file for macOS: "check your internet connection" sent people the wrong way."""
    from urllib.error import HTTPError

    import mobix._download as d

    def missing(url, *a, **k):
        raise HTTPError(url, 404, "Not Found", None, None)
    monkeypatch.setattr(d, "fetch_archive", missing)
    monkeypatch.setattr(server, "client_path", lambda: None)
    monkeypatch.setattr(server, "_asset", lambda: "mobix-client-macos.zip")
    monkeypatch.setattr(server.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("MOBIX_NO_DOWNLOAD", raising=False)
    found, problem = server.get_client(quiet=True)
    assert found is None and problem.endswith("was released without mobix-client-macos.zip") and "internet" not in problem


def test_runserver_goes_on_without_the_window(project, monkeypatch):
    import mobix.app
    from mobix.cli import main

    seen = {}
    monkeypatch.setattr(mobix.app, "run", lambda dev: seen.update(why=os.environ.get("MOBIX_BROWSER")))
    monkeypatch.setattr(server, "get_client", lambda quiet=False: (None, "Mobix 1 was released without it"))
    for args, why in (([], "Mobix 1 was released without it"), (["--web"], "")):
        for key in ("MOBIX_BROWSER", "MOBIX_VIEW", "MOBIX_PORT", "MOBIX_WINDOW", "MOBIX_HOST"):
            monkeypatch.setenv(key, "")
            monkeypatch.delenv(key)
        monkeypatch.setenv("MOBIX_RENDERER", "native")
        monkeypatch.delenv("MOBIX_NO_LAUNCH", raising=False)
        assert main(["runserver", "--no-admin", *args]) == 0
        assert seen["why"] == why
