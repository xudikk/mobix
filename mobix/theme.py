"""Mobix's design system: ready-made looks for the whole app, set in one line.

    # settings.py
    THEME = "clean"          # "clean" (default), "material", "soft" or "glass"
    THEME_COLOR = "indigo"   # a colour name below or any hex, e.g. "#0ea5e9"
    THEME_MODE = "system"    # "light", "dark" or "system"

Every theme sets the colours, the font, corner radii, shadows, the bottom
navigation style and the screen transition. Mobix's own components
(``ui.Surface``, ``ui.Carousel``, ``ui.LineChart`` ...) read the same tokens,
so a whole app changes its look when you change one setting.

* **clean**    calm and minimal: white cards with a hairline border, Inter.
* **material** Google's Material 3, as Flutter draws it.
* **soft**     rounder, pastel background, gentle coloured shadows.
* **glass**    frosted cards over a deep gradient with a light accent glow.
               It is the most striking one; the glow stays subtle on purpose.

Users can switch light/dark at run time (``ui.ThemeModeSwitch``); the choice is
remembered on the phone.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from . import _ft as ft

FONTS_DIR = Path(__file__).parent / "fonts"

# Accent colours by name: (main, second colour for gradients).
ACCENTS: dict[str, tuple[str, str]] = {
    "indigo": ("#4F46E5", "#7C3AED"),
    "violet": ("#7C3AED", "#C026D3"),
    "purple": ("#9333EA", "#DB2777"),
    "blue": ("#2563EB", "#0EA5E9"),
    "sky": ("#0284C7", "#06B6D4"),
    "cyan": ("#0891B2", "#14B8A6"),
    "teal": ("#0D9488", "#22C55E"),
    "green": ("#16A34A", "#65A30D"),
    "emerald": ("#059669", "#0D9488"),
    "lime": ("#65A30D", "#CA8A04"),
    "amber": ("#D97706", "#EA580C"),
    "orange": ("#EA580C", "#E11D48"),
    "red": ("#DC2626", "#DB2777"),
    "rose": ("#E11D48", "#9333EA"),
    "pink": ("#DB2777", "#9333EA"),
    "slate": ("#334155", "#64748B"),
    "black": ("#111827", "#4B5563"),
}

THEMES = ("clean", "material", "soft", "glass")
TRANSITIONS = ("slide", "fade", "zoom", "material", "none")


@dataclass(frozen=True)
class Tokens:
    """The colours of one mode (light or dark) of a theme."""

    bg: str                         # page background (solid)
    gradient: tuple[str, ...] = ()  # page background gradient, top-left to bottom-right (optional)
    card: str = "#FFFFFF"           # cards and sheets
    card_border: str | None = None  # hairline around cards
    text: str = "#0F172A"
    muted: str = "#64748B"
    line: str = "#E5E7EB"           # dividers, input fill edges
    field: str = "#F1F5F9"          # input background
    shadow: str = "#140F172A"       # card shadow colour (with alpha)
    nav: str = "#FFFFFF"            # bottom navigation background
    glow: float = 0.0               # 0..1, how much the accent glows on primary things
    blur: float = 0.0               # backdrop blur behind cards (glass)


@dataclass(frozen=True)
class Theme:
    name: str
    accent: str = "#4F46E5"
    accent2: str = "#7C3AED"
    light: Tokens = field(default_factory=lambda: Tokens(bg="#F7F8FA"))
    dark: Tokens = field(default_factory=lambda: Tokens(bg="#0E0F13", text="#F8FAFC"))
    font: str | None = "Inter"           # body font (None = the platform's, Roboto on Android)
    display_font: str | None = None      # headings; None = same as font
    radius: int = 16                     # cards
    button_radius: int = 14
    field_radius: int = 14
    nav_style: str = "pill"              # "pill" (Mobix's animated bar) or "material"
    transition: str = "slide"
    icon_style: str = "rounded"          # "rounded", "outlined", "sharp" or "" (filled)
    card_shadow: bool = True
    material3_seed: bool = False         # let Material derive every colour from the accent

    def tokens(self, dark: bool) -> Tokens:
        return self.dark if dark else self.light

    @property
    def gradient(self) -> list[str]:
        return [self.accent, self.accent2]


def _clean(a: str, a2: str) -> Theme:
    return Theme(
        name="clean", accent=a, accent2=a2,
        light=Tokens(bg="#F6F7F9", card="#FFFFFF", card_border="#ECEEF2", text="#0F172A", muted="#667085",
                     line="#E6E8EC", field="#EFF1F5", shadow="#0D101828", nav="#FFFFFF"),
        dark=Tokens(bg="#0C0D10", card="#16181D", card_border="#23262D", text="#F5F7FA", muted="#98A2B3",
                    line="#262A31", field="#1D2026", shadow="#40000000", nav="#121418"),
        font="Inter", display_font="Inter", radius=18, button_radius=14, field_radius=14,
        nav_style="pill", transition="slide", icon_style="rounded",
    )


def _material(a: str, a2: str) -> Theme:
    return Theme(
        name="material", accent=a, accent2=a2,
        light=Tokens(bg="", card="", text="", muted="", line="", field="", nav=""),
        dark=Tokens(bg="", card="", text="", muted="", line="", field="", nav=""),
        font=None, display_font=None, radius=20, button_radius=20, field_radius=16,
        nav_style="material", transition="material", icon_style="outlined", card_shadow=False,
        material3_seed=True,
    )


def _soft(a: str, a2: str) -> Theme:
    return Theme(
        name="soft", accent=a, accent2=a2,
        light=Tokens(bg="#F7F5FF", gradient=("#F5F3FF", "#FDF2F8", "#EFF6FF"), card="#FFFFFF",
                     text="#1E1B2E", muted="#6B6880", line="#ECE9F5", field="#F2EFFA",
                     shadow=_alpha(a, 0x22), nav="#FFFFFF"),
        dark=Tokens(bg="#141220", gradient=("#15121F", "#1B1426", "#101521"), card="#1F1B2C",
                    text="#F4F2FA", muted="#A6A1BA", line="#2B2639", field="#262136",
                    shadow="#59000000", nav="#1A1726"),
        font="Inter", display_font="Manrope", radius=26, button_radius=18, field_radius=18,
        nav_style="pill", transition="zoom", icon_style="rounded",
    )


def _glass(a: str, a2: str) -> Theme:
    return Theme(
        name="glass", accent=a, accent2=a2,
        light=Tokens(bg="#EEF1FA", gradient=("#E9EEFF", "#F6EEFF", "#E8F7FB"), card="#B3FFFFFF",
                     card_border="#CCFFFFFF", text="#111528", muted="#5E6582", line="#33111528",
                     field="#80FFFFFF", shadow=_alpha(a, 0x1F), nav="#CCFFFFFF", glow=0.25, blur=18),
        dark=Tokens(bg="#080B16", gradient=("#070A15", "#120C2A", "#05141C"), card="#12FFFFFF",
                    card_border="#1FFFFFFF", text="#F3F5FF", muted="#9AA3C2", line="#1FFFFFFF",
                    field="#14FFFFFF", shadow=_alpha(a, 0x33), nav="#B30B0E1C", glow=0.45, blur=20),
        font="Inter", display_font="Manrope", radius=22, button_radius=16, field_radius=16,
        nav_style="pill", transition="fade", icon_style="rounded",
    )


_FACTORIES = {"clean": _clean, "material": _material, "soft": _soft, "glass": _glass}


def _alpha(hex_color: str, alpha: int) -> str:
    """'#RRGGBB' + alpha 0..255 -> '#AARRGGBB' (Flutter's order)."""
    h = hex_color.lstrip("#")[-6:]
    return f"#{alpha:02X}{h.upper()}"


def alpha(color: str, opacity: float) -> str:
    """A colour with ``opacity`` (0..1): ``alpha(theme.accent, 0.15)``."""
    return _alpha(color, max(0, min(255, round(opacity * 255))))


def _accent(value: Any) -> tuple[str, str]:
    text = str(value or "indigo").strip()
    if text.lower() in ACCENTS:
        return ACCENTS[text.lower()]
    if text.startswith("#") and len(text) in (4, 7, 9):
        if len(text) == 4:
            text = "#" + "".join(ch * 2 for ch in text[1:])
        return text[:7] if len(text) == 7 else "#" + text[3:], _shift(text[-6:])
    # Material colour names from older Mobix projects ("deeppurple", "bluegrey"...).
    return ACCENTS[MATERIAL_NAMES.get(text.lower().replace("_", ""), "indigo")]


MATERIAL_NAMES = {"deeppurple": "violet", "lightblue": "sky", "lightgreen": "green", "deeporange": "orange",
                  "bluegrey": "slate", "grey": "slate", "gray": "slate", "brown": "amber", "yellow": "amber"}


def _shift(hex6: str) -> str:
    """A second colour for gradients: the accent turned a little around the colour wheel."""
    import colorsys

    r, g, b = (int(hex6[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + 0.08) % 1, l, s)
    return "#" + "".join(f"{round(c * 255):02X}" for c in (r, g, b))


# ---------------------------------------------------------------- current theme
_override: dict[str, Any] = {}
_cache: tuple[tuple, Theme] | None = None


def current() -> Theme:
    """The app's theme, from settings (THEME, THEME_COLOR, FONT, TRANSITION, NAV_STYLE)."""
    global _cache
    from .conf import settings

    name = str(_override.get("theme") or settings.THEME or "clean").lower()
    color = _override.get("color") or settings.THEME_COLOR
    key = (name, str(color), settings.FONT, settings.TRANSITION, settings.NAV_STYLE)
    if _cache and _cache[0] == key:
        return _cache[1]
    if name not in _FACTORIES:
        raise ValueError(f"Unknown THEME '{name}'. Choose one of: {', '.join(THEMES)}")
    a, a2 = _accent(color)
    th = _FACTORIES[name](a, a2)
    changes: dict[str, Any] = {}
    if settings.FONT:
        font = None if str(settings.FONT).lower() in ("system", "roboto", "none") else settings.FONT
        changes.update(font=font, display_font=font if th.display_font == th.font else th.display_font)
    if settings.TRANSITION:
        if settings.TRANSITION not in TRANSITIONS:
            raise ValueError(f"Unknown TRANSITION '{settings.TRANSITION}'. Choose: {', '.join(TRANSITIONS)}")
        changes["transition"] = settings.TRANSITION
    if settings.NAV_STYLE:
        changes["nav_style"] = settings.NAV_STYLE
    th = replace(th, **changes) if changes else th
    _cache = (key, th)
    return th


def use(theme: str | None = None, color: str | None = None) -> None:
    """Switch the theme at run time (a theme picker). Call ``request.app.apply_theme()`` after."""
    global _cache
    if theme is not None:
        if theme not in THEMES:
            raise ValueError(f"Unknown theme '{theme}'")
        _override["theme"] = theme
    if color is not None:
        _override["color"] = color
    _cache = None


def reset() -> None:
    global _cache
    _override.clear()
    _cache = None


# ------------------------------------------------------------------ light / dark
_page: ft.Page | None = None


def bind(page: ft.Page) -> None:
    global _page
    _page = page


def mode() -> str:
    """'light', 'dark' or 'system': the user's choice on this phone, else THEME_MODE."""
    from .conf import settings

    try:
        from . import storage
        saved = storage.get("mobix.theme_mode")
    except Exception:
        saved = None
    value = str(os.environ.get("MOBIX_THEME_MODE") or saved or settings.THEME_MODE or "system").lower()
    return value if value in ("light", "dark", "system") else "system"


def set_mode(value: str) -> None:
    """Remember 'light', 'dark' or 'system' on this phone (``ui.ThemeModeSwitch`` calls it)."""
    if value not in ("light", "dark", "system"):
        raise ValueError("mode must be 'light', 'dark' or 'system'")
    from . import storage
    storage.set("mobix.theme_mode", value)


def is_dark() -> bool:
    """True when the app is drawn dark right now (follows the phone when the mode is 'system')."""
    m = mode()
    if m != "system":
        return m == "dark"
    brightness = getattr(_page, "platform_brightness", None)
    return str(getattr(brightness, "value", brightness) or "").lower() == "dark"


def tokens() -> Tokens:
    """The colours of the current theme in the current mode."""
    th = current()
    t = th.tokens(is_dark())
    if th.material3_seed:   # Material: everything comes from the colour scheme
        return Tokens(bg=ft.Colors.SURFACE, card=ft.Colors.SURFACE_CONTAINER_LOW, text=ft.Colors.ON_SURFACE,
                      muted=ft.Colors.ON_SURFACE_VARIANT, line=ft.Colors.OUTLINE_VARIANT,
                      field=ft.Colors.SURFACE_CONTAINER_HIGHEST, shadow="#1A000000",
                      nav=ft.Colors.SURFACE_CONTAINER, glow=t.glow, blur=t.blur)
    return t


def flet_mode() -> ft.ThemeMode:
    return {"light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}.get(mode(), ft.ThemeMode.SYSTEM)


# ------------------------------------------------------------------ icons
def icon(name: str, selected: bool = False) -> Any:
    """A Material icon in the theme's style: ``ui.icon("home")`` -> Icons.HOME_ROUNDED.

    ``selected=True`` gives the filled form (for the active tab).
    """
    base = name.upper().replace("-", "_").replace(" ", "_")
    style = "" if selected else current().icon_style
    for candidate in ([f"{base}_{style.upper()}"] if style else []) + ([f"{base}_ROUNDED"] if selected else []) + [base]:
        found = getattr(ft.Icons, candidate, None)
        if found is not None:
            return found
    raise AttributeError(f"No icon named {name!r} (see https://fonts.google.com/icons)")


# ------------------------------------------------------------------ fonts
FONT_FILES = {"Inter": "Inter.ttf", "Manrope": "Manrope-ExtraBold.ttf"}


def font_map(assets_dir: str | None) -> dict[str, str]:
    """Fonts to register on the page, copying Mobix's bundled ones into the project's assets.

    A font that isn't bundled is looked up as ``assets/fonts/<Name>.ttf`` (or .otf),
    so ``FONT = "Poppins"`` works after you drop Poppins.ttf there.
    """
    th = current()
    wanted = {f for f in (th.font, th.display_font) if f}
    out: dict[str, str] = {}
    for family in wanted:
        fname = FONT_FILES.get(family)
        if fname:
            if assets_dir:
                ensure_font(assets_dir, fname)
            out[family] = f"fonts/{fname}"
            continue
        if assets_dir:
            for ext in (".ttf", ".otf"):
                if os.path.exists(os.path.join(assets_dir, "fonts", family + ext)):
                    out[family] = f"fonts/{family}{ext}"
                    break
    return out


def ensure_font(assets_dir: str, fname: str) -> None:
    dest = Path(assets_dir) / "fonts" / fname
    src = FONTS_DIR / fname
    try:
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            lic = dest.parent / "OFL.txt"
            if not lic.exists():
                shutil.copyfile(FONTS_DIR / "OFL.txt", lic)
    except OSError:  # read-only assets on a phone: the fonts were bundled at build time
        pass


# ------------------------------------------------------------------ Flutter theme
def flet_theme(dark: bool) -> ft.Theme:
    """The theme for Flutter's own widgets (buttons, inputs, switches, dialogs...)."""
    th = current()
    t = th.tokens(dark)
    r = lambda n: ft.RoundedRectangleBorder(radius=n)  # noqa: E731
    display = th.display_font or th.font

    def ts(size: float, weight: ft.FontWeight, family: str | None = None, spacing: float | None = None,
           color: str | None = None) -> ft.TextStyle:
        return ft.TextStyle(size=size, weight=weight, font_family=family, letter_spacing=spacing, color=color)

    # Flutter leaves a text style without a colour transparent once the text theme is replaced
    text_color = ft.Colors.ON_SURFACE if th.material3_seed else t.text
    muted = ft.Colors.ON_SURFACE_VARIANT if th.material3_seed else t.muted
    text_theme = ft.TextTheme(
        display_small=ts(34, ft.FontWeight.W_800, display, -0.8, text_color),
        headline_large=ts(30, ft.FontWeight.W_800, display, -0.6, text_color),
        headline_medium=ts(26, ft.FontWeight.W_800, display, -0.5, text_color),
        headline_small=ts(22, ft.FontWeight.W_700, display, -0.3, text_color),
        title_large=ts(20, ft.FontWeight.W_700, display, -0.2, text_color),
        title_medium=ts(16, ft.FontWeight.W_600, th.font, -0.1, text_color),
        title_small=ts(14, ft.FontWeight.W_600, th.font, None, text_color),
        body_large=ts(16, ft.FontWeight.W_400, th.font, None, text_color),
        body_medium=ts(14, ft.FontWeight.W_400, th.font, None, text_color),
        body_small=ts(12.5, ft.FontWeight.W_400, th.font, None, muted),
        label_large=ts(14, ft.FontWeight.W_600, th.font, 0.1),
        label_medium=ts(12.5, ft.FontWeight.W_600, th.font),
        label_small=ts(11, ft.FontWeight.W_600, th.font, 0.3),
    )
    scheme = None
    if not th.material3_seed:
        on_accent = "#FFFFFF"
        scheme = ft.ColorScheme(
            primary=th.accent, on_primary=on_accent, secondary=th.accent2, tertiary=th.accent2,
            primary_container=_alpha(th.accent, 0x33 if dark else 0x1F),
            on_primary_container=t.text,
            secondary_container=_alpha(th.accent, 0x2E if dark else 0x1A),
            on_secondary_container=t.text,
            surface=_solid(t.card, t.bg), on_surface=t.text, on_surface_variant=t.muted,
            surface_container_lowest=_solid(t.card, t.bg), surface_container_low=_solid(t.card, t.bg),
            surface_container=_solid(t.field, t.bg), surface_container_high=_solid(t.field, t.bg),
            surface_container_highest=_solid(t.field, t.bg),
            outline=t.muted, outline_variant=t.line, surface_tint=ft.Colors.TRANSPARENT,
            shadow="#000000",
        )
    nav_bg = None if th.material3_seed else t.nav
    return ft.Theme(
        color_scheme_seed=th.accent,
        color_scheme=scheme,
        use_material3=True,
        font_family=th.font,
        text_theme=text_theme,
        scaffold_bgcolor=None if th.material3_seed else ft.Colors.TRANSPARENT if t.gradient else t.bg,
        appbar_theme=ft.AppBarTheme(
            center_title=False, elevation=0, elevation_on_scroll=0 if not th.material3_seed else 2,
            title_spacing=20, toolbar_height=64,
            bgcolor=None if th.material3_seed else ft.Colors.TRANSPARENT,
            title_text_style=ts(24, ft.FontWeight.W_800, display, -0.5, text_color),
        ),
        card_theme=ft.CardTheme(shape=r(th.radius), elevation=0 if th.card_shadow else 0.5,
                                margin=ft.Margin.symmetric(vertical=5),
                                color=None if th.material3_seed else _solid(t.card, t.bg)),
        list_tile_theme=ft.ListTileTheme(shape=r(th.radius - 4)),
        input_decoration_theme=ft.InputDecorationTheme(
            filled=True,
            fill_color=None if th.material3_seed else t.field,
            border=ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(th.field_radius),
                                         side=ft.BorderSide(width=0, color=ft.Colors.TRANSPARENT)),
            content_padding=ft.Padding.symmetric(horizontal=18, vertical=15),
        ),
        filled_button_theme=ft.FilledButtonTheme(style=ft.ButtonStyle(
            shape=r(th.button_radius), padding=ft.Padding.symmetric(horizontal=22, vertical=16),
            text_style=ts(15, ft.FontWeight.W_600, th.font))),
        outlined_button_theme=ft.OutlinedButtonTheme(style=ft.ButtonStyle(shape=r(th.button_radius))),
        text_button_theme=ft.TextButtonTheme(style=ft.ButtonStyle(shape=r(th.button_radius))),
        floating_action_button_theme=ft.FloatingActionButtonTheme(shape=r(th.button_radius + 4),
                                                                  bgcolor=None if th.material3_seed else th.accent,
                                                                  foreground_color=None if th.material3_seed else "#FFFFFF"),
        chip_theme=ft.ChipTheme(shape=r(999)),
        navigation_bar_theme=ft.NavigationBarTheme(height=72, bgcolor=nav_bg,
                                                   indicator_color=None if th.material3_seed else _alpha(th.accent, 0x26)),
        snackbar_theme=ft.SnackBarTheme(behavior=ft.SnackBarBehavior.FLOATING, shape=r(14)),
        dialog_theme=ft.DialogTheme(shape=r(28)),
        divider_theme=ft.DividerTheme(color=None if th.material3_seed else t.line, thickness=1, space=24),
        page_transitions=page_transitions(th.transition),
    )


def _solid(color: str, under: str) -> str:
    """Flutter's surfaces need a solid colour: drop the alpha of a see-through card colour."""
    if color.startswith("#") and len(color) == 9:
        return under or "#" + color[3:]
    return color


def page_transitions(kind: str) -> ft.PageTransitionsTheme:
    """How a whole screen comes in on the phone (the preview window imitates it)."""
    T = ft.PageTransitionTheme
    pick = {"slide": T.CUPERTINO, "fade": T.FADE_FORWARDS, "zoom": T.ZOOM, "material": T.PREDICTIVE,
            "none": T.NONE}.get(kind, T.CUPERTINO)
    return ft.PageTransitionsTheme(android=pick, ios=T.CUPERTINO if kind != "none" else T.NONE,
                                   linux=pick, macos=pick, windows=pick)


def background(dark: bool | None = None) -> tuple[str | None, ft.BoxDecoration | None]:
    """The screen background: (bgcolor, decoration with a gradient or None)."""
    th = current()
    t = th.tokens(is_dark() if dark is None else dark)
    if th.material3_seed:
        return None, None
    if t.gradient:
        return t.bg, ft.BoxDecoration(gradient=ft.LinearGradient(
            colors=list(t.gradient), begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT))
    return t.bg, None
