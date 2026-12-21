"""Ready components that follow the theme: cards, carousels, profile and settings rows...

They are all reachable as ``mobix.ui.<Name>``. Each one is a plain Flet control
underneath, so you can pass the usual keyword arguments (``expand``, ``width``,
``on_click``...) and put them anywhere.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any, Callable, Iterable

from . import _ft as ft

from . import theme
from .motion import Pressable

Handler = Callable[[Any], Any]


def _t() -> theme.Tokens:
    return theme.tokens()


def _th() -> theme.Theme:
    return theme.current()


def _icon(value: Any, selected: bool = False) -> Any:
    """Accept an icon name ("home") or a ui.Icons member."""
    if isinstance(value, str) and not value.startswith("ic_") and value.lower() == value:
        try:
            return theme.icon(value, selected)
        except AttributeError:
            pass
    return value


def gradient(colors: list[str] | None = None, angle: str = "diagonal") -> ft.LinearGradient:
    """The theme's accent gradient (or your colours) for backgrounds and buttons."""
    begin, end = {"diagonal": (ft.Alignment.TOP_LEFT, ft.Alignment.BOTTOM_RIGHT),
                  "horizontal": (ft.Alignment.CENTER_LEFT, ft.Alignment.CENTER_RIGHT),
                  "vertical": (ft.Alignment.TOP_CENTER, ft.Alignment.BOTTOM_CENTER)}[angle]
    return ft.LinearGradient(colors=colors or _th().gradient, begin=begin, end=end)


def _shadow(strength: float = 1.0, color: str | None = None) -> list[ft.BoxShadow] | None:
    th, t = _th(), _t()
    if not th.card_shadow or strength <= 0:
        return None
    return [ft.BoxShadow(blur_radius=24 * strength, spread_radius=-6, offset=ft.Offset(0, 8 * strength),
                         color=color or t.shadow)]


def _glow() -> list[ft.BoxShadow] | None:
    th, t = _th(), _t()
    if t.glow <= 0:
        return _shadow(0.8, theme.alpha(th.accent, 0.35))
    return [ft.BoxShadow(blur_radius=28, spread_radius=-4, offset=ft.Offset(0, 8),
                         color=theme.alpha(th.accent, 0.25 + 0.4 * t.glow))]


# ------------------------------------------------------------------ surfaces
def Surface(content: ft.Control | None = None, padding: Any = 16, on_click: Handler | None = None,
            radius: float | None = None, elevated: bool = True, glow: bool = False,
            tint: str | None = None, frosted: bool = False, **kw: Any) -> ft.Control:
    """The theme's card: rounded, with its border, shadow or frosted glass.

    ``on_click`` makes it pressable (it shrinks a little under the finger);
    ``glow=True`` gives it the accent's soft glow; ``tint="#hex"`` colours it lightly.
    ``frosted=True`` blurs what is behind it (glass theme; use it on a few cards over
    pictures, since every blur costs the phone's GPU some work).
    """
    th, t = _th(), _t()
    bg = theme.alpha(tint, 0.12) if tint else t.card
    box = ft.Container(
        content=content,
        padding=padding,
        bgcolor=bg,
        border_radius=th.radius if radius is None else radius,
        border=ft.Border.all(1, t.card_border) if t.card_border else None,
        shadow=_glow() if glow else (_shadow() if elevated else None),
        blur=ft.Blur(t.blur or 18, t.blur or 18) if frosted else None,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS if frosted else None,
        **kw,
    )
    return Pressable(box, on_click) if on_click else box


def Section(title: str, action: str | None = None, on_action: Handler | None = None,
            subtitle: str | None = None) -> ft.Control:
    """A heading above a group of things, with an optional "See all" link on the right."""
    t = _t()
    left: list[ft.Control] = [ft.Text(title, size=18, weight=ft.FontWeight.W_700,
                                      font_family=_th().display_font or _th().font, color=t.text or None)]
    if subtitle:
        left.append(ft.Text(subtitle, size=13, color=t.muted or None))
    row: list[ft.Control] = [ft.Column(left, spacing=2, expand=True)]
    if action:
        row.append(ft.TextButton(action, on_click=on_action,
                                 style=ft.ButtonStyle(color=_th().accent, padding=ft.Padding.symmetric(horizontal=8))))
    return ft.Container(ft.Row(row, vertical_alignment=ft.CrossAxisAlignment.END),
                        padding=ft.Padding.only(top=10, bottom=2))


def Tag(text: str, color: str | None = None, icon: Any = None, solid: bool = False) -> ft.Container:
    """A small rounded label: "New", "-20%", "Sport"."""
    c = color or _th().accent
    fg = "#FFFFFF" if solid else c
    items: list[ft.Control] = []
    if icon:
        items.append(ft.Icon(_icon(icon), size=13, color=fg))
    items.append(ft.Text(text, size=11.5, weight=ft.FontWeight.W_700, color=fg))
    return ft.Container(ft.Row(items, spacing=4, tight=True), bgcolor=c if solid else theme.alpha(c, 0.14),
                        padding=ft.Padding.symmetric(horizontal=9, vertical=4), border_radius=999)


