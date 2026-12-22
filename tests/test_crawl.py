"""Press everything: every screen of every template, every button, switch, field and dialog on it.

Each control's handler is called the way the phone would call it, one at a time from a fresh
copy of the screen. Then the same again with the app emptied by its own "delete all" buttons,
because bugs hide in empty states (0.7.1's finance IntegrityError was one). A red error screen,
or anything Mobix logs as an error (a failed handler, render or background job), fails the test.
"""

import logging
import time
from types import SimpleNamespace

import pytest

from mobix import _ft as ft
from mobix.app import MobixApp
from mobix.render.core import Control
from mobix.scaffold import TEMPLATES

from .test_templates import errors_on, make_project  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(ft.RENDERER != "native", reason="walks the native renderer's controls")

EVENTS = ("on_click", "on_tap", "on_change", "on_submit", "on_select", "on_long_press")
TEXT = "Test 123"


def handlers(root):
    """(path, control, event name) for every pressable thing under root, in a stable order."""
    found, seen = [], set()

    def walk(c, path):
        if id(c) in seen:
            return
        seen.add(id(c))
        if isinstance(c, (list, tuple)):
            for i, x in enumerate(c):
                walk(x, f"{path}[{i}]")
            return
        if not isinstance(c, Control):
            return
        for name, value in list(c.__dict__.items()):
            if name.startswith("_"):
                continue
            if name in EVENTS and callable(value):
                found.append((f"{path}.{name}", c, name))
            elif isinstance(value, (Control, list, tuple)):
                walk(value, f"{path}.{name}")

    walk(root, type(root).__name__)
    return found


def fire(page, control, name):
    """Call the handler like the client would: e.control carries the new value for inputs."""
    value = control.__dict__.get("value")
    if name == "on_change" or name == "on_submit":
        if isinstance(value, bool):
            control.value = not value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            control.value = value
        elif isinstance(control, ft.TextField) or isinstance(value, str) or value is None:
            if isinstance(control, (ft.TextField,)):
                control.value = TEXT
    event = SimpleNamespace(control=control, name=name.removeprefix("on_"), page=page,
                            data=None if control.value is None else str(control.value))
    getattr(control, name)(event)


