"""Mobix: build Android apps in Python, the Django way.

Developed by Xudoyberdi Egamberdiyev.

    pip install mobix
    mobix new notes
    cd notes
    mobix runserver      # live phone preview, reloads on save
    mobix build apk      # one command, one APK

The public API is small on purpose:

* ``mobix.path``      declare a screen in ``urls.py``
* ``mobix.Screen``    what a view returns
* ``mobix.Request``   what a view receives
* ``mobix.db``        models and queries over SQLite
* ``mobix.migrations``  rename, remove and convert fields without losing data
* ``mobix.sync``      keep models in step with a Django / REST server, offline too
* ``mobix.push``      notifications from your server, also while the app is closed
* ``mobix.ui``        every Flutter widget (via Flet) plus themed components, charts and motion
* ``mobix.theme``     the design system: THEME = "clean" | "material" | "soft" | "glass"
* ``mobix.forms``     forms with validation (and ModelForm)
* ``mobix.auth``      users, login, sign up, ``login_required``
* ``mobix.admin``     admin website for your models (mobix runserver / mobix admin)
* ``mobix.http``      HTTPS/JSON client for your API
* ``mobix.storage``   persistent key-value storage
* ``mobix.i18n``      translations (``_("text")``)
* ``mobix.settings``  the project's ``settings.py`` with defaults
* ``mobix.run``       start the app (called from ``main.py``)
"""

from __future__ import annotations

__version__ = "0.10.0"
__author__ = "Xudoyberdi Egamberdiyev"

from . import db, forms, ui
from .conf import settings
from .screens import Redirect, Request, Screen, Tab
from .urls import NoReverseMatch, Resolver404, include, path


def run(dev: bool | None = None) -> None:
    from .app import run as _run

    _run(dev=dev)


__all__ = [
    "__version__", "db", "forms", "ui", "settings", "Redirect", "Request", "Screen", "Tab", "include", "path",
    "NoReverseMatch", "Resolver404", "run",
]


def __getattr__(name: str):
    # auth and admin are imported on first use so apps without accounts stay light
    if name in ("auth", "admin", "http", "storage", "i18n", "theme", "migrations", "sync", "push"):
        import importlib

        return importlib.import_module(f"mobix.{name}")
    raise AttributeError(f"module 'mobix' has no attribute {name!r}")
