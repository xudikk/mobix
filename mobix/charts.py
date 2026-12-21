"""Small, good-looking charts drawn with Flutter's canvas (no extra packages in the APK).

    ui.LineChart([12, 18, 15, 24, 30, 27, 35], labels=["M", "T", "W", "T", "F", "S", "S"])
    ui.BarChart([4, 7, 3, 9], labels=["Q1", "Q2", "Q3", "Q4"])
    ui.Donut([("Food", 420), ("Rent", 900), ("Fun", 160)], center="$1,480")
    ui.Sparkline([3, 5, 4, 8, 7, 9])

They take the theme's accent colours and fill the width they are given.
"""

from __future__ import annotations

import math
from typing import Any

from . import _ft as ft
from ._ft import canvas as cv

from . import theme


def _series_colors(n: int) -> list[str]:
    th = theme.current()
    base = [th.accent, th.accent2, "#F59E0B", "#10B981", "#EF4444", "#06B6D4", "#EC4899", "#84CC16"]
    return [base[i % len(base)] for i in range(n)]


def _label_style(size: float = 11) -> ft.TextStyle:
    return ft.TextStyle(size=size, color=theme.tokens().muted or ft.Colors.ON_SURFACE_VARIANT,
                        weight=ft.FontWeight.W_500)


class _Chart(ft.Row):
    """A canvas that takes the full width and redraws itself whenever its size changes."""

    def __init__(self, height: float, **kw: Any) -> None:
        self._canvas = cv.Canvas(shapes=[], height=height, expand=True, on_resize=self._resized, resize_interval=60)
        super().__init__(controls=[self._canvas], height=height, **kw)
        self._w = 0.0

    def _resized(self, e: cv.CanvasResizeEvent) -> None:
        if abs(e.width - self._w) < 1 and self._canvas.shapes:
            return
        self._w = e.width
        self._canvas.shapes = self.draw(e.width, e.height)
        try:
            self._canvas.update()
        except Exception:
            pass

    def draw(self, w: float, h: float) -> list[cv.Shape]:  # pragma: no cover - overridden
        return []


def _smooth(points: list[tuple[float, float]]) -> list[Any]:
    """A smooth curve through the points (Catmull-Rom turned into cubic Béziers).

    Control points stay within the points' own top and bottom, so the line
    never dips below the lowest value or above the highest.
    """
    if not points:
        return []
    lo_y, hi_y = min(p[1] for p in points), max(p[1] for p in points)
    clamp = lambda y: max(lo_y, min(hi_y, y))  # noqa: E731
    els: list[Any] = [cv.Path.MoveTo(*points[0])]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, clamp(p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, clamp(p2[1] - (p3[1] - p1[1]) / 6))
        els.append(cv.Path.CubicTo(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1]))
    return els


class LineChart(_Chart):
    """A smooth line with a soft gradient under it; ``labels`` go along the bottom."""

    def __init__(self, values: list[float], labels: list[str] | None = None, height: float = 180,
                 color: str | None = None, fill: bool = True, show_last: bool = True,
                 format: Any = None, **kw: Any) -> None:  # noqa: A002
        self._series, self._labels = list(values), list(labels or [])
        self._color, self._fill, self._show_last = color, fill, show_last
        self._format = format or (lambda v: f"{v:g}")
        super().__init__(height, **kw)

    def draw(self, w: float, h: float) -> list[cv.Shape]:
        vals = self._series
        if len(vals) < 2 or w <= 0:
            return []
        c = self._color or theme.current().accent
        bottom = h - (22 if self._labels else 6)
        top = 18
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1
        pad = 6
        step = (w - 2 * pad) / (len(vals) - 1)
        pts = [(pad + i * step, bottom - (v - lo) / span * (bottom - top)) for i, v in enumerate(vals)]
        shapes: list[cv.Shape] = []
        line = theme.tokens().line or "#22808080"
        for k in range(4):
            y = top + k * (bottom - top) / 3
            shapes.append(cv.Line(pad, y, w - pad, y, paint=ft.Paint(color=line, stroke_width=1,
                                                                    stroke_dash_pattern=[4, 5])))
        curve = _smooth(pts)
        if self._fill:
            area = curve + [cv.Path.LineTo(pts[-1][0], bottom), cv.Path.LineTo(pts[0][0], bottom), cv.Path.Close()]
            shapes.append(cv.Path(area, paint=ft.Paint(style=ft.PaintingStyle.FILL, gradient=ft.PaintLinearGradient(
                begin=ft.Offset(0, top), end=ft.Offset(0, bottom),
                colors=[theme.alpha(c, 0.32), theme.alpha(c, 0.0)]))))
        shapes.append(cv.Path(curve, paint=ft.Paint(style=ft.PaintingStyle.STROKE, stroke_width=3, color=c,
                                                    stroke_cap=ft.StrokeCap.ROUND, stroke_join=ft.StrokeJoin.ROUND)))
        if self._show_last:
            x, y = pts[-1]
            near_top = y < top + 16          # no room above the point: write the value under it
            shapes += [cv.Circle(x, y, 9, paint=ft.Paint(color=theme.alpha(c, 0.2))),
                       cv.Circle(x, y, 4.5, paint=ft.Paint(color=c)),
                       cv.Text(x - 10, y + (12 if near_top else -12), self._format(vals[-1]), style=ft.TextStyle(
                           size=12, weight=ft.FontWeight.W_700, color=c),
                           alignment=ft.Alignment.TOP_RIGHT if near_top else ft.Alignment.BOTTOM_RIGHT)]
        if self._labels:
            n = len(self._labels)
            for i, lab in enumerate(self._labels):
                x = pad + i * (w - 2 * pad) / max(1, n - 1)
                shapes.append(cv.Text(x, h - 4, lab, style=_label_style(), alignment=ft.Alignment.BOTTOM_CENTER))
        return shapes


