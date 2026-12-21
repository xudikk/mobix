"""Drive the generated sample project end to end without a window."""

import time

from mobix import _ft as ft

from mobix.app import MobixApp
from mobix.dev import Reloader, _relevant


def texts(control):
    """All Text values inside a control tree."""
    out = []

    def walk(c):
        if isinstance(c, ft.Text) and c.value:
            out.append(c.value)
        for attr in ("controls", "content", "title", "leading", "trailing"):
            v = getattr(c, attr, None)
            if isinstance(v, list):
                for x in v:
                    walk(x)
            elif isinstance(v, ft.Control):
                walk(v)

    walk(control)
    return out


def find(control, kind):
    found = []

    def walk(c):
        if isinstance(c, kind):
            found.append(c)
        for attr in ("controls", "content", "leading", "trailing", "appbar"):
            v = getattr(c, attr, None)
            if isinstance(v, list):
                for x in v:
                    walk(x)
            elif isinstance(v, ft.Control):
                walk(v)

    walk(control)
    return found


def test_sample_app_flow(project, fake_page):
    app = MobixApp(fake_page, dev=True)
    assert fake_page.window.width == 412 and fake_page.window.always_on_top
    app.start()
    home = fake_page.views[-1]
    assert home.appbar.title.value == "Mysite"
    assert "No notes yet. Add your first one above." in texts(home)

    field = find(home, ft.TextField)[0]
    field.value = "Buy milk"
    field.on_submit(None)  # what pressing Enter does
    home = fake_page.views[-1]
    assert "Buy milk" in texts(home) and "1 of 1 left" in texts(home)

    tile = find(home, ft.ListTile)[0]
    tile.on_click(None)
    assert len(fake_page.views) == 2
    detail = fake_page.views[-1]
    assert detail.route == "/notes/1" and detail.appbar.title.value == "Note"

    title_field = find(detail, ft.TextField)[0]
    title_field.value = "Buy oat milk"
    find(detail, ft.FilledButton)[0].on_click(None)  # Save -> back(refresh=True)
    assert len(fake_page.views) == 1
    assert "Buy oat milk" in texts(fake_page.views[-1])
    assert fake_page.dialogs  # "Saved" toast

    app.navigate("about")
    assert "1 notes stored on this device." in texts(fake_page.views[-1])
    app.back()
    assert len(fake_page.views) == 1


def test_errors_show_on_screen(project, fake_page):
    app = MobixApp(fake_page, dev=True)
    app.navigate("/nowhere", replace=True)
    view = fake_page.views[-1]
    assert view.appbar.title.value == "Screen not found"
    app.navigate("/notes/999")  # Note.DoesNotExist inside the view
    assert fake_page.views[-1].appbar.title.value == "Not found"   # like Http404, with the details in dev


def test_hot_reload_keeps_screen(project, fake_page):
    app = MobixApp(fake_page, dev=True)
    app.start()
    app.navigate("about")
    views_py = project / "notes" / "views.py"
    views_py.write_text(views_py.read_text().replace('title=_("About")', 'title="About us"'))
    app.reload_code()
    assert [v.route for v in fake_page.views] == ["/", "/about"]
    assert fake_page.views[-1].appbar.title.value == "About us"

    # A syntax error shows a red error screen instead of killing the preview...
    views_py.write_text(views_py.read_text() + "\ndef broken(:\n")
    app.reload_code()
    assert fake_page.views[-1].appbar.title.value == "SyntaxError"
    # ...and fixing it brings the screens back.
    views_py.write_text(views_py.read_text().replace("\ndef broken(:\n", "\n"))
    app.reload_code()
    assert fake_page.views[-1].appbar.title.value == "Mysite"