def IconBadge(icon: Any, color: str | None = None, size: float = 44, filled: bool = False) -> ft.Container:
    """An icon in a soft rounded square, as list items and stat cards use."""
    c = color or _th().accent
    return ft.Container(
        ft.Icon(_icon(icon), size=size * 0.5, color="#FFFFFF" if filled else c),
        width=size, height=size, alignment=ft.Alignment.CENTER, border_radius=size * 0.32,
        bgcolor=None if filled else theme.alpha(c, 0.13),
        gradient=gradient([c, theme._shift(c.lstrip("#")[-6:])]) if filled and c.startswith("#") else None,
    )


def _palette_for(text: str) -> list[str]:
    names = list(theme.ACCENTS)
    a, b = theme.ACCENTS[names[int(hashlib.md5(text.encode()).hexdigest(), 16) % len(names)]]
    return [a, b]


def Avatar(name: str = "", image: str | None = None, size: float = 44, ring: bool = False,
           colors: list[str] | None = None) -> ft.Container:
    """A round picture, or the person's initials on a gradient made from their name (or ``colors``)."""
    initials = "".join(p[0] for p in name.split()[:2]).upper() or "?"
    inner: ft.Control
    if image:
        inner = ft.Container(width=size, height=size, border_radius=size / 2,
                             image=ft.DecorationImage(src=image, fit=ft.BoxFit.COVER))
    else:
        inner = ft.Container(ft.Text(initials, size=size * 0.38, weight=ft.FontWeight.W_700, color="#FFFFFF"),
                             width=size, height=size, border_radius=size / 2, alignment=ft.Alignment.CENTER,
                             gradient=gradient(colors or _palette_for(name)))
    if not ring:
        return inner
    gap = ft.Container(inner, padding=max(2, size * 0.035), border_radius=size, bgcolor=_solid_bg())
    return ft.Container(gap, padding=max(2, size * 0.035), border_radius=size, gradient=gradient())


def Cover(icon: Any = "image", colors: list[str] | None = None, height: float = 160, radius: float | None = None,
          seed: str = "", image: str | None = None, label: str | None = None, icon_corner: bool = False,
          **kw: Any) -> ft.Container:
    """A picture for a card: an image when you have one, else a gradient with a big soft icon.

    ``seed`` picks the gradient (the same seed always gets the same colours),
    so a product without a photo still looks designed.
    """
    r = _th().radius if radius is None else radius
    if image:
        return ft.Container(height=height, border_radius=r, image=ft.DecorationImage(src=image, fit=ft.BoxFit.COVER),
                            **kw)
    cols = colors or (_palette_for(seed) if seed else _th().gradient)
    deco = [
        ft.Container(width=height * 1.1, height=height * 1.1, border_radius=height, bgcolor="#1FFFFFFF",
                     right=-height * 0.35, top=-height * 0.45),
        ft.Container(width=height * 0.7, height=height * 0.7, border_radius=height, bgcolor="#14FFFFFF",
                     left=-height * 0.2, bottom=-height * 0.35),
        ft.Container(ft.Icon(_icon(icon), size=height * 0.42, color="#F2FFFFFF"),
                     alignment=ft.Alignment.CENTER, left=0, right=0, top=0, bottom=0) if not icon_corner else
        ft.Container(ft.Icon(_icon(icon), size=height * 0.3, color="#B3FFFFFF"), right=18, top=16),
    ]
    if label:
        deco.append(ft.Container(Tag(label, "#FFFFFF"), left=12, top=12))
    return ft.Container(ft.Stack(deco), height=height, border_radius=r, gradient=gradient(cols),
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS, **kw)


# ------------------------------------------------------------------ text & buttons
def Heading(text: str, size: float = 28, **kw: Any) -> ft.Text:
    """A big title in the theme's display font."""
    kw.setdefault("weight", ft.FontWeight.W_800)
    return ft.Text(text, size=size, font_family=_th().display_font or _th().font, **kw)


def Button(text: str, on_click: Handler | None = None, icon: Any = None, variant: str = "primary",
           expand: bool | int | None = None, disabled: bool = False, **kw: Any) -> ft.Control:
    """A themed button. ``variant``: "primary" (accent gradient), "tonal", "outline" or "ghost"."""
    th, t = _th(), _t()
    fg = {"primary": "#FFFFFF", "tonal": th.accent, "outline": t.text or None, "ghost": th.accent}[variant]
    items: list[ft.Control] = []
    if icon:
        items.append(ft.Icon(_icon(icon), size=19, color=fg))
    items.append(ft.Text(text, size=15, weight=ft.FontWeight.W_600, color=fg))
    box = ft.Container(
        ft.Row(items, spacing=8, alignment=ft.MainAxisAlignment.CENTER, tight=not expand),
        padding=ft.Padding.symmetric(horizontal=22, vertical=15),
        border_radius=th.button_radius,
        gradient=gradient(angle="horizontal") if variant == "primary" and not disabled else None,
        bgcolor=(t.line if disabled else theme.alpha(th.accent, 0.12) if variant == "tonal" else None),
        border=ft.Border.all(1.2, t.line or ft.Colors.OUTLINE_VARIANT) if variant == "outline" else None,
        shadow=_glow() if variant == "primary" and not disabled else None,
        opacity=0.55 if disabled else 1,
        alignment=ft.Alignment.CENTER,
        **kw,
    )
    return Pressable(box, None if disabled else on_click, expand=expand) if on_click or disabled \
        else ft.Container(box, expand=expand)


