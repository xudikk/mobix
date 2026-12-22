"""`runserver --phone`: the page behind the QR code, refusals with a reason, and what the terminal says."""

import asyncio
import re
import socket
import struct
import sys

import pytest

from mobix import _net
from mobix import _phone as phone
from mobix.render import server
from mobix.render.controls import Text, View
from mobix.render.wire import decode, frame

CODE = "abcdefghjk"


async def _with_server(client, events=None):
    ready = asyncio.get_running_loop().create_future()

    def app(page):
        page.views.append(View("/", [Text("hello phone")]))
    task = asyncio.create_task(server._serve(app, "127.0.0.1", 0, "assets", False, ready.set_result, stay=True, token=CODE,
                                             watch_phones=(lambda *a: events.append(a)) if events is not None else None))
    try:
        return await asyncio.wait_for(client(await ready), 15)
    finally:
        task.cancel()


async def _get(port, path, host="192.168.1.20:8550"):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: phone\r\n\r\n".encode())
    data = (await r.read()).decode()
    w.close()
    return int(data.split()[1]), data


async def _hello(port, **info):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(frame(["hello", {"protocol": 1, "platform": "android", "remote": True, **info}]))
    (n,) = struct.unpack(">I", await r.readexactly(4))
    return decode(await r.readexactly(n)), w


def test_the_qr_address_opens_a_page_that_leads_into_the_app():
    async def client(port):
        ok = await _get(port, "/" + CODE)
        old = await _get(port, "/zzzzzzzzzz")
        none = await _get(port, "/")
        evil = await _get(port, "/" + CODE, host='x"><script>alert(1)</script>')
        return ok, old, none, evil
    events = []
    ok, old, none, evil = asyncio.run(_with_server(client, events))
    assert ok[0] == 200 and f"intent://192.168.1.20:8550/{CODE}#Intent;scheme=mobix;package=dev.mobix.preview;end" in ok[1]
    assert "mobix-preview.apk" in ok[1]
    assert old[0] == none[0] == 403 and CODE not in old[1] + none[1]     # the code is never given away
    assert evil[0] == 400 and "<script>" not in evil[1]
    assert ("browser", "127.0.0.1", "") in events


def test_phones_are_announced_and_refused_with_a_reason():
    async def client(port):
        first, w = await _hello(port, token=CODE, device="Pixel 7")
        wrong, _ = await _hello(port, token="zzzzzzzzzz")
        old, _ = await _hello(port, token=CODE, protocol=99)
        w.close()
        await asyncio.sleep(0.05)
        return first, wrong, old
    events = []
    first, wrong, old = asyncio.run(_with_server(client, events))
    assert first[0] == "p" and "hello phone" in str(first)
    assert wrong == ["x", "code"] and old[:2] == ["x", "version"]
    assert [e[0] for e in events] == ["listening", "connected", "left"] and events[1][2] == "Pixel 7"


def test_the_window_of_a_normal_run_answers_no_browser():
    async def client(port):
        r, w = await asyncio.open_connection("127.0.0.1", port)
        w.write(b"GET / HTTP/1.1\r\n\r\n")
        return await r.read()

    async def go():
        ready = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(server._serve(lambda p: None, "127.0.0.1", 0, "assets", False, ready.set_result, token=CODE))
        try:
            return await asyncio.wait_for(client(await ready), 5)
        finally:
            task.cancel()
    assert asyncio.run(go()) == b""


def test_the_pairing_code_stays_for_a_project(tmp_path, monkeypatch):
    monkeypatch.setattr(server.Path, "home", lambda: tmp_path)
    a = server.project_token(tmp_path / "shop")
    assert re.fullmatch(f"[{server._CODE}]{{10}}", a) and server.project_token(tmp_path / "shop") == a
    assert server.project_token(tmp_path / "chat") != a
    assert server.project_token(tmp_path / "shop", new=True) != a


