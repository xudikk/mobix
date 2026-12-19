"""Mobix: build Android apps in Python, the Django way.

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
* ``mobix.ui``        every Flutter widget (via Flet) plus a few helpers
* ``mobix.settings``  the project's ``settings.py`` with defaults
* ``mobix.run``       start the app (called from ``main.py``)
"""

from __future__ import annotations

__version__ = "0.1.0"

from . import db, ui
from .conf import settings
from .screens import Request, Screen
from .urls import NoReverseMatch, Resolver404, path


def run(dev: bool | None = None) -> None:
    from .app import run as _run

    _run(dev=dev)


__all__ = [
    "__version__", "db", "ui", "settings", "Request", "Screen", "path",
    "NoReverseMatch", "Resolver404", "run",
]
