"""Project settings, Django style.

A project made by ``mobix new mysite`` keeps them in ``mysite/settings.py``;
``manage.py`` points ``MOBIX_SETTINGS_MODULE`` at it, like
``DJANGO_SETTINGS_MODULE``. Every upper-case name there becomes an attribute
of :data:`mobix.conf.settings`; anything not set falls back to the defaults
below. Django's names work as you'd expect: ``DATABASES``, ``LANGUAGE_CODE``,
``LANGUAGES`` (codes or ``(code, name)`` pairs), ``LOGIN_URL``,
``LOGIN_REDIRECT_URL`` and ``AUTH_PASSWORD_VALIDATORS``.
"""

from __future__ import annotations

import importlib
import os
import sys
from types import ModuleType
from typing import Any

DEFAULTS: dict[str, Any] = {
    # Identity
    "APP_NAME": "Mobix App",
    "APP_ID": "com.example.mobixapp",  # Android package / bundle id
    "VERSION": "0.1.0",
    "BUILD_NUMBER": 1,
    "DESCRIPTION": "",
    "ORG_NAME": "Example",
    # Built-in apps to turn on, e.g. ["mobix.auth", "mobix.admin"]
    "INSTALLED_APPS": [],
    # Routing
    "ROOT_URLCONF": "urls",
    "INITIAL_ROUTE": "/",
    # Database (SQLite). Relative paths live in the app's data folder.
    "DATABASE": "db.sqlite3",
    "MODELS_MODULE": "models",
    # Server (mobix.sync): "https://example.com/api/"; every how many seconds it looks for news while the app is open
    "SYNC_URL": "",
    "SYNC_EVERY": 60,
    # Also while the app is closed (Android decides the exact moment); every how many seconds, 900 at least
    "SYNC_BACKGROUND": False,
    "SYNC_BACKGROUND_EVERY": 3600,
    # Push notifications (mobix.push): where your server takes the phones' addresses, "https://example.com/api/push/"
    "PUSH_URL": "",
    # Accounts (mobix.auth). LOGIN_ROUTE / LOGIN_REDIRECT take a route name or a URL.
    "LOGIN_ROUTE": "login",
    "LOGIN_REDIRECT": "/",
    "SESSION_DAYS": 30,
    "AUTH_ALLOW_REGISTER": True,
    "PASSWORD_MIN_LENGTH": 8,
    "AUTH_PASSWORD_VALIDATORS": None,   # None = all four checks with PASSWORD_MIN_LENGTH
    # Languages (mobix.i18n): translations in locale/<code>.json
    "LANGUAGE": "en",
    "LANGUAGES": ["en", "uz", "ru"],
    # Look and feel (mobix.theme)
    "THEME": "clean",        # "clean", "material", "soft" or "glass"
    "THEME_COLOR": "indigo",
    "THEME_MODE": "system",  # "light", "dark" or "system"
    "FONT": None,            # None = the theme's font; "Inter", "Manrope", "system" or a file in assets/fonts
    "TRANSITION": None,      # None = the theme's; "slide", "fade", "zoom", "material" or "none"
    "NAV_STYLE": None,       # None = the theme's; "pill" or "material"
    "MOTION": True,          # entrance animations (ui.Appear, ui.Stagger)
    # Dev preview: a phone-shaped window ("pixel7", "iphone15", "small", "fold" or "none")
    "PREVIEW_DEVICE": "pixel7",
    "PREVIEW_LOCATION": (41.3111, 69.2797),   # request.get_location() in the preview window (Tashkent)
    "ADMIN_PORT": 8000,     # mobix runserver / mobix admin: http://127.0.0.1:8000/admin/
    "PREVIEW_WIDTH": 412,   # used only with PREVIEW_DEVICE = "none"
    "PREVIEW_HEIGHT": 892,
    # Extra pip requirements bundled into the APK
    "REQUIREMENTS": [],
    # Android
    "ANDROID_PERMISSIONS": [],   # "location", "notifications", or full names like "android.permission.VIBRATE"
    "SIGNING_KEY_ALIAS": "upload",
}

ENV_SETTINGS_MODULE = "MOBIX_SETTINGS_MODULE"
_MISSING = object()

# Mobix name -> Django name read when the Mobix one isn't set.
DJANGO_NAMES = {
    "LANGUAGE": "LANGUAGE_CODE",
    "DATABASE": "DATABASES",
    "LOGIN_ROUTE": "LOGIN_URL",
    "LOGIN_REDIRECT": "LOGIN_REDIRECT_URL",
}


class Settings:
    """Lazy settings object. Reads the project's settings module on first use."""

    def __init__(self) -> None:
        self._module: ModuleType | None = None
        self._loaded = False
        self._overrides: dict[str, Any] = {}

    def _load(self) -> None:
        name = os.environ.get(ENV_SETTINGS_MODULE, "settings")
        try:
            self._module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:  # error inside the settings file itself
                raise
            self._module = None
        self._loaded = True

    def reload(self) -> None:
        name = os.environ.get(ENV_SETTINGS_MODULE, "settings")
        sys.modules.pop(name, None)
        self._loaded = False

    def configure(self, **values: Any) -> None:
        """Override settings in code (handy for tests and scripts)."""
        self._overrides.update(values)

    def _raw(self, key: str) -> Any:
        if key in self._overrides:
            return self._overrides[key]
        if not self._loaded:
            self._load()
        if self._module is not None and hasattr(self._module, key):
            return getattr(self._module, key)
        return _MISSING

    def __getattr__(self, key: str) -> Any:
        if key.startswith("_"):
            raise AttributeError(key)
        value = self._raw(key)
        if value is _MISSING and key in DJANGO_NAMES:   # Django's name for the same setting
            value = self._raw(DJANGO_NAMES[key])
            if value is not _MISSING and key == "DATABASE":
                value = value.get("default", {}).get("NAME", DEFAULTS["DATABASE"])
        if value is not _MISSING:
            if key == "LANGUAGES":
                value = [v[0] if isinstance(v, (list, tuple)) else v for v in value]
            if key == "DATABASE":
                value = str(value)
            return value
        if key in DEFAULTS:
            return DEFAULTS[key]
        raise AttributeError(f"Setting {key!r} is not defined")

    def as_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in DEFAULTS}


settings = Settings()


def data_dir() -> str:
    """Writable folder for the app's data (database, files).

    On a phone Flet sets ``FLET_APP_STORAGE_DATA``; on the desktop we use the
    project folder so the developer can inspect ``db.sqlite3`` directly.
    """
    path = (os.environ.get("MOBIX_DATA_DIR") or os.environ.get("FLET_APP_STORAGE_DATA")) or os.getcwd()
    os.makedirs(path, exist_ok=True)
    return path