def test_reloader_debounce(project, fake_page):
    calls = []

    class Page(type(fake_page)):
        def run_task(self, coro_fn):
            calls.append(coro_fn)

    page = Page()
    app = MobixApp(page, dev=True)
    r = Reloader(app, str(project), delay=0.05)
    for _ in range(5):
        r.file_changed(str(project / "notes" / "views.py"))
    r.file_changed(str(project / "db.sqlite3"))
    r.file_changed(str(project / "build" / "x.py"))
    time.sleep(0.3)
    assert len(calls) == 1
    assert not _relevant(str(project / "__pycache__" / "a.py"), str(project))
    assert _relevant(str(project / "assets" / "icon.png"), str(project))


def test_prepared_project_is_used_once(project, fake_page, monkeypatch):
    """A built app loads the project while Flutter starts; the first window uses that load."""
    from mobix import app as mapp

    mapp.prepare()
    assert mapp._prepared
    calls = []
    real = mapp.load_code
    monkeypatch.setattr(mapp, "load_code", lambda: calls.append(1) or real())
    app = MobixApp(fake_page)
    assert calls == [] and mapp._prepared is None      # used, not loaded twice
    app.start()
    assert fake_page.views
    MobixApp(fake_page)                                 # a second window loads normally
    assert calls == [1]


def test_reloader_stops_with_its_window(project, fake_page):
    app = MobixApp(fake_page, dev=True)
    r = Reloader(app, str(project), delay=0.01)
    r.stop()
    r.file_changed(str(project / "app" / "views.py"))
    assert r._timer is None and not r._changed


def _break(app, name, exc):
    """Make the screen called ``name`` raise ``exc`` (returns a switch to fix it again)."""
    route = next(r for r in app.router.patterns if r.name == name)
    good, state = route.view, {"broken": True}

    def view(request, **kw):
        if state["broken"]:
            raise exc
        return good(request, **kw)
    route.view = view
    return state


def test_release_error_screen_says_what_broke(project, fake_page):
    import sqlite3

    app = MobixApp(fake_page, dev=False)       # like an APK
    app.start()
    state = _break(app, "about", sqlite3.IntegrityError("UNIQUE constraint failed: wallet_budget.category"))
    app.navigate("about")
    view = fake_page.views[-1]
    shown = texts(view)
    assert view.appbar.title.value == "Something went wrong."
    assert "IntegrityError: UNIQUE constraint failed: wallet_budget.category" in shown
    assert not any("Traceback" in t for t in shown)               # no traceback for the people using the app
    labels = [b.content if isinstance(b.content, str) else getattr(b, "text", None)
              for b in find(view, ft.FilledButton) + find(view, ft.OutlinedButton)]
    assert len(labels) == 2                                         # Try again, Back
    state["broken"] = False
    find(view, ft.FilledButton)[0].on_click(None)                   # Try again
    assert fake_page.views[-1].appbar.title.value == "About" and len(fake_page.views) == 2
    state["broken"] = True
    app.navigate("about")
    find(fake_page.views[-1], ft.OutlinedButton)[0].on_click(None)  # Back
    assert len(fake_page.views) == 2 and fake_page.views[-1].appbar.title.value == "About"


def test_release_refresh_error_keeps_the_screen(project, fake_page):
    app = MobixApp(fake_page, dev=False)
    app.start()
    home = fake_page.views[-1]
    _break(app, "home", ValueError("boom"))
    app.refresh()
    assert fake_page.views[-1] is home and home.data != "mobix-error"   # still on the same screen
    assert any("ValueError: boom" in t for d in fake_page.dialogs for t in texts(d))


def test_dev_error_screen_has_traceback_and_retry(project, fake_page):
    app = MobixApp(fake_page, dev=True)
    app.start()
    _break(app, "about", KeyError("x"))
    app.navigate("about")
    view = fake_page.views[-1]
    assert view.appbar.title.value == "KeyError" and any("Traceback" in t for t in texts(view))
    assert find(view, ft.FilledButton)                              # Try again


def test_failing_button_handler_shows_a_message(project, fake_page):
    app = MobixApp(fake_page, dev=False)
    app.start()
    fake_page.__dict__["_mobix_on_error"](RuntimeError("disk full"))
    assert any("RuntimeError: disk full" in t for d in fake_page.dialogs for t in texts(d))
