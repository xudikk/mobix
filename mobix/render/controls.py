"""The controls Mobix draws with Flutter. Names and arguments follow the ones Mobix apps already use."""

from __future__ import annotations

from typing import Any

from .core import Control


def _c(name: str, type_: str, args: tuple[str, ...] = (), defaults: dict[str, Any] | None = None,
       doc: str = "") -> type:
    cls = type(name, (Control,), {"_type": type_, "_args": args, "_defaults": defaults or {}, "__doc__": doc,
                                  "__module__": __name__})
    return cls


# ------------------------------------------------------------------ layout
class Container(Control):
    """A box: padding, colour, gradient, border, rounded corners, shadow, picture, click."""
    _type = "container"
    _args = ("content",)


class Column(Control):
    _type = "column"
    _args = ("controls",)
    _defaults = {"controls": []}


class Row(Control):
    _type = "row"
    _args = ("controls",)
    _defaults = {"controls": []}


class Stack(Control):
    _type = "stack"
    _args = ("controls",)
    _defaults = {"controls": []}


class ListView(Control):
    _type = "listview"
    _args = ("controls",)
    _defaults = {"controls": []}


class GridView(Control):
    _type = "gridview"
    _args = ("controls",)
    _defaults = {"controls": []}


Divider = _c("Divider", "divider")
VerticalDivider = _c("VerticalDivider", "vdivider")
SafeArea = _c("SafeArea", "safearea", ("content",))
Card = _c("Card", "card", ("content",))
Placeholder = _c("Placeholder", "placeholder", ("content",))
TransparentPointer = _c("TransparentPointer", "transparentpointer", ("content",))
WindowDragArea = _c("WindowDragArea", "windowdragarea", ("content",))
Hero = _c("Hero", "hero", ("tag", "content"))
Shimmer = _c("Shimmer", "shimmer", ("content",))


class AnimatedSwitcher(Control):
    _type = "animatedswitcher"
    _args = ("content",)


class GestureDetector(Control):
    _type = "gesturedetector"
    _args = ("content",)


class PageView(Control):
    _type = "pageview"
    _args = ("controls",)
    _defaults = {"controls": []}

    async def go_to_page(self, index: int, animation_duration: Any = None, animation_curve: Any = None) -> None:
        ms = getattr(animation_duration, "in_milliseconds", animation_duration)
        self._invoke("go_to_page", {"index": index, "duration": ms, "curve": animation_curve})

    async def next_page(self, animation_duration: Any = None, animation_curve: Any = None) -> None:
        await self.go_to_page((self.selected_index or 0) + 1, animation_duration, animation_curve)

    async def previous_page(self, animation_duration: Any = None, animation_curve: Any = None) -> None:
        await self.go_to_page(max(0, (self.selected_index or 0) - 1), animation_duration, animation_curve)


# ------------------------------------------------------------------ text, icons, pictures
Text = _c("Text", "text", ("value",))
Icon = _c("Icon", "icon", ("icon",))
Image = _c("Image", "image", ("src",))
CircleAvatar = _c("CircleAvatar", "circleavatar", ("content",))
ProgressBar = _c("ProgressBar", "progressbar")
ProgressRing = _c("ProgressRing", "progressring")
Badge = _c("Badge", "badge", ("content",))


# ------------------------------------------------------------------ buttons
def _button(name: str, type_: str) -> type:
    def __init__(self: Control, content: Any = None, **kw: Any) -> None:
        if isinstance(content, str):
            kw.setdefault("text", content)
            content = None
        if "text" in kw and isinstance(kw.get("text"), Control):
            kw["content"] = kw.pop("text")
        Control.__init__(self, content=content, **kw)
    return type(name, (Control,), {"_type": type_, "__init__": __init__, "__module__": __name__})


Button = _button("Button", "button")
ElevatedButton = _button("ElevatedButton", "button")
FilledButton = _button("FilledButton", "filledbutton")
FilledTonalButton = _button("FilledTonalButton", "filledtonalbutton")
OutlinedButton = _button("OutlinedButton", "outlinedbutton")
TextButton = _button("TextButton", "textbutton")
IconButton = _c("IconButton", "iconbutton", ("icon",))
FloatingActionButton = _button("FloatingActionButton", "fab")
Chip = _c("Chip", "chip", ("label",))


# ------------------------------------------------------------------ inputs
class TextField(Control):
    _type = "textfield"
    _args = ("value",)

    def focus(self) -> None:
        self._invoke("focus")

    async def focus_async(self) -> None:
        self.focus()


