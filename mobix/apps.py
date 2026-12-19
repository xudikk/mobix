"""App configuration, Django style.

    # notes/apps.py
    from mobix.apps import AppConfig

    class NotesConfig(AppConfig):
        name = "notes"
        verbose_name = "Notes"

        def ready(self):
            ...   # runs once the app's models are loaded

INSTALLED_APPS takes the app's package ("notes") or the config's path
("notes.apps.NotesConfig"). The admin groups models under ``verbose_name``.
"""

from __future__ import annotations

import importlib
import inspect
from typing import Any

registry: dict[str, "AppConfig"] = {}


class AppConfig:
    name: str = ""
    label: str = ""
    verbose_name: str = ""

    def __init__(self, app_name: str | None = None, module: Any = None) -> None:
        self.name = app_name or self.name
        self.label = self.label or self.name.rsplit(".", 1)[-1]
        self.verbose_name = self.verbose_name or self.label.replace("_", " ").title()
        self.module = module

    def ready(self) -> None:
        """Override to run code when Mobix starts the app."""

    def __repr__(self) -> str:
        return f"<{type(self).__name__}: {self.label}>"


def config_for(entry: str) -> AppConfig:
    """The AppConfig for one INSTALLED_APPS entry (a package, or 'pkg.apps.SomeConfig')."""
    try:
        module = importlib.import_module(entry)
    except ModuleNotFoundError as exc:
        if exc.name == entry and "." in entry:  # 'notes.apps.NotesConfig'
            mod_name, _, cls_name = entry.rpartition(".")
            cls = getattr(importlib.import_module(mod_name), cls_name)
            cfg = cls()
            cfg.module = importlib.import_module(cfg.name)
            return cfg
        raise
    if hasattr(module, "__path__") and not entry.startswith("mobix"):
        try:
            apps_mod = importlib.import_module(f"{entry}.apps")
        except ModuleNotFoundError as exc:
            if exc.name != f"{entry}.apps":
                raise
        else:
            for _, obj in inspect.getmembers(apps_mod, inspect.isclass):
                if issubclass(obj, AppConfig) and obj is not AppConfig and (obj.name or entry) == entry:
                    return obj(entry, module)
    cfg = AppConfig(entry, module)
    if entry == "mobix.auth":
        cfg.verbose_name = "Accounts"
    return cfg


def get_app_config(label: str) -> AppConfig:
    return registry[label]


def get_app_configs() -> list[AppConfig]:
    return list(registry.values())
