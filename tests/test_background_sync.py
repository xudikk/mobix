"""SYNC_BACKGROUND: what Android's job (SyncJob.kt) asks while the app is closed, and what it hears back."""
import asyncio
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from mobix import _ft, app, db, sync
from mobix.conf import settings
from mobix.render.server import _serve

from .test_sync import Phone, clean, items, nasty  # noqa: F401 (fixtures)

KOTLIN = Path(__file__).parents[1] / "mobix/client/android/app/src/main"


@pytest.fixture(autouse=True)
def turned_on(monkeypatch):
    monkeypatch.setitem(settings._overrides, "SYNC_BACKGROUND", True)
    monkeypatch.setattr(app, "_loaded", True)


def test_sends_and_receives(nasty, tmp_path):
    nasty.rows["r1"] = {"id": "r1", "name": "news", "size": 1}
    with Phone(tmp_path / "a", nasty.url, "secret", items()) as Item:
        Item.objects.create(name="typed offline")
        assert app.background_job("sync") == "done"
        assert sorted(r["name"] for r in nasty.rows.values()) == ["news", "typed offline"]
        assert Item.objects.count() == 2 and sync.status().pending == 0
        assert nasty.requests[0][3]["Authorization"] == "Token secret"


def test_no_internet_is_tried_again_and_loses_nothing(nasty, tmp_path):
    with socket.socket() as s:                       # a port nobody listens on
        s.bind(("127.0.0.1", 0))
        nowhere = f"http://127.0.0.1:{s.getsockname()[1]}/"
    with Phone(tmp_path / "a", nowhere, None, items()) as Item:
        Item.objects.create(name="kept")
        assert app.background_job("send") == "retry"
        assert app.background_job("sync") == "retry"
        assert Item.objects.count() == 1 and sync.status().pending == 1
        settings.configure(SYNC_URL=nasty.url)       # the connection is back
        assert app.background_job("send") == "done"
        assert [r["name"] for r in nasty.rows.values()] == ["kept"] and sync.status().pending == 0


@pytest.mark.parametrize("answer, next_step", [(500, "retry"), (503, "retry"), (429, "retry"), (401, "done"),
                                               (lambda h: (200, b"<html>"), "done")])
def test_a_server_in_trouble(nasty, tmp_path, answer, next_step):
    """Down or busy: Android waits longer each time. A refused token or nonsense: not before the next turn."""
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        Item.objects.create(name="x")
        assert sync.run()
        nasty.script = [answer]
        assert app.background_job("sync") == next_step
        assert Item.objects.count() == 1


def test_a_round_that_is_cut_off_does_not_send_twice(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, None, items(uid="uid")) as Item:
        Item.objects.create(name="once")
        nasty.script = ["lost"]                      # saved there, but Android stopped the job before the answer
        assert app.background_job("send") == "retry"
        assert app.background_job("send") == "done"
        assert app.background_job("sync") == "done"
        assert len(nasty.rows) == 1 and Item.objects.count() == 1
        assert [r[0] for r in nasty.requests].count("POST") == 1