Switch = _c("Switch", "switch", ("value",))
Checkbox = _c("Checkbox", "checkbox", ("value",))
Radio = _c("Radio", "radio", ("value",))
RadioGroup = _c("RadioGroup", "radiogroup", ("content",))
Slider = _c("Slider", "slider", ("value",))
Dropdown = _c("Dropdown", "dropdown", ("value",))
ListTile = _c("ListTile", "listtile", ("title",))


# ------------------------------------------------------------------ app structure
class AppBar(Control):
    _type = "appbar"
    _args = ("leading", "title")


class NavigationBar(Control):
    _type = "navigationbar"
    _args = ("destinations",)
    _defaults = {"destinations": [], "selected_index": 0}


NavigationBarDestination = _c("NavigationBarDestination", "navdest", ("icon", "label", "selected_icon"))
BottomAppBar = _c("BottomAppBar", "bottomappbar", ("content",))
NavigationDrawer = _c("NavigationDrawer", "navdrawer", ("controls",), {"controls": []})
NavigationDrawerDestination = _c("NavigationDrawerDestination", "drawerdest", ("label", "icon", "selected_icon"))


class Tab(Control):
    """One tab of ``Tabs``: a label and / or icon, and what it shows."""
    _type = "tab"
    _args = ("label", "content", "icon")

    def __init__(self, *args: Any, **kw: Any) -> None:
        if "text" in kw:                      # the older name of label
            kw.setdefault("label", kw.pop("text"))
        super().__init__(*args, **kw)


class Tabs(Control):
    """Tabs(tabs=[Tab("New", content), Tab("Done", content)], selected_index=0, on_change=...)"""
    _type = "tabs"
    _args = ("tabs", "selected_index")
    _defaults = {"tabs": [], "selected_index": 0}


class View(Control):
    """One screen: app bar, body controls, bottom bar, floating button."""
    _type = "view"
    _args = ("route", "controls")
    _defaults = {"controls": []}


class Pagelet(Control):
    """A screen inside a screen (the phone preview draws each screen as one)."""
    _type = "pagelet"
    _args = ("content",)


# ------------------------------------------------------------------ dialogs
class AlertDialog(Control):
    _type = "alertdialog"
    _args = ("title", "content", "actions")


class SnackBar(Control):
    _type = "snackbar"
    _args = ("content",)


class BottomSheet(Control):
    """A panel that slides up from the bottom: ``request.page.show_dialog(ui.BottomSheet(content))``."""
    _type = "bottomsheet"
    _args = ("content",)


class DatePicker(Control):
    """The calendar: ``DatePicker(value=date.today(), on_change=lambda e: ...)``; ``e.control.value`` is a date.
    Also ``first_date``, ``last_date``, ``help_text``."""
    _type = "datepicker"
    _args = ("value",)


class TimePicker(Control):
    """The clock: ``TimePicker(value=time(9, 30), on_change=...)``; ``e.control.value`` is a time."""
    _type = "timepicker"
    _args = ("value",)


# ------------------------------------------------------------------ web pages and video
class WebView(Control):
    """A web page inside the screen: ``WebView("https://example.com", height=500)``, or your own ``html=``.

    Only https. ``allowed_hosts=["example.com"]`` keeps the person on those sites; ``javascript=False`` switches
    scripts off. Events carry the address in ``e.data``: ``on_load``, ``on_url_change``, ``on_blocked``; ``on_error``
    carries the reason. The page has no way into the app.
    """
    _type = "webview"
    _args = ("url",)

    def load(self, url: str) -> None:
        self.html = None
        self.url = url

    def reload(self) -> None:
        self._invoke("reload")

    def go_back(self) -> None:
        self._invoke("back")


class Video(Control):
    """A video with controls: ``Video("https://.../film.mp4")`` or ``Video("clips/intro.mp4")`` from assets/.

    mp4, webm and HLS (.m3u8), as far as the phone plays them. ``autoplay``, ``loop``, ``muted``, ``controls=False``,
    ``poster`` (a picture shown before it starts), ``aspect_ratio``. Events: ``on_load`` (length in seconds),
    ``on_change`` (playing or not), ``on_end``, ``on_error``.
    """
    _type = "video"
    _args = ("src",)

    def play(self) -> None:
        self._invoke("play")

    def pause(self) -> None:
        self._invoke("pause")

    def seek(self, seconds: float) -> None:
        self._invoke("seek", {"to": seconds})

    def set_volume(self, volume: float) -> None:
        """0 (silent) to 1."""
        self._invoke("volume", {"to": max(0.0, min(1.0, float(volume)))})


# ------------------------------------------------------------------ helpers used by the canvas module
class Canvas(Control):
    _type = "canvas"
    _args = ("shapes",)
    _defaults = {"shapes": []}
