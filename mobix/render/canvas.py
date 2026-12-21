"""Drawing on Flutter's canvas: lines, circles, arcs, rectangles, paths and text."""

from __future__ import annotations

from .controls import Canvas
from .core import Event, Value

__all__ = ["Canvas", "CanvasResizeEvent", "Shape", "Line", "Circle", "Arc", "Rect", "Oval", "Path", "Text",
           "Points", "Fill", "Color", "Shadow"]

CanvasResizeEvent = Event


class Shape(Value):
    pass


def _shape(name: str, tag: str, args: tuple[str, ...]) -> type:
    return type(name, (Shape,), {"_tag": tag, "_args": args, "__module__": __name__})


Line = _shape("Line", "line", ("x1", "y1", "x2", "y2", "paint"))
Circle = _shape("Circle", "circle", ("x", "y", "radius", "paint"))
Arc = _shape("Arc", "arc", ("x", "y", "width", "height", "start_angle", "sweep_angle", "use_center", "paint"))
Rect = _shape("Rect", "rect", ("x", "y", "width", "height", "border_radius", "paint"))
Oval = _shape("Oval", "oval", ("x", "y", "width", "height", "paint"))
Text = _shape("Text", "text", ("x", "y", "value", "style", "spans", "alignment", "text_align", "max_lines",
                               "max_width", "ellipsis", "rotate"))
Points = _shape("Points", "points", ("points", "point_mode", "paint"))
Fill = _shape("Fill", "fill", ("paint",))
Color = _shape("Color", "color", ("color", "blend_mode"))
Shadow = _shape("Shadow", "shadow", ("path", "color", "elevation", "transparent_occluder"))


class _Element(Value):
    pass


def _el(name: str, tag: str, args: tuple[str, ...]) -> type:
    return type(name, (_Element,), {"_tag": tag, "_args": args, "__module__": __name__})


class Path(Shape):
    _tag = "path"
    _args = ("elements", "paint")

    MoveTo = _el("MoveTo", "moveto", ("x", "y"))
    LineTo = _el("LineTo", "lineto", ("x", "y"))
    CubicTo = _el("CubicTo", "cubicto", ("cp1x", "cp1y", "cp2x", "cp2y", "x", "y"))
    QuadraticTo = _el("QuadraticTo", "conicto", ("cp1x", "cp1y", "x", "y", "w"))
    Arc = _el("Arc", "arc", ("x", "y", "width", "height", "start_angle", "sweep_angle"))
    ArcTo = _el("ArcTo", "arcto", ("x", "y", "radius", "rotation", "large_arc", "clockwise"))
    Oval = _el("Oval", "oval", ("x", "y", "width", "height"))
    Rect = _el("Rect", "rect", ("x", "y", "width", "height", "border_radius"))
    Close = _el("Close", "close", ())
    SubPath = _el("SubPath", "subpath", ("elements", "x", "y"))
