import os
import sys
from types import SimpleNamespace

import pytest

from mobix import db
from mobix.conf import settings


class FakePage:
    """Just enough of flet.Page to drive MobixApp without a window."""

    def __init__(self):
        self.views = []
        self.updates = 0
        self.dialogs = []
        self.web = False
        self.window = SimpleNamespace(width=None, height=None, resizable=True, always_on_top=False)
        self.title = ""
        self.data = None

    def update(self, *controls):
        self.updates += 1

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)


@pytest.fixture
def fake_page():
    return FakePage()


@pytest.fixture
def memory_db():
    db.connection.use(":memory:")
    yield db.connection
    db.connection.close()


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A fresh `mobix new` project, importable, with an in-memory database."""
    from mobix.scaffold import create_project

    path = create_project("notes", directory=str(tmp_path / "notes"), template="notes")
    monkeypatch.chdir(path)
    monkeypatch.syspath_prepend(str(path))
    monkeypatch.setenv("MOBIX_PROJECT_DIR", str(path))
    for name in ("settings", "urls", "views", "models"):
        sys.modules.pop(name, None)
    settings.reload()
    db.registry.clear()
    from mobix import admin
    admin.site.clear()
    db.connection.use(":memory:")
    yield path
    for name in ("settings", "urls", "views", "models"):
        sys.modules.pop(name, None)
    db.registry.clear()
    db.connection.close()
    settings.reload()


@pytest.fixture(autouse=True)
def _no_device_frame(monkeypatch):
    """Tests look at the app's own views; the phone frame has its own test."""
    monkeypatch.setenv("MOBIX_DEVICE", "none")
