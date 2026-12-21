"""Translations.

    # settings.py
    LANGUAGE = "uz"                 # default language
    LANGUAGES = ["en", "uz", "ru"]

    # locale/uz.json
    {"Notes": "Eslatmalar", "{count} left": "{count} ta qoldi"}

    # views.py
    from mobix.i18n import _
    ui.Text(_("{count} left", count=3))

Missing translations fall back to the English text, so an app works before
it is translated. Mobix's own screens (login, sign up, account, admin, form
errors) come translated to Uzbek (uz) and Russian (ru); English is the
default. ``i18n.activate("ru")`` switches language at runtime; the
choice is remembered on the device.
"""

from __future__ import annotations

import json
import os
from typing import Any

from .conf import settings

_catalogs: dict[str, dict[str, str]] = {}
_active: str | None = None


def _project_dir() -> str:
    return os.environ.get("MOBIX_PROJECT_DIR", os.getcwd())


BUILTIN_DIR = os.path.join(os.path.dirname(__file__), "locale")


def _read(path: str) -> dict[str, str]:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def load(lang: str) -> dict[str, str]:
    """Mobix's own translations (login, admin, forms…), overridden by the project's locale/<lang>.json."""
    if lang not in _catalogs:
        catalog = _read(os.path.join(BUILTIN_DIR, f"{lang}.json"))
        catalog.update(_read(os.path.join(_project_dir(), "locale", f"{lang}.json")))
        _catalogs[lang] = catalog
    return _catalogs[lang]


def available() -> list[str]:
    """Languages Mobix itself ships translations for (English is the source)."""
    return ["en"] + sorted(f[:-5] for f in os.listdir(BUILTIN_DIR) if f.endswith(".json"))


def get_language() -> str:
    global _active
    if _active is None:
        try:
            from . import storage

            _active = storage.get("mobix.language") or settings.LANGUAGE
        except Exception:
            _active = settings.LANGUAGE
    return _active


def activate(lang: str, remember: bool = True) -> None:
    global _active
    _active = lang
    if remember:
        from . import storage

        storage.set("mobix.language", lang)


def gettext(text: str, /, **values: Any) -> str:
    lang = get_language()
    translated = (load(lang).get(text) if lang != "en" else None) or text
    return translated.format(**values) if values else translated


_ = gettext


def reset() -> None:
    """Forget cached catalogs (dev reload picks up edited locale files)."""
    global _active
    _catalogs.clear()
    _active = None
