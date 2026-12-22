"""What a view receives (Request) and what it returns (Screen)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from . import _ft as ft

if TYPE_CHECKING:
    from .app import MobixApp


@dataclass
class Tab:
    """One item of a bottom navigation bar: Tab("Notes", "/", "list") or Tab("Notes", "/", ui.Icons.LIST).

    An icon given by name follows the theme's icon style and fills in when the
    tab is active. The label is passed through the translations when the bar is drawn.
    """

    label: str
    route: str
    icon: Any = None
    selected_icon: Any = None


@dataclass
class Screen:
    """A whole phone screen: app bar, body and optional extras.

    A view may also return a plain list of controls, a single control, or a
    raw ``ft.View`` when it needs full control.
    """

    title: str = ""
    body: list[Any] = field(default_factory=list)
    subtitle: str = ""
    actions: list[Any] = field(default_factory=list)
    fab: Any = None
    navigation_bar: Any = None
    drawer: Any = None
    scroll: bool = True
    padding: int = 16
    appbar: bool = True
    tabs: list[Tab] = field(default_factory=list)
    background: Any = None      # a colour; None = the theme's background
    spacing: int = 12           # space between the body's controls

    def to_view(self, route: str, can_go_back: bool) -> ft.View:
        from . import theme

        bar = None
        if self.appbar:
            title: Any = ft.Text(self.title)
            if self.subtitle:
                t = theme.tokens()
                title = ft.Column([ft.Text(self.title),
                                   ft.Text(self.subtitle, size=13, weight=ft.FontWeight.W_500,
                                           color=t.muted or ft.Colors.ON_SURFACE_VARIANT)], spacing=0, tight=True)
            actions = list(self.actions)
            bar = ft.AppBar(
                title=title,
                actions=actions,
                actions_padding=ft.Padding.only(right=8) if actions else None,
                automatically_imply_leading=can_go_back,
                toolbar_height=72 if self.subtitle else None,
            )
        bgcolor, decoration = theme.background()
        if self.background is not None:
            bgcolor, decoration = self.background, None
        return ft.View(
            route=route,
            controls=list(self.body),
            appbar=bar,
            floating_action_button=self.fab,
            navigation_bar=self.navigation_bar,
            drawer=self.drawer,
            scroll=ft.ScrollMode.AUTO if self.scroll else None,
            padding=self.padding,
            spacing=self.spacing,
            bgcolor=bgcolor,
            decoration=decoration,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,  # inputs use the full width
        )


class Redirect:
    """Return this from a view to open another screen instead (e.g. the login screen)."""

    def __init__(self, target: str, **params: Any) -> None:
        self.target = target
        self.params = params

    def __repr__(self) -> str:
        return f"<Redirect {self.target} {self.params}>"


class Request:
    """Passed to every view as its first argument.

    ``request.params`` holds the URL parameters (also passed as keyword
    arguments), ``request.query`` the query string, and the methods below
    move between screens.
    """

    def __init__(self, app: MobixApp, url: str, params: dict[str, Any], query: dict[str, str]) -> None:
        self.app = app
        self.url = url
        self.params = params
        self.query = query

    @property
    def user(self) -> Any:
        """The logged-in user (mobix.auth), or an anonymous user."""
        return self.app.user

    @property
    def page(self) -> ft.Page:
        return self.app.page

    def navigate(self, target: str, replace: bool = False, **params: Any) -> None:
        """Open another screen by route name or URL: ``request.navigate("note-detail", pk=3)``."""
        self.app.navigate(target, replace=replace, **params)

    def back(self, refresh: bool = False) -> None:
        """Go to the previous screen; ``refresh=True`` redraws it (data changed)."""
        self.app.back(refresh=refresh)

    def refresh(self, **query: Any) -> None:
        """Run this view again and redraw it (after you changed data).

        Keyword arguments change the screen's query string first, so a view can
        keep small state in its URL: ``request.refresh(tab="done")`` then
        ``request.query.get("tab")``. Pass ``None`` or "" to remove a key.
        """
        if query:
            from urllib.parse import urlencode

            q = dict(self.query)
            for key, value in query.items():
                if value is None or value == "":
                    q.pop(key, None)
                else:
                    q[key] = str(value)
            self.query = q
            self.url = self.url.split("?")[0] + ("?" + urlencode(q) if q else "")
        self.app.refresh(self)

    def reverse(self, name: str, **params: Any) -> str:
        return self.app.router.reverse(name, **params)

    def toast(self, message: str) -> None:
        """Show a short message at the bottom of the screen."""
        self.app.toast(message)

    def open_url(self, url: str) -> None:
        """Open a link: https in the browser, ``mailto:``, ``tel:``, ``sms:``, ``geo:`` in their apps."""
        self.page.open_url(url)

    def copy(self, text: str) -> None:
        """Put text on the clipboard."""
        self.page.copy(text)

    def share(self, text: str, title: str | None = None) -> None:
        """Android's share sheet."""
        self.page.share(text, title)

    def haptic(self, kind: str = "light") -> None:
        """A short vibration: light, medium, heavy or select."""
        self.page.haptic(kind)

    def pick_date(self, on_pick: Any, value: Any = None, **kw: Any) -> None:
        """The calendar: ``request.pick_date(lambda day: ...)`` gets a ``datetime.date``."""
        self.page.show_dialog(ft.DatePicker(value=value, on_change=lambda e: on_pick(e.control.value), **kw))

    def pick_time(self, on_pick: Any, value: Any = None, **kw: Any) -> None:
        """The clock: ``request.pick_time(lambda t: ...)`` gets a ``datetime.time``."""
        self.page.show_dialog(ft.TimePicker(value=value, on_change=lambda e: on_pick(e.control.value), **kw))

    # -- the phone itself (mobix/phone.py) ---------------------------------
    def take_photo(self, on_photo: Any, on_error: Any = None, max_size: int = 2048) -> None:
        """The camera app. ``on_photo(photo)`` gets a PhoneFile (``photo.path``, ``photo.save("photos")``);
        nothing is called when the person goes back. ``max_size``: its longer side in pixels, 0 for the original."""
        self._files("camera", {"max_size": max_size}, on_photo, on_error, False)

    def record_video(self, on_video: Any, on_error: Any = None, max_seconds: int | None = None) -> None:
        """The camera app, for a video."""
        self._files("camera", {"video": True, "max_seconds": max_seconds}, on_video, on_error, False)

    def pick_image(self, on_pick: Any, on_error: Any = None, multiple: bool = False, max_size: int = 2048) -> None:
        """Choose a picture. With ``multiple=True`` ``on_pick`` gets a list."""
        self._files("pick", {"types": ["image/*"], "multiple": multiple, "max_size": max_size}, on_pick, on_error, multiple)

    def pick_file(self, on_pick: Any, on_error: Any = None, types: list[str] | None = None,
                  multiple: bool = False) -> None:
        """Choose any file, or only some kinds: ``types=["application/pdf", "text/csv"]``."""
        self._files("pick", {"types": list(types or []), "multiple": multiple}, on_pick, on_error, multiple)

    def _files(self, method: str, args: dict[str, Any], done: Any, error: Any, many: bool) -> None:
        from . import phone

        def answer(value: Any) -> None:
            files = phone.as_files(value)
            if files:
                done(files if many else files[0])
        phone.ask(self, method, {k: v for k, v in args.items() if v is not None}, answer, error)

    def get_location(self, on_location: Any, on_error: Any = None, precise: bool = True, timeout: float = 20) -> None:
        """Where the phone is, once: ``on_location(here)`` with ``here.latitude``, ``.longitude``, ``.accuracy``."""
        from . import phone

        phone.ask(self, "location", {"precise": precise, "timeout": int(timeout * 1000)},
                  lambda v: on_location(phone.as_location(v)), on_error)

    def notify(self, title: str, text: str = "", at: Any = None, every: str | None = None, id: int | None = None,
               route: str | None = None, channel: str | None = None, on_error: Any = None) -> int:
        """A notification on this phone, now or later, also when the app is closed. No server needed.

        ``at``: a datetime, a time (its next one) or a timedelta. ``every``: "hour", "day" or "week". The same ``id``
        replaces the earlier one. ``route``: the screen a tap opens. Returns the id, for ``cancel_notification``.
        """
        from . import phone

        item = phone.notification(title, text, at, every, id, route, channel)
        phone.ask(self, "notify", item, lambda v: None, on_error)
        return item["id"]

    def cancel_notification(self, id: int | None = None) -> None:
        """Take back one notification (shown or planned), or all of them."""
        from . import phone

        phone.ask(self, "cancel_notification", {"id": id}, lambda v: None, lambda e: None)

    def open_app_settings(self) -> None:
        """The phone's settings page of this app, where a refused permission can be allowed."""
        from . import phone

        phone.ask(self, "app_settings", {}, lambda v: None, lambda e: None)

    def background(self, work: Any, then: Any = None, error: Any = None) -> None:
        """Run slow work (network, big queries) off the UI thread.

        ``then(result)`` and ``error(exception)`` run back on the UI afterwards.
        Without ``error``, a failure is shown as a short message.
        """
        self.app.background(work, then, error)

    def __repr__(self) -> str:
        return f"<Request {self.url}>"