class BarChart(_Chart):
    """Rounded bars; the highest one (or ``highlight``) gets the full accent gradient."""

    def __init__(self, values: list[float], labels: list[str] | None = None, height: float = 180,
                 color: str | None = None, highlight: int | None = None, **kw: Any) -> None:
        self._series, self._labels, self._color = list(values), list(labels or []), color
        self._highlight = highlight if highlight is not None else (self._series.index(max(self._series))
                                                                   if self._series else None)
        super().__init__(height, **kw)

    def draw(self, w: float, h: float) -> list[cv.Shape]:
        vals = self._series
        if not vals or w <= 0:
            return []
        th = theme.current()
        c = self._color or th.accent
        bottom = h - (22 if self._labels else 4)
        hi = max(vals) or 1
        n = len(vals)
        slot = w / n
        bw = min(34.0, slot * 0.56)
        shapes: list[cv.Shape] = []
        for i, v in enumerate(vals):
            x = i * slot + (slot - bw) / 2
            bh = max(6.0, v / hi * (bottom - 10))
            shapes.append(cv.Rect(x, 10, bw, bottom - 10, border_radius=bw / 2.6,
                                  paint=ft.Paint(color=theme.alpha(c, 0.08))))
            on = i == self._highlight
            paint = ft.Paint(gradient=ft.PaintLinearGradient(
                begin=ft.Offset(0, bottom - bh), end=ft.Offset(0, bottom),
                colors=[c, th.accent2 if self._color is None else c])) if on else ft.Paint(color=theme.alpha(c, 0.45))
            shapes.append(cv.Rect(x, bottom - bh, bw, bh, border_radius=bw / 2.6, paint=paint))
            if i < len(self._labels):
                shapes.append(cv.Text(x + bw / 2, h - 4, self._labels[i], style=_label_style(),
                                      alignment=ft.Alignment.BOTTOM_CENTER))
        return shapes


class Donut(ft.Row):
    """A ring split into parts, the total in the middle and a legend beside it."""

    def __init__(self, parts: list[tuple[str, float]], center: str | None = None, caption: str | None = None,
                 size: float = 150, legend: bool = True, **kw: Any) -> None:
        colors = _series_colors(len(parts))
        total = sum(v for _, v in parts) or 1
        stroke = size * 0.13
        r = (size - stroke) / 2
        shapes: list[cv.Shape] = [cv.Circle(size / 2, size / 2, r, paint=ft.Paint(
            style=ft.PaintingStyle.STROKE, stroke_width=stroke, color=theme.tokens().line or "#22808080"))]
        start = -math.pi / 2
        gap = 0.05 if len(parts) > 1 else 0
        for (_, v), c in zip(parts, colors):
            sweep = v / total * 2 * math.pi
            shapes.append(cv.Arc(stroke / 2, stroke / 2, size - stroke, size - stroke, start + gap / 2,
                                 max(0.001, sweep - gap), paint=ft.Paint(style=ft.PaintingStyle.STROKE,
                                                                         stroke_width=stroke, color=c,
                                                                         stroke_cap=ft.StrokeCap.ROUND)))
            start += sweep
        t = theme.tokens()
        middle: list[ft.Control] = []
        if center:
            middle.append(ft.Text(center, size=size * 0.14, weight=ft.FontWeight.W_800, color=t.text or None))
        if caption:
            middle.append(ft.Text(caption, size=11.5, color=t.muted or None))
        ring = ft.Stack([cv.Canvas(shapes=shapes, width=size, height=size),
                         ft.Container(ft.Column(middle, spacing=0, alignment=ft.MainAxisAlignment.CENTER,
                                                horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                      width=size, height=size, alignment=ft.Alignment.CENTER)],
                        width=size, height=size)
        rows: list[ft.Control] = []
        if legend:
            for (label, v), c in zip(parts, colors):
                rows.append(ft.Row([
                    ft.Container(width=10, height=10, border_radius=3, bgcolor=c),
                    ft.Text(label, size=13, color=t.text or None, expand=True),
                    ft.Text(f"{round(v / total * 100)}%", size=13, weight=ft.FontWeight.W_700, color=t.text or None),
                ], spacing=8))
        controls: list[ft.Control] = [ring]
        if rows:
            controls.append(ft.Column(rows, spacing=10, expand=True))
        super().__init__(controls=controls, spacing=20, vertical_alignment=ft.CrossAxisAlignment.CENTER, **kw)


class Sparkline(_Chart):
    """A tiny line without axes, for a stat card or a list row."""

    def __init__(self, values: list[float], height: float = 40, color: str | None = None, **kw: Any) -> None:
        self._series, self._color = list(values), color
        super().__init__(height, **kw)

    def draw(self, w: float, h: float) -> list[cv.Shape]:
        vals = self._series
        if len(vals) < 2 or w <= 0:
            return []
        c = self._color or (("#16A34A" if vals[-1] >= vals[0] else "#DC2626"))
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1
        step = w / (len(vals) - 1)
        pts = [(i * step, 3 + (1 - (v - lo) / span) * (h - 6)) for i, v in enumerate(vals)]
        return [cv.Path(_smooth(pts), paint=ft.Paint(style=ft.PaintingStyle.STROKE, stroke_width=2.2, color=c,
                                                     stroke_cap=ft.StrokeCap.ROUND))]
