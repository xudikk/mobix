"""Testing, Django style: ``tests.py`` in each app, run with ``python manage.py test``.

    from mobix.test import TestCase
    from .models import Note

    class NoteTests(TestCase):
        def test_list(self):
            Note.objects.create(title="Milk")
            screen = self.open("notes:index")        # a route name or a URL
            self.assertIn("Milk", screen.texts)
            screen.tap("Milk")                       # press the control showing that text
            self.assertEqual(self.app.stack[-1][0].url, "/notes/1")

Every test starts with an empty in-memory database with all tables made.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any


class _Page:
    """Just enough of a flet Page to run screens without a window."""

    def __init__(self) -> None:
        self.views: list[Any] = []
        self.dialogs: list[Any] = []
        self.actions: list[tuple] = []
        self.web = False
        self.window = SimpleNamespace(width=None, height=None, resizable=True, always_on_top=False)
        self.title = ""
        self.data = None
        # What the phone answers: page.phone_answers["location"] = (41.3, 69.2), or a PhoneError("denied").
        # "camera" and "pick" take a list of PhoneFile. What was asked is in page.actions.
        self.phone_answers: dict[str, Any] = {}

    def update(self, *controls: Any) -> None:
        pass

    def __getattr__(self, name: str) -> Any:
        if name in ("open_url", "copy", "share", "haptic"):      # recorded: page.actions == [("copy", "text")]
            return lambda *args, **kw: self.actions.append((name, *args))
        raise AttributeError(name)

    def show_dialog(self, dialog: Any) -> None:
        self.dialogs.append(dialog)

    def pop_dialog(self) -> None:
        if self.dialogs:
            self.dialogs.pop()


def walk(control: Any) -> list[Any]:
    """Every control inside ``control`` (app bar, body, tabs, buttons...)."""
    out: list[Any] = []
    seen: set[int] = set()

    def visit(c: Any) -> None:
        if c is None or id(c) in seen or not hasattr(c, "__dict__"):
            return
        seen.add(id(c))
        out.append(c)
        for attr in ("appbar", "title", "leading", "actions", "content", "controls", "floating_action_button",
                     "navigation_bar", "bottom_appbar", "destinations", "subtitle", "trailing"):
            value = getattr(c, attr, None)
            if isinstance(value, (list, tuple)):
                for v in value:
                    visit(v)
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                visit(value)

    visit(control)
    return out


class ScreenResult:
    def __init__(self, view: Any) -> None:
        self.view = view
        self.controls = walk(view)

    @property
    def error(self) -> bool:
        return getattr(self.view, "data", None) == "mobix-error"

    @property
    def texts(self) -> list[str]:
        out = []
        for c in self.controls:
            for attr in ("value", "label", "text", "hint_text"):
                v = getattr(c, attr, None)
                if isinstance(v, str) and v:
                    out.append(v)
        return out

    def find(self, kind: type) -> list[Any]:
        return [c for c in self.controls if isinstance(c, kind)]

    def tap(self, text: str) -> None:
        """Press the first tappable control that shows ``text`` (buttons, ui.Pressable cards...)."""
        for c in self.controls:
            handler = getattr(c, "on_click", None) or getattr(c, "on_tap", None)
            if handler and text in ScreenResult(c).texts:
                handler(SimpleNamespace(control=c))
                return
        raise AssertionError(f"Nothing to tap that shows {text!r}")


class TestCase(unittest.TestCase):
    """A unittest TestCase with a fresh database and a Mobix app to open screens in."""

    def setUp(self) -> None:
        super().setUp()
        from . import db
        from .app import MobixApp

        db.connection.use(":memory:")
        db.migrate()
        self.page = _Page()
        self.app = MobixApp(self.page)

    def tearDown(self) -> None:
        from . import db

        db.connection.close()
        super().tearDown()

    def open(self, target: str, **params: Any) -> ScreenResult:
        """Open a screen by route name or URL and return what it shows."""
        self.app.navigate(target, replace=True, **params)
        return ScreenResult(self.page.views[-1])

    @property
    def screen(self) -> ScreenResult:
        return ScreenResult(self.page.views[-1])

    def login(self, user: Any) -> None:
        """Act as ``user`` for the next screens."""
        self.app.user = user
