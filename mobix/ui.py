"""UI building blocks.

Mobix renders with Flutter through Flet's widget set, so every Flet control is
available here: ``ui.Text``, ``ui.Column``, ``ui.TextField``, ``ui.ListTile``,
``ui.Icons``, ``ui.Colors`` and so on. See https://flet.dev/docs/controls for
the full list. A few Mobix helpers are added on top.
"""

from __future__ import annotations

from typing import Any

import flet as _ft


def __getattr__(name: str) -> Any:
    # Every Flet control, looked up on first use. A star import would load all
    # ~400 controls at start-up (hundreds of ms); this loads only what you use.
    try:
        return getattr(_ft, name)
    except AttributeError:
        raise AttributeError(f"mobix.ui has no attribute {name!r}") from None


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(dir(_ft)))


def Title(text: str, **kw: Any) -> _ft.Text:
    """Large heading text."""
    kw.setdefault("theme_style", _ft.TextThemeStyle.HEADLINE_SMALL)
    kw.setdefault("weight", _ft.FontWeight.BOLD)
    return _ft.Text(text, **kw)


def Muted(text: str, **kw: Any) -> _ft.Text:
    """Small grey text for hints and captions."""
    kw.setdefault("size", 13)
    kw.setdefault("color", _ft.Colors.ON_SURFACE_VARIANT)
    return _ft.Text(text, **kw)


def Empty(text: str, icon: Any = None) -> _ft.Container:
    """Friendly placeholder for an empty list."""
    return _ft.Container(
        content=_ft.Column(
            [_ft.Icon(icon or _ft.Icons.INBOX_OUTLINED, size=48, color=_ft.Colors.OUTLINE),
             Muted(text, text_align=_ft.TextAlign.CENTER)],
            horizontal_alignment=_ft.CrossAxisAlignment.CENTER,
        ),
        padding=40,
        alignment=_ft.Alignment.CENTER,
    )


LANGUAGE_NAMES = {"en": "English", "uz": "O'zbekcha", "ru": "Русский"}


def LanguagePicker(request: Any, **kw: Any) -> _ft.Dropdown:
    """A dropdown of settings.LANGUAGES that switches the app's language at once."""
    from . import i18n
    from .conf import settings

    def change(e: Any) -> None:
        i18n.activate(e.control.value)
        request.app.rerender_all()

    kw.setdefault("label", i18n.gettext("Language"))
    return _ft.Dropdown(
        value=i18n.get_language(),
        options=[_ft.DropdownOption(key=c, text=LANGUAGE_NAMES.get(c, c)) for c in settings.LANGUAGES],
        on_select=change,
        **kw,
    )
