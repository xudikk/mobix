"""The phone in `mobix runserver`: a device-shaped preview window.

The window has no title bar and a transparent background; inside it Mobix
draws a phone body with rounded corners, a status bar (clock, signal, Wi-Fi,
battery), a camera cut-out and the gesture bar. Your screen runs inside it at
the device's real size in logical pixels, so what you see is what fits on the
phone.

    mobix runserver --device iphone15     # or pixel7 (default), small, fold
    mobix runserver --no-frame            # plain window, no phone body

The phone body is drawn once. Opening a screen slides it in from the right
over the one below (which moves a little to the left, like Android); going
back slides it out again, and the screen underneath is still there exactly as
you left it. Refreshing a screen redraws it in place. Nothing closes and
reopens, so it feels like using a real phone.

It always fits on the screen: on a small laptop the whole phone is drawn
smaller (the app inside keeps the phone's real size in logical pixels, only
the picture is scaled). Ctrl and + / - zoom it, Ctrl+0 fits it to the screen
again; the zoom is remembered.

Keys: Esc = Android back, Ctrl +/-/0 = zoom. Drag the status bar to move the
window; the small x on the frame closes it.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import os
from dataclasses import dataclass
from typing import Any, Callable

from . import _ft as ft


@dataclass(frozen=True)
class Device:
    name: str
    width: int          # logical pixels of the screen
    height: int
    corner: int         # screen corner radius
    cutout: str         # "punch" (round hole) or "island" (pill)
    status_height: int = 32
    bezel: int = 10


DEVICES = {
    "pixel7": Device("Pixel 7", 412, 915, 34, "punch"),
    "iphone15": Device("iPhone 15", 393, 852, 47, "island", status_height=50),
    "small": Device("Small Android", 360, 760, 26, "punch", status_height=28),
    "fold": Device("Foldable (inner)", 673, 841, 22, "punch"),
}
DEFAULT_DEVICE = "pixel7"
SLIDE_MS = 280      # how long a screen takes to slide in or out
PARALLAX = 0.25     # how far the screen underneath moves left while another opens


ZOOM_FILE = os.path.join(os.path.expanduser("~"), ".mobix", "preview.json")
MIN_ZOOM, MAX_ZOOM = 0.4, 1.5


def _load_zooms() -> dict:
    try:
        with open(ZOOM_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def fit_zoom(device: "Device", available: int | None) -> float:
    """The largest zoom (at most 1) at which the whole phone fits in ``available`` pixels."""
    if not available:
        return 1.0
    full = device.height + 2 * device.bezel
    zoom = (available - 16) / full
    if zoom >= 1:
        return 1.0
    return max(MIN_ZOOM, int(zoom * 100) / 100)


class Frame:
    TITLE_BAR = 40       # what a browser window adds above the phone

    def __init__(self, page: ft.Page, device: Device, on_back: Callable[[], None], browser: bool = False) -> None:
        self.browser = browser or getattr(page, "web", False) is True
        self.page = page
        self.device = device
        self.on_back = on_back
        self.zoom = self._initial_zoom()
        self._scaler: ft.Container | None = None
        self._holder: ft.Container | None = None
        self.clock = ft.Text(self._now(), size=14 if device.cutout == "island" else 13,
                             weight=ft.FontWeight.W_600)
        self._ticker_started = False
        self._root: ft.View | None = None
        self.screens = ft.Stack(expand=True)           # one layer per screen in the back stack
        self.layers: list[tuple[ft.View, ft.Container]] = []
        self._serial = 0

    @staticmethod
    def _now() -> str:
        return _dt.datetime.now().strftime("%H:%M")

    # ------------------------------------------------------------------ window
    def _initial_zoom(self) -> float:
        env = os.environ.get("MOBIX_PREVIEW_ZOOM")
        if env:
            try:
                return max(MIN_ZOOM, min(MAX_ZOOM, float(env)))
            except ValueError:
                pass
        saved = _load_zooms().get(self.device.name)
        if isinstance(saved, (int, float)):
            return max(MIN_ZOOM, min(MAX_ZOOM, float(saved)))
        return self._fitting()

    def _fitting(self) -> float:
        from .screen import available_height

        room = available_height()
        return fit_zoom(self.device, room - self.TITLE_BAR if room and self.browser else room)

    @property
    def size(self) -> tuple[int, int]:
        d = self.device
        return round((d.width + 2 * d.bezel) * self.zoom), round((d.height + 2 * d.bezel) * self.zoom)

    def set_zoom(self, zoom: float, remember: bool = True) -> None:
        self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, round(zoom, 2)))
        w, h = self.size
        self.page.window.width, self.page.window.height = w, h
        if self._holder is not None and self._scaler is not None:
            self._holder.width, self._holder.height = w, h
            self._scaler.scale = ft.Scale(self.zoom, alignment=ft.Alignment.TOP_LEFT)
        if remember:
            zooms = _load_zooms()
            zooms[self.device.name] = self.zoom
            try:
                os.makedirs(os.path.dirname(ZOOM_FILE), exist_ok=True)
                with open(ZOOM_FILE, "w", encoding="utf-8") as fh:
                    json.dump(zooms, fh)
            except OSError:
                pass
        try:
            self.page.update()
        except Exception:
            pass

    def setup_window(self) -> None:
        d, p = self.device, self.page
        p.window.width, p.window.height = self.size
        p.window.resizable = False
        p.window.title_bar_hidden = True
        p.window.title_bar_buttons_hidden = True
        p.window.frameless = True
        p.window.bgcolor = ft.Colors.TRANSPARENT
        p.window.shadow = False
        p.bgcolor = ft.Colors.TRANSPARENT
        p.padding = 0
        p.on_keyboard_event = self._on_key

    def _close(self, e: Any = None) -> None:
        import inspect

        result = self.page.window.close()
        if inspect.isawaitable(result):
            asyncio.ensure_future(result)

    def _on_key(self, e: Any) -> None:
        key = getattr(e, "key", "")
        if key in ("Escape", "Browser Back"):
            self.on_back()
        elif getattr(e, "ctrl", False) or getattr(e, "meta", False):
            if key in ("=", "+", "Numpad Add"):
                self.set_zoom(self.zoom + 0.1)
            elif key in ("-", "Numpad Subtract"):
                self.set_zoom(self.zoom - 0.1)
            elif key in ("0", "Numpad 0"):
                zooms = _load_zooms()
                zooms.pop(self.device.name, None)
                try:
                    with open(ZOOM_FILE, "w", encoding="utf-8") as fh:
                        json.dump(zooms, fh)
                except OSError:
                    pass
                self.set_zoom(self._fitting(), remember=False)

    def start_clock(self) -> None:
        if self._ticker_started or not hasattr(self.page, "run_task"):
            return
        self._ticker_started = True

        async def tick() -> None:
            while True:
                await asyncio.sleep(15)
                now = self._now()
                if self.clock.value != now:
                    self.clock.value = now
                    try:
                        self.clock.update()
                    except Exception:
                        pass

        try:
            self.page.run_task(tick)
        except Exception:
            pass

    # ------------------------------------------------------------------ parts
    def _status_bar(self) -> ft.Control:
        d = self.device
        icons = ft.Row([ft.Icon(ft.Icons.SIGNAL_CELLULAR_ALT, size=16),
                        ft.Icon(ft.Icons.WIFI, size=16),
                        ft.Icon(ft.Icons.BATTERY_5_BAR if d.cutout == "punch" else ft.Icons.BATTERY_FULL,
                                size=16, rotate=ft.Rotate(1.5708) if d.cutout == "island" else None)],
                       spacing=3, tight=True)
        cutout = (ft.Container(width=12, height=12, border_radius=6, bgcolor=ft.Colors.BLACK)
                  if d.cutout == "punch" else
                  ft.Container(width=122, height=34, border_radius=17, bgcolor=ft.Colors.BLACK))
        bar = ft.Container(
            height=d.status_height,
            padding=ft.Padding.only(left=26 if d.cutout == "island" else 20, right=22,
                                    top=4 if d.cutout == "punch" else 10),
            content=ft.Stack([
                ft.Row([self.clock, icons], alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
                ft.Container(cutout, alignment=ft.Alignment.CENTER, expand=True),
            ], expand=True),
        )
        return ft.WindowDragArea(bar, maximizable=False)

    def _gesture_bar(self) -> ft.Control:
        return ft.Container(
            height=22, alignment=ft.Alignment.CENTER,
            content=ft.Container(width=118 if self.device.cutout == "punch" else 134, height=5,
                                 border_radius=3, bgcolor=ft.Colors.ON_SURFACE),
        )

    @staticmethod
    def _gradient(view: ft.View) -> Any:
        deco = getattr(view, "decoration", None)
        return getattr(deco, "gradient", None)

    @staticmethod
    def _as_pagelet(view: ft.View, can_go_back: bool, back: Callable[..., Any]) -> ft.Pagelet:
        bar = view.appbar
        if isinstance(bar, ft.AppBar):
            bar.automatically_imply_leading = False
            if can_go_back and bar.leading is None:
                bar.leading = ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=lambda e: back())
        body = ft.Column(list(view.controls), scroll=view.scroll, spacing=view.spacing if view.spacing is not None else 10,
                         horizontal_alignment=view.horizontal_alignment or ft.CrossAxisAlignment.STRETCH,
                         expand=True)
        return ft.Pagelet(
            appbar=bar,
            content=ft.Container(body, padding=view.padding if view.padding is not None else 16, expand=True),
            navigation_bar=view.navigation_bar,
            bottom_appbar=view.bottom_appbar,
            floating_action_button=view.floating_action_button,
            drawer=view.drawer,
            end_drawer=view.end_drawer,
            bgcolor=ft.Colors.TRANSPARENT if Frame._gradient(view) is not None else view.bgcolor,
            expand=True,
        )

    # ------------------------------------------------------------- the body
    @property
    def root(self) -> ft.View:
        """The one View on the page: the phone body. Screens live inside it."""
        if self._root is None:
            self._root = self._body(self.screens, ft.Colors.SURFACE)
            self._scaler, self._holder = self._built
        return self._root

    def _body(self, content: ft.Control, bgcolor: Any, route: str = "/") -> ft.View:
        d = self.device
        screen = ft.Container(
            content=ft.Column([self._status_bar(), ft.Container(content, expand=True), self._gesture_bar()],
                              spacing=0, expand=True),
            bgcolor=bgcolor,
            border_radius=d.corner,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            width=d.width, height=d.height,
        )
        close = ft.Container(
            content=ft.Icon(ft.Icons.CLOSE, size=10, color="#b3ffffff"),
            width=16, height=16, border_radius=8, bgcolor="#33ffffff",
            right=max(4, d.corner // 3 - 6), top=max(4, d.corner // 3 - 6),
            on_click=self._close,
            tooltip="Close preview",
        )
        body = ft.Container(
            content=ft.Stack([ft.Container(screen, padding=d.bezel), close]),
            bgcolor="#0b0b0f",
            border_radius=d.corner + d.bezel,
            border=ft.Border.all(1.5, "#3a3a44"),
            width=d.width + 2 * d.bezel, height=d.height + 2 * d.bezel,
        )
        # The phone is laid out at its real size and drawn scaled, so it fits small screens.
        scaler = ft.Container(body, left=0, top=0, width=d.width + 2 * d.bezel, height=d.height + 2 * d.bezel,
                              scale=ft.Scale(self.zoom, alignment=ft.Alignment.TOP_LEFT))
        w, h = self.size
        holder = ft.Container(ft.Stack([scaler], clip_behavior=ft.ClipBehavior.NONE), width=w, height=h)
        self._built = (scaler, holder)
        return ft.View(route=route, controls=[holder], padding=0, bgcolor=ft.Colors.TRANSPARENT, spacing=0)

    def wrap(self, view: ft.View, can_go_back: bool) -> ft.View:
        """One screen inside its own phone body (for screenshots and tests)."""
        return self._body(self._as_pagelet(view, can_go_back, self.on_back), view.bgcolor or ft.Colors.SURFACE,
                          route=view.route or "/")

    # ---------------------------------------------------------- navigation
    def restyle(self) -> None:
        """The theme changed: the phone's own background follows it."""
        if self._root is not None:
            self._root = None
            self.layers = []
            self.screens.controls = []

    def _layer(self, view: ft.View, index: int, offset: float) -> ft.Container:
        self._serial += 1
        return ft.Container(
            key=f"screen-{self._serial}",   # lets Flutter match layers when one is added or removed
            content=self._as_pagelet(view, index > 0, self.on_back),
            bgcolor=view.bgcolor or ft.Colors.SURFACE,
            gradient=self._gradient(view),
            left=0, top=0, right=0, bottom=0,
            shadow=ft.BoxShadow(blur_radius=18, color="#40000000", offset=ft.Offset(-3, 0)) if index else None,
            offset=ft.Offset(offset, 0),
            animate_offset=ft.Animation(SLIDE_MS, ft.AnimationCurve.EASE_OUT_CUBIC),
            animate_opacity=ft.Animation(SLIDE_MS, ft.AnimationCurve.EASE_OUT),
            animate_scale=ft.Animation(SLIDE_MS + 40, ft.AnimationCurve.EASE_OUT_CUBIC),
        )

    @staticmethod
    def _hidden(layer: ft.Container, transition: str) -> None:
        """Where a screen starts before it comes in (and goes when it leaves)."""
        if transition == "fade":
            layer.offset, layer.opacity, layer.scale = ft.Offset(0, 0.03), 0, 1
        elif transition == "zoom":
            layer.offset, layer.opacity, layer.scale = ft.Offset(0, 0), 0, 0.9
        else:  # slide, material
            layer.offset, layer.opacity, layer.scale = ft.Offset(1, 0), 1, 1

    @staticmethod
    def _shown(layer: ft.Container, top: bool, transition: str) -> None:
        layer.opacity, layer.scale = 1, 1
        under = transition in ("slide", "material")
        layer.offset = ft.Offset(0 if top or not under else -PARALLAX, 0)

    def _later(self, seconds: float, fn: Callable[[], None]) -> None:
        """Run ``fn`` and redraw after ``seconds`` (at once when there is no event loop, as in tests)."""
        if not hasattr(self.page, "run_task"):
            fn()
            return

        async def go() -> None:
            await asyncio.sleep(seconds)
            fn()
            try:
                self.page.update()
            except Exception:
                pass

        try:
            self.page.run_task(go)
        except Exception:
            fn()

    def _drop(self, layer: ft.Container) -> None:
        # by identity: flet controls compare equal when their fields are equal
        self.screens.controls = [c for c in self.screens.controls if c is not layer]

    def show(self, views: list[ft.View], dirty: set[int], animate: bool = True, transition: str = "slide") -> None:
        """Make the layers match the app's back stack, animating the one screen that came or went.

        ``transition`` (from the theme): "slide" and "material" slide in from the
        right, "fade" fades and rises, "zoom" grows into place, "none" just swaps.
        """
        if transition == "none":
            animate = False
        keep = 0
        while keep < min(len(views), len(self.layers)) and self.layers[keep][0] is views[keep]:
            keep += 1
        for i in range(keep):  # screens that stay: redraw only those whose contents changed
            view, layer = self.layers[i]
            if id(view) in dirty:
                content = self._as_pagelet(view, i > 0, self.on_back)
                session = getattr(self.page, "_session", None)
                if hasattr(session, "nodes"):
                    from .render.reconcile import reconcile
                    reconcile(session, [(layer.content, content)], layer)
                layer.content = content
                layer.bgcolor = view.bgcolor or ft.Colors.SURFACE
                layer.gradient = self._gradient(view)
        gone, new = self.layers[keep:], views[keep:]
        pushing = animate and keep > 0 and not gone and len(new) == 1
        popping = animate and keep > 0 and len(gone) == 1 and not new
        del self.layers[keep:]
        if popping:
            view, layer = gone[0]
            self._hidden(layer, transition)
            self._shown(self.layers[-1][1], True, transition)
            self._later(SLIDE_MS / 1000 + 0.05, lambda leaving=layer: self._drop(leaving))
        else:
            for _, layer in gone:
                self._drop(layer)
        for view in new:
            index = len(self.layers)
            layer = self._layer(view, index, 0)
            if pushing:
                self._hidden(layer, transition)
            self.layers.append((view, layer))
            self.screens.controls = [*self.screens.controls, layer]
        if pushing:
            under, top = self.layers[-2][1], self.layers[-1][1]

            def come_in() -> None:
                self._shown(top, True, transition)
                self._shown(under, False, transition)

            self._later(0.02, come_in)  # let Flutter draw it in its start place first, then animate
        else:
            for i, (_, shown) in enumerate(self.layers):
                self._shown(shown, i == len(self.layers) - 1, transition)
