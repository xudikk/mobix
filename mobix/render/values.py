"""Value types: sizes, colours, borders, styles and themes, sent by value to the client."""

from __future__ import annotations

from typing import Any

from .core import Value


class Padding(Value):
    _args = ("left", "top", "right", "bottom")

    def __init__(self, left: float = 0, top: float = 0, right: float = 0, bottom: float = 0) -> None:
        super().__init__(left=left, top=top, right=right, bottom=bottom)

    @classmethod
    def all(cls, value: float) -> "Padding":
        return cls(value, value, value, value)

    @classmethod
    def symmetric(cls, horizontal: float = 0, vertical: float = 0) -> "Padding":
        return cls(horizontal, vertical, horizontal, vertical)

    @classmethod
    def only(cls, left: float = 0, top: float = 0, right: float = 0, bottom: float = 0) -> "Padding":
        return cls(left, top, right, bottom)

    @classmethod
    def zero(cls) -> "Padding":
        return cls()

    def _wire(self, enc: Any) -> Any:
        return [self.left, self.top, self.right, self.bottom]


class Margin(Padding):
    pass


class BorderSide(Value):
    _args = ("width", "color", "stroke_align", "style")

    def __init__(self, width: float = 1.0, color: Any = None, stroke_align: Any = None, style: Any = None) -> None:
        super().__init__(width=width, color=color, stroke_align=stroke_align, style=style)


class Border(Value):
    _args = ("top", "right", "bottom", "left")

    @classmethod
    def all(cls, width: float = 1.0, color: Any = None, side: BorderSide | None = None) -> "Border":
        s = side or BorderSide(width, color)
        return cls(top=s, right=s, bottom=s, left=s)

    @classmethod
    def symmetric(cls, vertical: BorderSide | None = None, horizontal: BorderSide | None = None) -> "Border":
        return cls(top=vertical, bottom=vertical, left=horizontal, right=horizontal)

    @classmethod
    def only(cls, left: BorderSide | None = None, top: BorderSide | None = None, right: BorderSide | None = None,
             bottom: BorderSide | None = None) -> "Border":
        return cls(top=top, right=right, bottom=bottom, left=left)


class BorderRadius(Value):
    _args = ("top_left", "top_right", "bottom_left", "bottom_right")

    def __init__(self, top_left: float = 0, top_right: float = 0, bottom_left: float = 0,
                 bottom_right: float = 0) -> None:
        super().__init__(top_left=top_left, top_right=top_right, bottom_left=bottom_left, bottom_right=bottom_right)

    @classmethod
    def all(cls, value: float) -> "BorderRadius":
        return cls(value, value, value, value)

    @classmethod
    def only(cls, top_left: float = 0, top_right: float = 0, bottom_left: float = 0,
             bottom_right: float = 0) -> "BorderRadius":
        return cls(top_left, top_right, bottom_left, bottom_right)

    @classmethod
    def horizontal(cls, left: float = 0, right: float = 0) -> "BorderRadius":
        return cls(left, right, left, right)

    @classmethod
    def vertical(cls, top: float = 0, bottom: float = 0) -> "BorderRadius":
        return cls(top, top, bottom, bottom)

    def _wire(self, enc: Any) -> Any:
        return [self.top_left, self.top_right, self.bottom_left, self.bottom_right]


class Alignment(Value):
    _args = ("x", "y")

    def __init__(self, x: float = 0, y: float = 0) -> None:
        super().__init__(x=x, y=y)

    def _wire(self, enc: Any) -> Any:
        return [self.x, self.y]


for _name, _xy in {"TOP_LEFT": (-1, -1), "TOP_CENTER": (0, -1), "TOP_RIGHT": (1, -1), "CENTER_LEFT": (-1, 0),
                   "CENTER": (0, 0), "CENTER_RIGHT": (1, 0), "BOTTOM_LEFT": (-1, 1), "BOTTOM_CENTER": (0, 1),
                   "BOTTOM_RIGHT": (1, 1)}.items():
    setattr(Alignment, _name, Alignment(*_xy))


class Offset(Value):
    _args = ("x", "y")

    def __init__(self, x: float = 0, y: float = 0, **kw: Any) -> None:
        super().__init__(x=x, y=y, **kw)

    def _wire(self, enc: Any) -> Any:
        return [self.x, self.y]


class Scale(Value):
    _args = ("scale", "scale_x", "scale_y", "alignment")


class Rotate(Value):
    _args = ("angle", "alignment")


class Duration(Value):
    def __init__(self, microseconds: int = 0, milliseconds: int = 0, seconds: int = 0, minutes: int = 0,
                 hours: int = 0, days: int = 0) -> None:
        super().__init__(ms=((((days * 24 + hours) * 60 + minutes) * 60 + seconds) * 1000 + milliseconds
                             + microseconds / 1000))

    @property
    def in_milliseconds(self) -> float:
        return self.__dict__["ms"]

    def _wire(self, enc: Any) -> Any:
        return self.__dict__["ms"]


