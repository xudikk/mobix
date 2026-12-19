"""What a view receives (Request) and what it returns (Screen)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import flet as ft

if TYPE_CHECKING:
    from .app import MobixApp


@dataclass
class Tab:
    """One item of a bottom navigation bar: Tab("Notes", "/", ui.Icons.LIST).

    The label is passed through the translations when the bar is drawn.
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
    actions: list[Any] = field(default_factory=list)
    fab: Any = None
    navigation_bar: Any = None
    drawer: Any = None
    scroll: bool = True
    padding: int = 16
    appbar: bool = True
    tabs: list[Tab] = field(default_factory=list)

    def to_view(self, route: str, can_go_back: bool) -> ft.View:
        bar = None
        if self.appbar:
            bar = ft.AppBar(
                title=ft.Text(self.title),
                actions=list(self.actions),
                automatically_imply_leading=can_go_back,
            )
        return ft.View(
            route=route,
            controls=list(self.body),
            appbar=bar,
            floating_action_button=self.fab,
            navigation_bar=self.navigation_bar,
            drawer=self.drawer,
            scroll=ft.ScrollMode.AUTO if self.scroll else None,
            padding=self.padding,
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

    def refresh(self) -> None:
        """Run this view again and redraw it (after you changed data)."""
        self.app.refresh(self)

    def reverse(self, name: str, **params: Any) -> str:
        return self.app.router.reverse(name, **params)

    def toast(self, message: str) -> None:
        """Show a short message at the bottom of the screen."""
        self.app.toast(message)

    def background(self, work: Any, then: Any = None, error: Any = None) -> None:
        """Run slow work (network, big queries) off the UI thread.

        ``then(result)`` and ``error(exception)`` run back on the UI afterwards.
        Without ``error``, a failure is shown as a short message.
        """
        self.app.background(work, then, error)

    def __repr__(self) -> str:
        return f"<Request {self.url}>"
