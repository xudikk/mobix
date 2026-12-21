"""Motion: things fade and slide in, cards react to a press, lists wait with skeletons.

    from mobix import ui

    ui.Appear(card)                        # fades and rises in when the screen opens
    ui.Stagger([card1, card2, card3])      # one after another
    ui.Pressable(card, on_click=open_it)   # shrinks a little under the finger
    ui.Skeleton(height=80)                 # a shimmering placeholder
    ui.Deferred(request, load, build)      # skeleton -> content once load() returns

Entrance animations run when a screen is opened, not when it is refreshed
(after adding to a cart, the list doesn't dance again). ``MOTION = False`` in
settings turns them all off.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from . import _ft as ft

EASE = ft.AnimationCurve.EASE_OUT_CUBIC
_pending: list[tuple[ft.Container, float]] = []
_enabled = True          # the app turns this off while it refreshes a screen in place


def enabled() -> bool:
    from .conf import settings
    return _enabled and bool(settings.MOTION)


def set_enabled(value: bool) -> None:
    global _enabled
    _enabled = value


_DIRECTIONS = {"up": (0, 0.08), "down": (0, -0.08), "left": (0.08, 0), "right": (-0.08, 0), "none": (0, 0)}


def Appear(content: ft.Control, delay: float = 0.0, direction: str = "up", duration: int = 480,
           scale: float | None = None, **kw: Any) -> ft.Container:
    """Show ``content`` with a fade and a short rise when its screen opens.

    ``delay`` is in seconds; ``direction`` is where it comes from ("up", "down",
    "left", "right" or "none"); ``scale=0.96`` also lets it grow into place.
    """
    box = ft.Container(content=content, **kw)
    if not enabled():
        return box
    dx, dy = _DIRECTIONS.get(direction, _DIRECTIONS["up"])
    box.opacity = 0
    box.offset = ft.Offset(dx, dy)
    box.animate_opacity = ft.Animation(duration, ft.AnimationCurve.EASE_OUT)
    box.animate_offset = ft.Animation(duration + 60, EASE)
    if scale is not None:
        box.scale = scale
        box.animate_scale = ft.Animation(duration + 60, EASE)
    _pending.append((box, delay))
    return box


def Stagger(controls: list[ft.Control], step: float = 0.06, start: float = 0.0, **kw: Any) -> list[ft.Container]:
    """Wrap each control in Appear, each a little later than the one before."""
    return [Appear(c, delay=start + i * step, **kw) for i, c in enumerate(controls)]


def _reveal(box: ft.Container) -> None:
    box.opacity = 1
    box.offset = ft.Offset(0, 0)
    if box.scale is not None:
        box.scale = 1


def flush(page: Any) -> None:
    """Play every Appear created since the last call (the app calls this after drawing)."""
    items = list(_pending)
    _pending.clear()
    if not items:
        return
    if not hasattr(page, "run_task"):     # tests, fake pages: show at once
        for box, _ in items:
            _reveal(box)
        return

    async def play() -> None:
        await asyncio.sleep(0.05)          # let Flutter lay out the hidden boxes first
        waited = 0.0
        for delay in sorted({d for _, d in items}):
            if delay > waited:
                await asyncio.sleep(delay - waited)
                waited = delay
            for box, d in items:
                if d == delay:
                    _reveal(box)
            try:
                page.update()
            except Exception:
                pass

    try:
        page.run_task(play)
    except Exception:
        for box, _ in items:
            _reveal(box)


def Pressable(content: ft.Control, on_click: Callable[[Any], Any] | None = None, scale: float = 0.97,
              on_long_press: Callable[[Any], Any] | None = None, **kw: Any) -> ft.GestureDetector:
    """Make anything tappable with a soft press: it shrinks a little while the finger is down."""
    expand = kw.pop("expand", None)
    if getattr(ft, "RENDERER", "native") == "native":
        # Mobix's own client plays the press on the phone itself: the finger gets an instant
        # answer, and Python hears only the tap (one message instead of three).
        inner = ft.Container(content=content, expand=expand, **kw)
        return ft.GestureDetector(
            content=inner, press_scale=scale,
            on_tap=on_click,
            on_long_press_start=(lambda e: on_long_press(e)) if on_long_press else None,
            mouse_cursor=ft.MouseCursor.CLICK if on_click else None,
            expand=expand,
        )
    inner = ft.Container(content=content, scale=1, animate_scale=ft.Animation(140, ft.AnimationCurve.EASE_OUT),
                         expand=expand, **kw)

    def press(down: bool) -> Callable[[Any], None]:
        def handler(e: Any) -> None:
            inner.scale = scale if down else 1
            try:
                inner.update()
            except Exception:
                pass
        return handler

    def tap(e: Any) -> None:
        press(False)(e)
        if on_click is not None:
            on_click(e)

    return ft.GestureDetector(
        content=inner,
        on_tap_down=press(True), on_tap_up=press(False), on_tap_cancel=press(False),
        on_tap=tap if on_click else None,
        on_long_press_start=(lambda e: on_long_press(e)) if on_long_press else None,
        mouse_cursor=ft.MouseCursor.CLICK if on_click else None,
        expand=expand,
    )


# ------------------------------------------------------------------ skeletons
def _skeleton_colors() -> tuple[str, str]:
    from . import theme
    return ("#1F2229", "#2D313A") if theme.is_dark() else ("#E9ECF1", "#F7F8FA")


def _bone(width: float | None, height: float, radius: float) -> ft.Container:
    base, _ = _skeleton_colors()
    return ft.Container(width=width, height=height, border_radius=radius, bgcolor=base)


def Skeleton(width: float | None = None, height: float = 16, radius: float = 10, **kw: Any) -> ft.Shimmer:
    """A grey shimmering block that stands in for content still loading."""
    base, high = _skeleton_colors()
    return ft.Shimmer(content=_bone(width, height, radius), base_color=base, highlight_color=high, **kw)


def SkeletonList(rows: int = 4, avatar: bool = True, **kw: Any) -> ft.Shimmer:
    """Placeholder for a list: rows with a circle and two lines."""
    base, high = _skeleton_colors()
    items = []
    for i in range(rows):
        lines = ft.Column([_bone(None, 14, 7), _bone(140 if i % 2 else 190, 12, 6)], spacing=8, expand=True)
        items.append(ft.Row(([_bone(44, 44, 22)] if avatar else []) + [lines], spacing=14))
    return ft.Shimmer(content=ft.Column(items, spacing=22), base_color=base, highlight_color=high, **kw)


def SkeletonCard(height: float = 180, **kw: Any) -> ft.Shimmer:
    """Placeholder for a card with a picture and two lines of text."""
    base, high = _skeleton_colors()
    return ft.Shimmer(content=ft.Column([_bone(None, height, 18), _bone(None, 14, 7), _bone(160, 12, 6)],
                                        spacing=10), base_color=base, highlight_color=high, **kw)


def Deferred(request: Any, load: Callable[[], Any], build: Callable[[Any], Any],
             placeholder: ft.Control | None = None) -> ft.AnimatedSwitcher:
    """Show a skeleton, run ``load()`` off the UI thread, then fade to ``build(result)``.

        def feed(request):
            return Screen(title="News", body=[
                ui.Deferred(request, load=api.fetch_news, build=lambda items: ui.Column([...]))])
    """
    box = ft.AnimatedSwitcher(content=placeholder or SkeletonList(3), duration=350,
                              transition=ft.AnimatedSwitcherTransition.FADE,
                              switch_in_curve=ft.AnimationCurve.EASE_OUT)

    def done(result: Any) -> None:
        built = build(result)
        box.content = built if isinstance(built, ft.Control) else ft.Column(list(built), spacing=10)
        page = getattr(getattr(request, "app", None), "page", None)
        try:
            box.update()
        except Exception:
            pass
        if page is not None:
            flush(page)   # play the entrance animations of what was just built

    request.background(load, then=done)
    return box


def Hero(tag: str, content: ft.Control) -> ft.Hero:
    """The same picture on two screens flies from one to the other when you open the second.

    Give both the same ``tag``: ``ui.Hero(f"product-{p.pk}", ui.Cover(...))``. It flies
    on the phone and in ``mobix runserver --no-frame``; the phone frame slides the screen.
    """
    return ft.Hero(tag=tag, content=content)