class Animation(Value):
    _args = ("duration", "curve")

    def __init__(self, duration: Any = 1000, curve: Any = None) -> None:
        super().__init__(duration=duration, curve=curve)

    def _wire(self, enc: Any) -> Any:
        d = self.duration
        ms = d.in_milliseconds if isinstance(d, Duration) else d
        return [ms, enc(self.curve) if self.curve is not None else None]


class TextStyle(Value):
    _args = ("size", "height", "weight", "italic", "decoration", "decoration_color", "decoration_thickness",
             "decoration_style", "font_family", "font_family_fallback", "color", "bgcolor", "shadow",
             "foreground", "letter_spacing", "word_spacing", "overflow", "baseline")


class TextSpan(Value):
    """A piece of a ``Text`` with its own style, and a link when it has ``url``:
    ``ui.Text("Read the ", spans=[ui.TextSpan("terms", url="https://example.com/terms")])``"""
    _args = ("text", "style", "spans", "url")


class BoxShadow(Value):
    _args = ("spread_radius", "blur_radius", "color", "offset", "blur_style")


class LinearGradient(Value):
    _tag = "linear"
    _args = ("colors", "tile_mode", "rotation", "stops", "begin", "end")


class RadialGradient(Value):
    _tag = "radial"
    _args = ("colors", "tile_mode", "rotation", "stops", "center", "radius", "focal", "focal_radius")


class SweepGradient(Value):
    _tag = "sweep"
    _args = ("colors", "center", "start_angle", "end_angle", "tile_mode", "rotation", "stops")


class Blur(Value):
    _args = ("sigma_x", "sigma_y", "tile_mode")


class DecorationImage(Value):
    _args = ("src", "color_filter", "fit", "alignment", "repeat", "match_text_direction", "scale", "opacity",
             "filter_quality", "invert_colors", "anti_alias")


class BoxDecoration(Value):
    _args = ("bgcolor", "image", "border", "border_radius", "shadows", "gradient", "shape", "blend_mode")


class ButtonStyle(Value):
    _args = ("color", "bgcolor", "overlay_color", "shadow_color", "elevation", "animation_duration", "padding",
             "side", "shape", "alignment", "enable_feedback", "text_style", "icon_size", "icon_color",
             "visual_density", "mouse_cursor")


class RoundedRectangleBorder(Value):
    _tag = "rounded"
    _args = ("side", "radius")


class StadiumBorder(Value):
    _tag = "stadium"
    _args = ("side",)


class CircleBorder(Value):
    _tag = "circle"
    _args = ("side",)


class BeveledRectangleBorder(Value):
    _tag = "beveled"
    _args = ("side", "radius")


class ContinuousRectangleBorder(Value):
    _tag = "continuous"
    _args = ("side", "radius")


class OutlineInputBorder(Value):
    _tag = "outline"
    _args = ("side", "border_radius", "gap_padding")


class UnderlineInputBorder(Value):
    _tag = "underline"
    _args = ("side", "border_radius")


class Paint(Value):
    _args = ("color", "blend_mode", "blur_image", "anti_alias", "gradient", "stroke_cap", "stroke_join",
             "stroke_miter_limit", "stroke_width", "stroke_dash_pattern", "style")


class PaintLinearGradient(Value):
    _tag = "linear"
    _args = ("begin", "end", "colors", "color_stops", "tile_mode")


class PaintRadialGradient(Value):
    _tag = "radial"
    _args = ("center", "radius", "colors", "color_stops", "tile_mode", "focal", "focal_radius")


class DropdownOption(Value):
    _args = ("key", "text", "content", "leading_icon", "trailing_icon", "style")


# ------------------------------------------------------------------ themes
class Theme(Value):
    _args = ("color_scheme_seed",)


class ColorScheme(Value):
    pass


class TextTheme(Value):
    pass


class AppBarTheme(Value):
    pass


class CardTheme(Value):
    pass


class ListTileTheme(Value):
    pass


class InputDecorationTheme(Value):
    pass


class FilledButtonTheme(Value):
    _args = ("style",)


class OutlinedButtonTheme(Value):
    _args = ("style",)


class TextButtonTheme(Value):
    _args = ("style",)


class ButtonTheme(Value):
    _args = ("style",)


class IconButtonTheme(Value):
    _args = ("style",)


class FloatingActionButtonTheme(Value):
    pass


class ChipTheme(Value):
    pass


class NavigationBarTheme(Value):
    pass


class SnackBarTheme(Value):
    pass


class DialogTheme(Value):
    pass


class DividerTheme(Value):
    pass


class IconTheme(Value):
    pass


class SwitchTheme(Value):
    pass


class CheckboxTheme(Value):
    pass


class PageTransitionsTheme(Value):
    _args = ("android", "ios", "linux", "macos", "windows")