def SearchField(hint: str = "Search", on_change: Handler | None = None, on_submit: Handler | None = None,
                value: str = "", **kw: Any) -> ft.TextField:
    """A rounded search box with a magnifier."""
    from .i18n import gettext
    th, t = _th(), _t()
    return ft.TextField(
        value=value, hint_text=gettext(hint), prefix_icon=_icon("search"), on_change=on_change,
        on_submit=on_submit, border_radius=999, filled=True, fill_color=t.field or None,
        border_color=ft.Colors.TRANSPARENT, focused_border_color=theme.alpha(th.accent, 0.6),
        content_padding=ft.Padding.symmetric(horizontal=18, vertical=12), **kw)


def ChipBar(options: Iterable[Any], selected: Any = None, on_select: Callable[[Any], Any] | None = None,
            ) -> ft.Row:
    """A row of pill buttons, one selected, that scrolls sideways: categories, filters.

    ``options`` are values or (value, label) pairs; ``on_select(value)`` is called with the value.
    """
    th, t = _th(), _t()
    chips = []
    for opt in options:
        value, label = opt if isinstance(opt, tuple) else (opt, str(opt))
        on = value == selected
        chips.append(Pressable(ft.Container(
            ft.Text(label, size=13.5, weight=ft.FontWeight.W_600, color="#FFFFFF" if on else t.text or None),
            padding=ft.Padding.symmetric(horizontal=16, vertical=9), border_radius=999,
            gradient=gradient(angle="horizontal") if on else None,
            bgcolor=None if on else t.card or ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border=None if on or not t.card_border else ft.Border.all(1, t.card_border),
            animate=ft.Animation(220, ft.AnimationCurve.EASE_OUT),
        ), (lambda e, v=value: on_select(v)) if on_select else None, scale=0.94))
    return ft.Row(chips, spacing=8, scroll=ft.ScrollMode.HIDDEN)