@pytest.mark.parametrize("name,ip,wifi,gateway", [
    ("VirtualBox Host-Only Network", "192.168.56.1", False, False),
    ("vEthernet (WSL (Hyper-V firewall))", "172.28.112.1", False, False),
    ("NordLynx", "10.5.0.2", False, True),
    ("Ethernet 3 (TAP-Windows Adapter V9)", "10.8.0.6", False, False),
])
def test_the_wifi_comes_before_virtual_networks(name, ip, wifi, gateway):
    """0.7.3 printed the address Windows would use for 10.x: with a VPN or VirtualBox that is not the Wi-Fi."""
    home = _net.score("192.168.1.5", "Беспроводная сеть", True, True)
    assert home > _net.score(ip, name, wifi, gateway, routed=True)


def test_addresses_and_scores():
    assert _net.score("127.0.0.1") < 0 and _net.score("169.254.3.4") < 0 and _net.score("x") < 0
    found = _net.addresses()
    assert found == sorted(found, key=lambda a: -a.score)
    assert not any(a.ip.startswith("127.") for a in found)


def test_a_busy_port_gives_the_next_one():
    s = socket.socket()
    s.bind(("0.0.0.0", 0))
    s.listen()
    port = s.getsockname()[1]
    try:
        assert port < _net.free_port(port) <= port + 20
    finally:
        s.close()


def test_the_firewall_question(monkeypatch, capsys):
    opened, now = [], ["block"]
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(_net, "open_firewall", lambda port, blocked: (opened.append((port, blocked)), now.__setitem__(0, "allow"))[0] or True)
    monkeypatch.setattr(_net, "firewall_status", lambda port: now[0])
    monkeypatch.setattr("mobix.term.ask_yes_no", lambda q: False)
    assert phone.check_firewall(8550, "block") == "block" and not opened      # no: nothing is changed
    out = capsys.readouterr().out
    assert "netsh advfirewall firewall add rule" in out and "delete rule" in out and "--usb" in out
    monkeypatch.setattr("mobix.term.ask_yes_no", lambda q: True)
    assert phone.check_firewall(8550, "block") == "allow" and opened == [(8550, True)]
    assert phone.check_firewall(8550, "allow") == "allow"


def test_silence_is_explained(monkeypatch, capsys):
    monkeypatch.setattr(phone, "HINT_AFTER", 0.05)
    monkeypatch.setenv("MOBIX_PHONE_ADDRESS", f"192.168.1.5:8550/{CODE}")
    event = phone.watcher(8550)
    event("listening", "", "")
    import time
    time.sleep(0.4)
    out = capsys.readouterr().out
    assert "No phone has reached this computer yet" in out and "phone's browser" in out and "--usb" in out


# ------------------------------------------------------------------- USB

@pytest.mark.skipif(sys.platform == "win32", reason="the fake adb is a shell script")
def test_usb(tmp_path, monkeypatch):
    log = tmp_path / "log"
    adb = tmp_path / "adb"
    adb.write_text(f'#!/bin/sh\necho "$@" >> {log}\ncase "$*" in\n  devices) printf "List of devices attached\\nemulator-5554\\t'
                   'device\\nR5CX\\tdevice\\n";;\n  *dumpsys*) echo "    versionName=0.7.3";;\n'
                   '  *install*) echo "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: x]"; exit 1;;\nesac\n')
    adb.chmod(0o755)
    serial = _net.usb_device(str(adb))
    assert serial == "R5CX"                          # the real phone before an emulator
    _net.usb_forward(str(adb), serial, 8550)
    assert _net.has_app(str(adb), serial, _net.PREVIEW_ID) == "0.7.3"
    assert "-s R5CX reverse tcp:8550 tcp:8550" in log.read_text()
    with pytest.raises(_net.UsbError, match="another key"):
        _net.install_apk(str(adb), serial, tmp_path / "a.apk", _net.PREVIEW_ID)
    adb.write_text('#!/bin/sh\nprintf "List of devices attached\\nR5CX\\tunauthorized\\n"\n')
    with pytest.raises(_net.UsbError, match="tap Allow"):
        _net.usb_device(str(adb))
    adb.write_text('#!/bin/sh\necho "List of devices attached"\n')
    with pytest.raises(_net.UsbError, match="USB debugging"):
        _net.usb_device(str(adb))
