"""The phone in `mobix runserver`: a device-shaped preview window.

The window has no title bar and a transparent background; inside it Mobix
draws a phone body with rounded corners, a status bar (clock, signal, Wi-Fi,
battery), a camera cut-out and the gesture bar. Your screen runs inside it at
the device's real size in logical pixels, so what you see is what fits on the
phone.

    mobix runserver --device iphone15     # or pixel7 (default), small, fold
    mobix runserver --no-frame            # plain window, no phone body

Keys: Esc = Android back. Drag the status bar to move the window; the small
x on the frame closes it.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from dataclasses import dataclass
from typing import Any, Callable

import flet as ft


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


class Frame:
    def __init__(self, page: ft.Page, device: Device, on_back: Callable[[], None]) -> None:
        self.page = page
        self.device = device
        self.on_back = on_back
        self.clock = ft.Text(self._now(), size=14 if device.cutout == "island" else 13,
                             weight=ft.FontWeight.W_600)
        self._ticker_started = False

    @staticmethod
    def _now() -> str:
        return _dt.datetime.now().strftime("%H:%M")

    # ------------------------------------------------------------------ window
    def setup_window(self) -> None:
        d, p = self.device, self.page
        p.window.width = d.width + 2 * d.bezel
        p.window.height = d.height + 2 * d.bezel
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
        if getattr(e, "key", "") in ("Escape", "Browser Back"):
            self.on_back()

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
            floating_action_button=view.floating_action_button,
            drawer=view.drawer,
            end_drawer=view.end_drawer,
            bgcolor=view.bgcolor,
            expand=True,
        )

    def wrap(self, view: ft.View, can_go_back: bool) -> ft.View:
        """Put the app's top screen inside the phone body."""
        d = self.device
        screen = ft.Container(
            content=ft.Column([self._status_bar(), self._as_pagelet(view, can_go_back, self.on_back),
                               self._gesture_bar()], spacing=0, expand=True),
            bgcolor=view.bgcolor or ft.Colors.SURFACE,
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
        return ft.View(route=view.route, controls=[body], padding=0, bgcolor=ft.Colors.TRANSPARENT,
                       spacing=0)