# ------------------------------------------------------------------ lists
def ListItem(title: str, subtitle: str | None = None, icon: Any = None, color: str | None = None,
             leading: ft.Control | None = None, trailing: Any = None, on_click: Handler | None = None,
             card: bool = True) -> ft.Control:
    """A modern list row: icon in a soft square, title, subtitle and something on the right.

    ``trailing`` may be text (a price, a time) or any control; with ``on_click``
    and no trailing an arrow is shown.
    """
    t = _t()
    lead = leading or (IconBadge(icon, color) if icon else None)
    texts: list[ft.Control] = [ft.Text(title, size=15.5, weight=ft.FontWeight.W_600, color=t.text or None,
                                       max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
    if subtitle:
        texts.append(ft.Text(subtitle, size=13, color=t.muted or None, max_lines=2,
                             overflow=ft.TextOverflow.ELLIPSIS))
    row: list[ft.Control] = ([lead] if lead else []) + [ft.Column(texts, spacing=3, expand=True, tight=True)]
    if isinstance(trailing, str):
        row.append(ft.Text(trailing, size=14.5, weight=ft.FontWeight.W_700, color=t.text or None))
    elif trailing is not None:
        row.append(trailing)
    elif on_click:
        row.append(ft.Icon(_icon("chevron_right"), color=t.muted or None, size=22))
    content = ft.Row(row, spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    if card:
        return Surface(content, padding=ft.Padding.symmetric(horizontal=14, vertical=12), on_click=on_click,
                       elevated=False)
    box = ft.Container(content, padding=ft.Padding.symmetric(horizontal=4, vertical=10))
    return Pressable(box, on_click) if on_click else box


def StatCard(label: str, value: str, delta: str | None = None, icon: Any = None, color: str | None = None,
             positive: bool | None = None, expand: bool | int | None = True) -> ft.Control:
    """A number that matters, with its label and change: "Balance $4,210  +3.2%"."""
    t = _t()
    if positive is None and delta:
        positive = not delta.strip().startswith("-")
    items: list[ft.Control] = []
    head: list[ft.Control] = []
    if icon:
        head.append(IconBadge(icon, color, size=36))
    head.append(ft.Text(label, size=13, color=t.muted or None, expand=True))
    items.append(ft.Row(head, spacing=10))
    items.append(ft.Text(value, size=24, weight=ft.FontWeight.W_800, color=t.text or None,
                         font_family=_th().display_font or _th().font))
    if delta:
        c = "#16A34A" if positive else "#DC2626"
        items.append(Tag(delta, c, "trending_up" if positive else "trending_down"))
    return Surface(ft.Column(items, spacing=8, tight=True), expand=expand)


def Progress(value: float, label: str | None = None, color: str | None = None, height: float = 8,
             caption: str | None = None) -> ft.Column:
    """A rounded progress bar (0..1) with an optional label and a caption on the right."""
    t = _t()
    value = max(0.0, min(1.0, value))
    rows: list[ft.Control] = []
    if label or caption:
        rows.append(ft.Row([ft.Text(label or "", size=13.5, weight=ft.FontWeight.W_600, expand=True,
                                    color=t.text or None),
                            ft.Text(caption or f"{round(value * 100)}%", size=13, color=t.muted or None)]))
    c = color or _th().accent
    rows.append(ft.Container(
        ft.Row([ft.Container(expand=max(1, round(value * 1000)), height=height, border_radius=height,
                             gradient=gradient([c, theme._shift(c.lstrip('#')[-6:])] if c.startswith("#") else None,
                                               "horizontal")),
                ft.Container(expand=max(1, round((1 - value) * 1000)) if value < 1 else 0)], spacing=0),
        bgcolor=t.line or ft.Colors.SURFACE_CONTAINER_HIGHEST, border_radius=height, height=height,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS))
    return ft.Column(rows, spacing=8)


# ------------------------------------------------------------------ banners and carousels
def Promo(title: str, subtitle: str = "", action: str | None = None, on_action: Handler | None = None,
          icon: Any = None, colors: list[str] | None = None, height: float = 160, **kw: Any) -> ft.Control:
    """A wide gradient card for an offer or a welcome: title, text, a button and a big icon."""
    texts: list[ft.Control] = [ft.Text(title, size=22, weight=ft.FontWeight.W_800, color="#FFFFFF",
                                       font_family=_th().display_font or _th().font, max_lines=2)]
    if subtitle:
        texts.append(ft.Text(subtitle, size=13.5, color="#E6FFFFFF", max_lines=2))
    if action:
        texts.append(ft.Container(
            ft.Text(action, size=13.5, weight=ft.FontWeight.W_700, color=(colors or _th().gradient)[0]),
            bgcolor="#FFFFFF", border_radius=999, padding=ft.Padding.symmetric(horizontal=14, vertical=8),
            margin=ft.Margin.only(top=6)))
    layers: list[ft.Control] = [
        ft.Container(width=height * 1.3, height=height * 1.3, border_radius=height, bgcolor="#1AFFFFFF",
                     right=-height * 0.5, top=-height * 0.5),
        ft.Container(width=height * 0.8, height=height * 0.8, border_radius=height, bgcolor="#14FFFFFF",
                     right=height * 0.25, bottom=-height * 0.55),
    ]
    if icon:
        layers.append(ft.Container(ft.Icon(_icon(icon), size=height * 0.5, color="#40FFFFFF"),
                                   right=14, top=0, bottom=0, alignment=ft.Alignment.CENTER))
    layers.append(ft.Container(ft.Column(texts, spacing=4, alignment=ft.MainAxisAlignment.CENTER,
                                         horizontal_alignment=ft.CrossAxisAlignment.START),
                               padding=20, left=0, top=0, bottom=0, right=height * 0.45))
    c0 = (colors or _th().gradient)[0]
    box = ft.Container(ft.Stack(layers), height=height, border_radius=_th().radius + 2,
                       gradient=gradient(colors), clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                       shadow=_shadow(0.7, theme.alpha(c0, 0.18 + 0.3 * _t().glow) if c0.startswith("#") else None),
                       **kw)
    return Pressable(box, on_action) if on_action else box


class Carousel(ft.Column):
    """Cards that swipe sideways, with dots under them and optional auto-play.

        ui.Carousel([ui.Promo("Summer sale", "-30% on audio"), ui.Promo("New arrivals")], height=170)
    """

    def __init__(self, items: list[ft.Control], height: float = 170, auto_play: float | None = 5.0,
                 viewport: float = 0.9, dots: bool = True, **kw: Any) -> None:
        self._count = len(items)
        self._index = 0
        self._dots: list[ft.Container] = []
        self._pages = ft.PageView(
            controls=[ft.Container(it, padding=ft.Padding.only(left=5, right=5, bottom=14)) for it in items],
            height=height + 14, viewport_fraction=viewport, on_change=self._changed, pad_ends=True,
        )
        controls: list[ft.Control] = [self._pages]
        if dots and self._count > 1:
            self._dots = [self._dot(i == 0) for i in range(self._count)]
            controls.append(ft.Row(self._dots, alignment=ft.MainAxisAlignment.CENTER, spacing=6))
        super().__init__(controls=controls, spacing=2, **kw)
        self._auto = auto_play if self._count > 1 else None

    @staticmethod
    def _dot(on: bool) -> ft.Container:
        return ft.Container(width=22 if on else 7, height=7, border_radius=4,
                            bgcolor=_th().accent if on else theme.alpha(_th().accent, 0.25),
                            animate=ft.Animation(260, ft.AnimationCurve.EASE_OUT))

    def _changed(self, e: Any) -> None:
        self._index = int(getattr(e, "data", None) or self._pages.selected_index or 0)
        accent = _th().accent
        for i, d in enumerate(self._dots):
            d.width = 22 if i == self._index else 7
            d.bgcolor = accent if i == self._index else theme.alpha(accent, 0.25)
        try:
            self.update()
        except Exception:
            pass

    def did_mount(self) -> None:
        if self._auto and self.page is not None and hasattr(self.page, "run_task"):
            self._running = True
            self.page.run_task(self._play)

    def will_unmount(self) -> None:
        self._running = False

    async def _play(self) -> None:
        while getattr(self, "_running", False):
            await asyncio.sleep(self._auto or 5)
            if not getattr(self, "_running", False):
                break
            nxt = (self._index + 1) % self._count
            try:
                await self._pages.go_to_page(nxt, animation_duration=ft.Duration(milliseconds=450),
                                             animation_curve=ft.AnimationCurve.EASE_IN_OUT_CUBIC)
            except Exception:
                self._running = False


def HorizontalList(items: list[ft.Control], spacing: float = 12, height: float | None = None) -> ft.Row:
    """Cards in a row that scrolls sideways (no snapping): "Popular", "Recently viewed"."""
    return ft.Row(items, spacing=spacing, scroll=ft.ScrollMode.HIDDEN, height=height)


def Grid(items: list[ft.Control], columns: int = 2, spacing: float = 12) -> ft.Column:
    """Items in equal columns (product grids, tiles)."""
    rows = []
    for i in range(0, len(items), columns):
        chunk = items[i:i + columns]
        cells: list[ft.Control] = [ft.Container(c, expand=1) for c in chunk]
        cells += [ft.Container(expand=1) for _ in range(columns - len(chunk))]
        rows.append(ft.Row(cells, spacing=spacing, vertical_alignment=ft.CrossAxisAlignment.START))
    return ft.Column(rows, spacing=spacing)


# ------------------------------------------------------------------ empty state
def Empty(text: str, icon: Any = None, title: str | None = None, action: str | None = None,
          on_action: Handler | None = None) -> ft.Container:
    """A friendly empty state: an illustration, a title, a line of text and an optional button."""
    th, t = _th(), _t()
    ic = _icon(icon or "inbox")
    art = ft.Stack([
        ft.Container(width=148, height=148, border_radius=74, bgcolor=theme.alpha(th.accent, 0.07)),
        ft.Container(width=108, height=108, border_radius=54, bgcolor=theme.alpha(th.accent, 0.12),
                     left=20, top=20),
        ft.Container(ft.Icon(ic, size=40, color="#FFFFFF"), width=72, height=72, border_radius=24,
                     gradient=gradient(), left=38, top=38, alignment=ft.Alignment.CENTER, shadow=_glow(),
                     rotate=ft.Rotate(-0.12)),
        ft.Container(width=14, height=14, border_radius=7, bgcolor=th.accent2, right=10, top=22),
        ft.Container(width=9, height=9, border_radius=5, bgcolor=theme.alpha(th.accent, 0.5), left=14, bottom=26),
    ], width=148, height=148)
    items: list[ft.Control] = [art]
    if title:
        items.append(ft.Text(title, size=19, weight=ft.FontWeight.W_700, color=t.text or None,
                             text_align=ft.TextAlign.CENTER, font_family=th.display_font or th.font))
    items.append(ft.Text(text, size=14, color=t.muted or ft.Colors.ON_SURFACE_VARIANT,
                         text_align=ft.TextAlign.CENTER))
    if action:
        items.append(ft.Container(Button(action, on_action), margin=ft.Margin.only(top=8)))
    return ft.Container(ft.Column(items, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                        padding=ft.Padding.symmetric(horizontal=24, vertical=36), alignment=ft.Alignment.CENTER)


# ------------------------------------------------------------------ profile & settings
def ProfileHeader(name: str, subtitle: str = "", image: str | None = None,
                  stats: list[tuple[str, Any]] | None = None, action: str | None = None,
                  on_action: Handler | None = None) -> ft.Control:
    """The top of a profile page: avatar with a ring, name, a line under it and a row of numbers."""
    th, t = _th(), _t()
    items: list[ft.Control] = [
        Avatar(name, image, size=88, ring=True, colors=th.gradient),
        ft.Text(name, size=22, weight=ft.FontWeight.W_800, color=t.text or None,
                font_family=th.display_font or th.font),
    ]
    if subtitle:
        items.append(ft.Text(subtitle, size=13.5, color=t.muted or None))
    if stats:
        cells: list[ft.Control] = []
        for i, (label, value) in enumerate(stats):
            if i:
                cells.append(ft.Container(width=1, height=32, bgcolor=t.line or ft.Colors.OUTLINE_VARIANT))
            cells.append(ft.Column([ft.Text(str(value), size=18, weight=ft.FontWeight.W_800, color=t.text or None),
                                    ft.Text(label, size=12, color=t.muted or None)],
                                   horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2, expand=True))
        items.append(Surface(ft.Row(cells, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                             padding=ft.Padding.symmetric(vertical=14, horizontal=8), margin=ft.Margin.only(top=8)))
    if action:
        items.append(Button(action, on_action, variant="tonal"))
    return ft.Column(items, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)


def SettingsItem(title: str, icon: Any = None, subtitle: str | None = None, value: str | None = None,
                 on_click: Handler | None = None, switch: bool | None = None,
                 on_switch: Callable[[bool], Any] | None = None, color: str | None = None,
                 danger: bool = False) -> ft.Control:
    """One row of a settings list: icon, title, a value or a switch on the right."""
    t = _t()
    c = "#DC2626" if danger else color
    trailing: ft.Control | None = None
    if switch is not None:
        trailing = ft.Switch(value=switch, active_color=_th().accent,
                             on_change=(lambda e: on_switch(e.control.value)) if on_switch else None)
    elif value is not None or on_click:
        parts: list[ft.Control] = []
        if value is not None:
            parts.append(ft.Text(value, size=13.5, color=t.muted or None))
        if on_click:
            parts.append(ft.Icon(_icon("chevron_right"), size=20, color=t.muted or None))
        trailing = ft.Row(parts, spacing=4, tight=True)
    row = ft.Row(
        ([IconBadge(icon, c, size=36)] if icon else []) + [
            ft.Column([ft.Text(title, size=15, weight=ft.FontWeight.W_500, color=c or t.text or None)]
                      + ([ft.Text(subtitle, size=12.5, color=t.muted or None)] if subtitle else []),
                      spacing=2, expand=True, tight=True)
        ] + ([trailing] if trailing else []),
        spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    box = ft.Container(row, padding=ft.Padding.symmetric(horizontal=14, vertical=11))
    return Pressable(box, on_click, scale=0.98) if on_click else box


def SettingsGroup(items: list[ft.Control], title: str | None = None) -> ft.Column:
    """Settings rows in one rounded card, with an optional small heading."""
    t = _t()
    rows: list[ft.Control] = []
    for i, it in enumerate(items):
        if i:
            rows.append(ft.Container(height=1, bgcolor=t.line or ft.Colors.OUTLINE_VARIANT,
                                     margin=ft.Margin.only(left=64, right=14)))
        rows.append(it)
    out: list[ft.Control] = []
    if title:
        out.append(ft.Container(ft.Text(title.upper(), size=12, weight=ft.FontWeight.W_700, color=t.muted or None),
                                padding=ft.Padding.only(left=6, top=6)))
    out.append(Surface(ft.Column(rows, spacing=0), padding=ft.Padding.symmetric(vertical=4), elevated=False))
    return ft.Column(out, spacing=8)


def Segmented(options: Iterable[Any], value: Any, on_change: Callable[[Any], Any] | None = None) -> ft.Container:
    """A segmented switch: options side by side, the chosen one filled with the accent.

    ``options`` are values, (value, label) or (value, label, icon) tuples.
    """
    t = _t()
    cells = []
    for opt in options:
        opt = opt if isinstance(opt, tuple) else (opt, str(opt))
        val, label, ic = (opt + (None,))[:3]
        on = val == value
        row: list[ft.Control] = []
        if ic:
            row.append(ft.Icon(_icon(ic), size=17, color="#FFFFFF" if on else t.muted or None))
        row.append(ft.Text(label, size=13, weight=ft.FontWeight.W_600, color="#FFFFFF" if on else t.text or None))
        cells.append(Pressable(ft.Container(
            ft.Row(row, spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            padding=ft.Padding.symmetric(vertical=10), border_radius=12,
            gradient=gradient(angle="horizontal") if on else None,
            shadow=_glow() if on and _t().glow else None,
            animate=ft.Animation(220, ft.AnimationCurve.EASE_OUT)),
            (lambda e, v=val: on_change(v)) if on_change and not on else None, expand=1))
    return ft.Container(ft.Row(cells, spacing=4), padding=4, border_radius=16,
                        bgcolor=t.field or ft.Colors.SURFACE_CONTAINER_HIGHEST)


def ThemeModeSwitch(request: Any) -> ft.Control:
    """Light / dark / auto, remembered on the phone. The whole app redraws at once."""
    from .i18n import gettext

    def pick(value: str) -> None:
        theme.set_mode(value)
        request.app.apply_theme()

    return Segmented([("light", gettext("Light"), "light_mode"), ("dark", gettext("Dark"), "dark_mode"),
                      ("system", gettext("Auto"), "brightness_auto")], theme.mode(), pick)


def LanguageSwitch(request: Any) -> ft.Control:
    """The app's languages (settings.LANGUAGES) side by side; a tap switches at once."""
    from . import i18n
    from .conf import settings
    from .ui import LANGUAGE_NAMES

    def pick(code: str) -> None:
        i18n.activate(code)
        request.app.rerender_all()

    langs = list(settings.LANGUAGES)
    short = len(langs) > 3
    return Segmented([(c, c.upper() if short else LANGUAGE_NAMES.get(c, c)) for c in langs],
                     i18n.get_language(), pick)


def ThemePicker(request: Any) -> ft.Control:
    """Let the user try every theme (clean, material, soft, glass) live. Handy while you design."""
    th = _th()

    def pick(name: str) -> Callable[[Any], None]:
        def handler(e: Any) -> None:
            theme.use(name)
            request.app.apply_theme()
        return handler

    swatches = []
    for name in theme.THEMES:
        sample = theme._FACTORIES[name](th.accent, th.accent2)
        tk = sample.tokens(theme.is_dark())
        bg = tk.gradient[0] if tk.gradient else (tk.bg or ("#1C1B1F" if theme.is_dark() else "#FEF7FF"))
        on = name == th.name
        swatches.append(Pressable(ft.Column([
            ft.Container(ft.Container(width=26, height=10, border_radius=5, gradient=gradient()),
                         height=54, border_radius=sample.radius * 0.7, bgcolor=bg, alignment=ft.Alignment.CENTER,
                         border=ft.Border.all(2.5 if on else 1, th.accent if on else (tk.card_border or "#33808080"))),
            ft.Text(name.title(), size=12, weight=ft.FontWeight.W_700 if on else ft.FontWeight.W_500,
                    text_align=ft.TextAlign.CENTER),
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER), pick(name), expand=1))
    return ft.Row(swatches, spacing=10)


# ------------------------------------------------------------------ bottom navigation
class NavBar(ft.Container):
    """Mobix's bottom navigation: the active tab grows into a pill with its label.

    Screens with ``tabs=[...]`` get it automatically (NAV_STYLE = "pill", the
    default of the clean, soft and glass themes). The same bar is kept while you
    switch tabs, so the pill slides instead of jumping.
    """

    def __init__(self, tabs: list[Any], selected: int = 0, on_select: Callable[[int], Any] | None = None) -> None:
        self._tabs = list(tabs)
        self._on_select = on_select
        th, t = _th(), _t()
        floating = th.name in ("soft", "glass")
        self._items: list[tuple[ft.Container, ft.Icon, ft.Text]] = []
        cells: list[ft.Control] = []
        for i, tab in enumerate(self._tabs):
            ic = ft.Icon(ft.Icons.CIRCLE_OUTLINED, size=23)
            label = ft.Text(size=13.5, weight=ft.FontWeight.W_700, no_wrap=True)
            pill = ft.Container(
                ft.Row([ic, label], spacing=7, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=14, vertical=10), border_radius=999,
                animate=ft.Animation(260, ft.AnimationCurve.EASE_OUT_CUBIC),
                animate_size=ft.Animation(260, ft.AnimationCurve.EASE_OUT_CUBIC),
            )
            self._items.append((pill, ic, label))
            cells.append(Pressable(ft.Container(pill, alignment=ft.Alignment.CENTER),
                                   lambda e, i=i: self._tap(i), scale=0.92, expand=1))
        row = ft.Row(cells, spacing=0, alignment=ft.MainAxisAlignment.SPACE_AROUND,
                     vertical_alignment=ft.CrossAxisAlignment.CENTER)
        super().__init__(
            content=row, height=66,
            padding=ft.Padding.symmetric(horizontal=8),
            bgcolor=t.nav or ft.Colors.SURFACE_CONTAINER,
            border_radius=26 if floating else None,
            margin=ft.Margin.only(left=14, right=14, bottom=10, top=4) if floating else None,
            border=(ft.Border.all(1, t.card_border) if floating and t.card_border else
                    None if floating else ft.Border.only(top=ft.BorderSide(1, t.line or "#1F808080"))),
            shadow=_shadow(1.1) if floating else None,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS if floating else None,
        )
        self.select(selected)

    @property
    def total_height(self) -> float:
        return 66 + (14 if self.margin else 0)

    def _tap(self, index: int) -> None:
        if index != self.selected and self._on_select:
            self._on_select(index)

    def select(self, index: int) -> None:
        """Mark a tab active (the pill animates to it on the next update)."""
        from .i18n import gettext
        th, t = _th(), _t()
        self.selected = index
        for i, (pill, ic, label) in enumerate(self._items):
            on = i == index
            tab = self._tabs[i]
            ic.icon = _icon(tab.selected_icon or tab.icon, True) if on else _icon(tab.icon)
            ic.icon = ic.icon or ft.Icons.CIRCLE_OUTLINED
            ic.color = th.accent if on else (t.muted or ft.Colors.ON_SURFACE_VARIANT)
            label.value = gettext(tab.label)
            label.color = th.accent
            label.visible = on
            pill.bgcolor = theme.alpha(th.accent, 0.14) if on else None


# ------------------------------------------------------------------ headers
def IconAction(icon: Any, on_click: Handler | None = None, badge: Any = None, size: float = 44,
               tooltip: str | None = None) -> ft.Control:
    """A round icon button on a card-coloured circle, with an optional count badge (cart, bell)."""
    t = _t()
    btn = ft.Container(ft.Icon(_icon(icon), size=size * 0.5, color=t.text or None), width=size, height=size,
                       border_radius=size / 2, alignment=ft.Alignment.CENTER,
                       bgcolor=t.card or ft.Colors.SURFACE_CONTAINER_HIGHEST,
                       border=ft.Border.all(1, t.card_border) if t.card_border else None, tooltip=tooltip)
    content: ft.Control = btn
    if badge:
        content = ft.Stack([btn, ft.Container(
            ft.Text(str(badge), size=10.5, weight=ft.FontWeight.W_800, color="#FFFFFF"),
            gradient=gradient(), border_radius=10, padding=ft.Padding.symmetric(horizontal=6, vertical=2),
            right=-2, top=-2, border=ft.Border.all(2, _solid_bg()))], width=size + 4, height=size + 2)
    return Pressable(content, on_click, scale=0.9) if on_click else content


def _solid_bg() -> str:
    t = _t()
    return (t.gradient[0] if t.gradient else t.bg) or "#FFFFFF"


def Header(title: str, subtitle: str | None = None, trailing: list[ft.Control] | None = None,
           leading: ft.Control | None = None) -> ft.Container:
    """A big title for screens without an app bar: "Good morning / Discover" with buttons on the right."""
    th, t = _th(), _t()
    texts: list[ft.Control] = []
    if subtitle:
        texts.append(ft.Text(subtitle, size=13.5, color=t.muted or None, weight=ft.FontWeight.W_500))
    texts.append(ft.Text(title, size=28, weight=ft.FontWeight.W_800, color=t.text or None,
                         font_family=th.display_font or th.font))
    row: list[ft.Control] = ([leading] if leading else []) + [ft.Column(texts, spacing=0, expand=True)]
    row += trailing or []
    return ft.Container(ft.Row(row, spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.only(top=8, bottom=4))


class Stepper(ft.Container):
    """A small − 2 + control for quantities. It updates itself; ``on_change(value)`` hears every change.

        qty = ui.Stepper(1, minimum=1)       # read qty.value later
    """

    def __init__(self, value: int = 1, on_change: Callable[[int], Any] | None = None, minimum: int = 0,
                 maximum: int = 99) -> None:
        t = _t()
        self.value = value
        self._min, self._max, self._on_change = minimum, maximum, on_change
        self._label = ft.Text(str(value), size=15, weight=ft.FontWeight.W_700, width=26,
                              text_align=ft.TextAlign.CENTER, color=t.text or None)

        def btn(ic: str, d: int) -> ft.Control:
            return Pressable(ft.Container(ft.Icon(_icon(ic), size=17, color=t.text or None), width=32, height=32,
                                          border_radius=16, alignment=ft.Alignment.CENTER,
                                          bgcolor=_solid_card()), lambda e: self._step(d), scale=0.85)

        super().__init__(ft.Row([btn("remove", -1), self._label, btn("add", 1)], spacing=2, tight=True),
                         padding=3, border_radius=20, bgcolor=t.field or ft.Colors.SURFACE_CONTAINER_HIGHEST)

    def _step(self, d: int) -> None:
        new = max(self._min, min(self._max, self.value + d))
        if new == self.value:
            return
        self.value = new
        self._label.value = str(new)
        try:
            self._label.update()
        except Exception:
            pass
        if self._on_change:
            self._on_change(new)


def _solid_card() -> str:
    t = _t()
    c = t.card or ft.Colors.SURFACE
    return "#FFFFFF" if c.startswith("#") and len(c) == 9 and not theme.is_dark() else \
        ("#2A2D36" if c.startswith("#") and len(c) == 9 else c)


def Rating(value: float, count: int | None = None, size: float = 13) -> ft.Row:
    """★ 4.8 (120)"""
    t = _t()
    items: list[ft.Control] = [ft.Icon(ft.Icons.STAR_ROUNDED, size=size + 3, color="#F59E0B"),
                               ft.Text(f"{value:.1f}", size=size, weight=ft.FontWeight.W_700, color=t.text or None)]
    if count is not None:
        items.append(ft.Text(f"({count})", size=size, color=t.muted or None))
    return ft.Row(items, spacing=3, tight=True)