class Problems(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.records = []

    def emit(self, record):
        self.records.append(record)


def route_urls(app):
    """Every screen: plain routes, and routes with an id filled with the first few ids."""
    urls = []
    for r in app.router.patterns:
        if "<" not in r.pattern:
            urls.append(r.pattern if r.pattern.startswith("/") else "/" + r.pattern)
        elif r.pattern.count("<") == 1 and "<int:" in r.pattern:
            for pk in (1, 2):
                urls.append("/" + r.pattern.split("<")[0].lstrip("/") + str(pk) + r.pattern.split(">", 1)[1])
    return list(dict.fromkeys(urls))


def crawl(app, page, problems, label):
    """Open each screen, press each handler on it (from a fresh copy each time). Returns what broke."""
    broken = []
    for url in route_urls(app):
        app.navigate(url, replace=True)
        if errors_on(page):
            from mobix.i18n import gettext   # a language switch may have been pressed

            not_found = page.views[-1].appbar.title.value == gettext("Not found")
            if not not_found:   # an id that does not exist (yet): "Not found" is the right answer
                broken.append((label, url, "opening", [r.getMessage() for r in problems.records]))
            problems.records.clear()
            continue
        count = len(handlers(page.views[-1]))
        for i in range(count):
            app.navigate(url, replace=True)
            page.dialogs.clear()
            todo = handlers(page.views[-1])
            if i >= len(todo):
                break
            path, control, name = todo[i]
            try:
                fire(page, control, name)
                for dialog in list(page.dialogs):          # confirmations: press their buttons too
                    for dpath, dc, dn in handlers(dialog):
                        fire(page, dc, dn)
            except Exception as exc:   # noqa: BLE001  a handler that raises
                broken.append((label, url, path, f"{type(exc).__name__}: {exc}"))
                continue
            if errors_on(page) or problems.records:
                broken.append((label, url, path, [r.getMessage() + " " + str(r.exc_info and r.exc_info[1])
                                                 for r in problems.records]
                               or [v.route for v in errors_on(page)]))
                problems.records.clear()
    return broken


DELETE_ALL = {"finance": "Delete all transactions", "chat": "Clear all chats"}


@pytest.fixture(autouse=True)
def _undo_switches():
    """The crawl presses the theme and language pickers too: put them back for the next tests."""
    yield
    from mobix import i18n, theme

    theme.reset()
    i18n.reset()


@pytest.mark.parametrize("template", list(TEMPLATES))
def test_press_everything(make_project, fake_page, template, monkeypatch):  # noqa: F811
    make_project(template)
    monkeypatch.setattr(time, "sleep", lambda s: None)     # demo bots "think"; not in tests
    fake_page.launch_url = lambda *a, **k: None
    problems = Problems()
    logging.getLogger("mobix").addHandler(problems)
    try:
        app = MobixApp(fake_page, dev=False)               # as in an APK
        app.start()
        broken = crawl(app, fake_page, problems, "full")
        if template in DELETE_ALL:                         # the app emptied by its own button
            from mobix import i18n

            i18n.activate("en")                            # the crawl pressed the language switch too
            app.navigate("settings", replace=True)
            pressed = 0
            for path, control, name in handlers(fake_page.views[-1]):
                if DELETE_ALL[template] in _texts(control):
                    fire(fake_page, control, name)
                    pressed += 1
            assert pressed, f"no {DELETE_ALL[template]!r} button"
            broken += crawl(app, fake_page, problems, "emptied")
        from mobix import db
        for model in list(db.registry.values()):           # and with every table empty
            if not model._meta.table.startswith(("mobix_", "auth_")):
                model.objects.all().delete()
        broken += crawl(app, fake_page, problems, "empty tables")
    finally:
        logging.getLogger("mobix").removeHandler(problems)
    assert not broken, "\n".join(map(str, broken))


def _texts(control):
    out = []

    def walk(c):
        if isinstance(c, ft.Text) and c.value:
            out.append(c.value)
        if isinstance(c, Control):
            for v in c.__dict__.values():
                if isinstance(v, (Control, list, tuple)):
                    walk(v)
        elif isinstance(c, (list, tuple)):
            for x in c:
                walk(x)
    walk(control)
    return out


@pytest.mark.parametrize("name", ["books", "gallery", "livechat", "places"])
def test_press_everything_in_examples(name, tmp_path, fake_page, monkeypatch):
    """The example projects too; livechat talks to a relay started for the test."""
    import shutil
    from pathlib import Path

    from mobix import db, realtime
    from mobix.conf import settings

    from .conftest import open_project, purge_modules

    src = Path(__file__).resolve().parent.parent / "examples" / name
    path = tmp_path / name
    shutil.copytree(src, path, ignore=shutil.ignore_patterns("db.sqlite3*", "__pycache__", "build", "dist"))
    stop = None
    if name == "livechat":
        port, stop = realtime.start_relay()
        cfg = path / "livechat" / "settings.py"
        cfg.write_text(cfg.read_text().replace("ws://127.0.0.1:8765/", f"ws://127.0.0.1:{port}/"))
    open_project(path, monkeypatch)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    problems = Problems()
    logging.getLogger("mobix").addHandler(problems)
    try:
        app = MobixApp(fake_page, dev=False)
        app.start()
        broken = crawl(app, fake_page, problems, name)
    finally:
        logging.getLogger("mobix").removeHandler(problems)
        realtime.close_all()
        if stop:
            stop()
        purge_modules(tmp_path)
        db.registry.clear()
        db.connection.close()
        settings.reload()
    assert not broken, "\n".join(map(str, broken))
