"""UI building blocks.

Mobix renders with Flutter through Flet's widget set, so every Flet control is
available here: ``ui.Text``, ``ui.Column``, ``ui.TextField``, ``ui.ListTile``,
``ui.Icons``, ``ui.Colors`` and so on. See https://flet.dev/docs/controls for
the full list.

On top of them Mobix adds components that follow the app's theme
(mobix.theme): ``ui.Surface``, ``ui.ListItem``, ``ui.Carousel``, ``ui.Promo``,
``ui.StatCard``, ``ui.LineChart``, ``ui.ProfileHeader``, ``ui.SettingsGroup``,
``ui.Empty`` ... and motion: ``ui.Appear``, ``ui.Stagger``, ``ui.Pressable``,
``ui.Skeleton``, ``ui.Deferred``, ``ui.Hero``. ``ui.icon("home")`` gives a
Material icon in the theme's style.
"""

from __future__ import annotations

from typing import Any

from . import _ft


_MOTION = {"Appear", "Stagger", "Pressable", "Skeleton", "SkeletonList", "SkeletonCard", "Deferred", "Hero"}
_CHARTS = {"LineChart", "BarChart", "Donut", "Sparkline"}
_COMPONENTS = {"Surface", "Section", "Tag", "IconBadge", "Avatar", "Cover", "Heading", "Button", "SearchField",
               "ChipBar", "ListItem", "StatCard", "Progress", "Promo", "Carousel", "HorizontalList", "Grid",
               "Empty", "ProfileHeader", "SettingsItem", "SettingsGroup", "ThemeModeSwitch", "ThemePicker",
               "gradient", "NavBar", "IconAction", "Header", "Stepper", "Rating", "Segmented",
               "LanguageSwitch"}


def __getattr__(name: str) -> Any:
    # Mobix components first, then every Flet control, looked up on first use. A star
    # import would load all ~400 controls at start-up (hundreds of ms).
    if name in _COMPONENTS:
        from . import components
        return getattr(components, name)
    if name in _MOTION:
        from . import motion
        return getattr(motion, name)
    if name in _CHARTS:
        from . import charts
        return getattr(charts, name)
    if name == "Markdown":
        from .markdown import Markdown
        return Markdown
    try:
        return getattr(_ft, name)
    except AttributeError:
        raise AttributeError(f"mobix.ui has no attribute {name!r}") from None


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(dir(_ft)) | _MOTION | _CHARTS | _COMPONENTS | {"Markdown"})


def icon(name: str, selected: bool = False) -> Any:
    """A Material icon by name in the theme's style: ``ui.icon("home")``."""
    from .theme import icon as _icon
    return _icon(name, selected)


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