def test_leaving_the_app_without_changes_asks_nobody(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        assert app.background_job("send") == "done" and not nasty.requests
        Item.objects.create(name="refused")
        nasty.script = [400]
        assert app.background_job("send") == "done"
        n = len(nasty.requests)
        assert app.background_job("send") == "done" and len(nasty.requests) == n      # waits for an edit


def test_turned_off_again(nasty, tmp_path, monkeypatch):
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        Item.objects.create(name="x")
        settings.configure(SYNC_BACKGROUND=False)
        assert app.background_job("sync") == "off" and not nasty.requests
        settings.configure(SYNC_BACKGROUND=True, SYNC_URL="")
        assert app.background_job("sync") == "off"
        monkeypatch.setattr(app, "_loaded", False)       # an update that doesn't start: keep the plan
        assert app.background_job("sync") == "done"


def test_an_open_app_shows_what_came_in(nasty, tmp_path, monkeypatch):
    refreshed = []
    monkeypatch.setattr(sync, "_worker", SimpleNamespace(_refresh=lambda: refreshed.append(1)))
    with Phone(tmp_path / "a", nasty.url, None, items()):
        nasty.rows["r1"] = {"id": "r1", "name": "news", "size": 1}
        app.background_job("sync")
        app.background_job("sync")
        assert refreshed == [1]


# ------------------------------------------------------------------ the plan
def planned(platform="android"):
    asked = []
    page = SimpleNamespace(platform=platform, _session=SimpleNamespace(
        ask_phone=lambda method, args, done, error: asked.append((method, args, error))))
    sync._plan_background(SimpleNamespace(page=page))
    return asked


def test_the_phone_is_told_how_often():
    (method, args, _), = planned()
    assert (method, args) == ("background_sync", {"every": 3_600_000})
    settings.configure(SYNC_BACKGROUND_EVERY=60)
    try:
        assert planned()[0][1] == {"every": 900_000}      # Android's least
    finally:
        del settings._overrides["SYNC_BACKGROUND_EVERY"]
    settings.configure(SYNC_BACKGROUND=False)
    assert planned()[0][1] == {"every": 0}                # an update that turns it off takes the plan back
    assert not planned("windows")


def test_permissions_and_checklist(project, capsys, monkeypatch):
    from mobix import phone
    from mobix.cli import main

    assert phone.android_permissions() == phone.BACKGROUND_SYNC
    assert phone.android_permissions(["location"]) == phone.PERMISSIONS["location"]
    monkeypatch.setitem(settings._overrides, "SYNC_BACKGROUND_EVERY", 60)
    main(["check"])
    out = capsys.readouterr().out
    assert "SYNC_URL is empty" in out and "every 15 minutes" in out
    settings.configure(SYNC_BACKGROUND=False)
    assert phone.android_permissions() == []


# ------------------------------------------------------------------ over the socket
async def ask(port, line):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(line)
    try:
        return await asyncio.wait_for(reader.read(), 5)
    except ConnectionError:
        return b""
    finally:
        writer.close()


def test_only_the_apps_own_android_code_may_ask():
    asked = []

    def job(what):
        asked.append(what)
        if what == "crash":
            raise RuntimeError("a bug")
        return "retry"

    async def go():
        port = asyncio.get_running_loop().create_future()
        served = asyncio.create_task(_serve(lambda page: None, "127.0.0.1", 0, "assets", False, port.set_result,
                                            token="abcdefgh", job=job))
        n = await port
        out = [await ask(n, line) for line in (b"JOB abcdefgh sync\n", b"JOB abcdefgX sync\n", b"JOB sync\n", b"JOB \n",
                                               b"JOB abcdefgh crash\n")]
        served.cancel()
        return out
    assert asyncio.run(go()) == [b"retry\n", b"", b"", b"", b"done\n"]
    assert asked == ["sync", "crash"]


@pytest.mark.skipif(_ft.RENDERER != "native", reason="Mobix's own client only")
def test_a_closed_app_is_started_for_it(nasty, tmp_path):
    """The whole way without Android: main.py in a process of its own, no screen, one line over the socket."""
    from mobix.scaffold import create_project

    root = Path(create_project("mysite", directory=str(tmp_path / "mysite"), template="notes"))
    models = next(root.glob("*/models.py"))
    models.write_text("from mobix import db, sync\n\n\n@sync.register('items/')\nclass Note(db.Model):\n"
                      "    title = db.CharField(max_length=200)\n    text = db.TextField(default='')\n", encoding="utf-8")
    with open(root / "mysite" / "settings.py", "a", encoding="utf-8") as f:
        f.write(f'\nSYNC_URL = "{nasty.url}"\nSYNC_BACKGROUND = True\n')
    nasty.rows["r1"] = {"id": "r1", "title": "from the server", "text": ""}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, MOBIX_SETTINGS_MODULE="mysite.settings", MOBIX_PROJECT_DIR=str(root), MOBIX_NO_LAUNCH="1",
               MOBIX_PORT=str(port), MOBIX_TOKEN="abcdefgh", MOBIX_DATA_DIR=str(tmp_path / "data"), MOBIX_DEV="0",
               PYTHONPATH=os.pathsep.join([str(root), str(Path(__file__).parents[1])]))
    proc = subprocess.Popen([sys.executable, "-c", "import mobix; mobix.run()"], cwd=root, env=env)
    try:
        for _ in range(150):                         # like SyncJob.kt: Python is still starting
            try:
                conn = socket.create_connection(("127.0.0.1", port), 1)
                break
            except OSError:
                assert proc.poll() is None
                time.sleep(0.2)
        with conn:
            conn.settimeout(30)
            conn.sendall(b"JOB abcdefgh sync\n")
            assert conn.makefile().readline() == "done\n"
    finally:
        proc.terminate()
        proc.wait(10)
    db.connection.use(str(next((tmp_path / "data").glob("*.sqlite3"))))
    names = [r["name"] for r in db.connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    table = next(n for n in names if n.endswith("note"))
    assert [r["title"] for r in db.connection.execute(f"SELECT title FROM {table}").fetchall()] == ["from the server"]


def test_kotlin_and_python_mean_the_same():
    job = (KOTLIN / "kotlin/uz/neocoder/mobix_client/SyncJob.kt").read_text(encoding="utf-8")
    phone = (KOTLIN / "kotlin/uz/neocoder/mobix_client/Phone.kt").read_text(encoding="utf-8")
    manifest = (KOTLIN / "AndroidManifest.xml").read_text(encoding="utf-8")
    assert '"JOB $code $what\\n"' in job and '"background_sync"' in phone and 'call.argument<Number>("every")' in phone
    assert set(re.findall(r'answer == "(\w+)"', job)) == {"off", "retry"}
    assert re.search(r'android:name="\.SyncJob"\s+android:exported="false"\s+android:permission="android.permission.BIND_JOB', manifest)
