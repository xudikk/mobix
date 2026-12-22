"""Runs `python manage.py runserver` where Mobix's own window can't open, and looks into the browser window.

Checks that the window opens by itself, draws the app, redraws it when a file is saved, takes a tap,
survives F5, and that closing it ends runserver. Needs Edge or Chrome and a built web client.

    python browser_window.py PROJECT_DIR OUT_DIR EXPECTED_WORDS [--own-window]

EXPECTED_WORDS must be in what runserver prints (the reason). With --own-window the test is the
opposite: Mobix's own window must open, and no browser.
"""
import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from mobix.realtime import WebSocket

project, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
expected = sys.argv[3]
own = "--own-window" in sys.argv
out.mkdir(parents=True, exist_ok=True)
CDP = 9333
flags = f"--remote-debugging-port={CDP} --remote-allow-origins=* " + os.environ.get("MOBIX_BROWSER_ARGS", "")
env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", MOBIX_BROWSER_ARGS=flags)
started = time.time()
proc = subprocess.Popen([sys.executable, "manage.py", "runserver", "--no-admin"], cwd=project, env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
lines: list = []


def read():
    for line in proc.stdout:
        lines.append(line)
        print("   |", line.rstrip(), flush=True)


threading.Thread(target=read, daemon=True).start()
said = lambda: "".join(lines)  # noqa: E731


def until(what, check, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        found = check()
        if found:
            return found
        assert proc.poll() is None or what.startswith("runserver ends"), f"runserver ended ({proc.returncode}) before: {what}"
        time.sleep(0.2)
    raise SystemExit(f"FAILED: {what}\n{said()}")


def pages():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{CDP}/json", timeout=2) as r:
            return [p for p in json.load(r) if p["type"] == "page" and "/_mobix/" in p["url"]]
    except (OSError, ValueError):
        return []


class Page:
    """One tab over the browser's DevTools connection."""

    def __init__(self, address):
        self.n = 0
        self.ws = WebSocket(address, keep=500, reconnect=False).connect()

    def __call__(self, method, **params):
        self.n += 1
        n = self.n
        self.ws.send({"id": n, "method": method, "params": params})
        return until(method, lambda: next((m for m in list(self.ws.messages) if m.get("id") == n), None), 20)["result"]

    def shot(self, name):
        data = base64.b64decode(self("Page.captureScreenshot", format="png")["data"])
        (out / name).write_bytes(data)
        if os.environ.get("SHOW") == "true":       # a small copy in the log, for a look without downloading
            small = self("Page.captureScreenshot", format="jpeg", quality=45)["data"]
            print(f"JPEG {name} {small}")
        return data


try:
    if own:
        until("the first screen in Mobix's own window", lambda: "Watching" in said())
        time.sleep(4)
        assert proc.poll() is None and not pages() and "instead" not in said(), "the own window did not stay"
        print(f"own window ok ({time.time() - started:.1f} s with the wait)")
        raise SystemExit(0)
    page = until("the window shows the app", lambda: next((p for p in pages() if "Mobix live" in p["title"]), None), 90)
    print(f"window open and drawn after {time.time() - started:.1f} s: {page['title']} {page['url']}")
    assert expected in said(), f"runserver did not say {expected!r}"
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/_mobix/", page["url"]), page["url"]
    tab = Page(page["webSocketDebuggerUrl"])
    time.sleep(2.5)
    first = tab.shot("1-first.png")
    size = tab("Runtime.evaluate", expression="innerWidth + 'x' + innerHeight + ' cookie=' + document.cookie")
    print("inside of the window:", size["result"]["value"])
    assert size["result"]["value"].endswith("cookie="), "the page can read its cookie"

    views = next(p for p in project.glob("*/views.py") if "New laptops" in p.read_text(encoding="utf-8"))
    views.write_text(views.read_text(encoding="utf-8").replace("New laptops", "Saved just now"), encoding="utf-8")
    until("the save reloads the app", lambda: "reloaded in" in said(), 15)
    time.sleep(1.5)
    assert tab.shot("2-saved.png") != first, "nothing changed on the screen"

    where = {"x": 170, "y": 640, "button": "left", "clickCount": 1}
    before = tab.shot("2b.png")
    for kind in ("mousePressed", "mouseReleased"):
        tab("Input.dispatchMouseEvent", type=kind, **where)
    time.sleep(2)
    assert tab.shot("3-tapped.png") != before, "the tap did nothing"
    (out / "2b.png").unlink()

    tab("Page.reload")
    time.sleep(6)
    assert proc.poll() is None, "F5 ended runserver"
    until("the app is back after F5", lambda: any("Mobix live" in p["title"] for p in pages()), 20)
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{CDP}/json/close/{page['id']}", method="GET")).read()
    until("runserver ends when the window is closed", lambda: proc.poll() is not None, 15)
    assert proc.returncode == 0 and "Traceback" not in said()
    print("browser window ok")
finally:
    if proc.poll() is None:
        proc.terminate()
