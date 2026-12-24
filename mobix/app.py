"""The Mobix runtime: turns urls.py + views.py into a live Flutter app."""

from __future__ import annotations

import contextlib
import importlib
import logging
import os
import sys
import threading
import traceback
from typing import Any

from . import _ft as ft

from . import db, motion, theme
from .conf import settings
from .i18n import gettext
from .screens import Redirect, Request, Screen
from .urls import Resolver404, Router

log = logging.getLogger("mobix")

# What a screen is made of. Refreshing a screen copies these onto the View that is
# already on the phone, so Flutter redraws it in place instead of opening a new page.
VIEW_PARTS = ("controls", "appbar", "bottom_appbar", "navigation_bar", "floating_action_button",
              "floating_action_button_location", "drawer", "end_drawer", "bgcolor", "padding", "scroll",
              "spacing", "horizontal_alignment", "vertical_alignment", "decoration", "route", "data")


def morph(old: ft.View, new: ft.View) -> ft.View:
    """Give ``old`` the contents of ``new`` and return ``old`` (same object, same page on screen)."""
    for part in VIEW_PARTS:
        setattr(old, part, getattr(new, part, None))
    return old


def error_summary(exc: BaseException, limit: int = 240) -> str:
    """``IntegrityError: UNIQUE constraint failed: wallet_budget.category``: one line, short enough for a phone."""
    text = str(exc).strip().splitlines()
    line = f"{type(exc).__name__}: {text[0]}" if text and text[0] else type(exc).__name__
    return line if len(line) <= limit else line[:limit - 1] + "…"


def _project_dir() -> str:
    return os.path.abspath(os.environ.get("MOBIX_PROJECT_DIR", os.getcwd()))


class MobixApp:
    def __init__(self, page: ft.Page, dev: bool = False, show_errors: bool = False) -> None:
        self.page = page
        self.dev = dev
        self.stack: list[tuple[Request, ft.View]] = []
        self.router: Router = Router([])
        self.user: Any = None
        self.frame: Any = None
        self._dirty: set[int] = set()   # ids of views whose contents changed since the last draw
        self._navs: dict[tuple, Any] = {}   # bottom bars kept between tab switches, so they animate
        self.last_error: BaseException | None = None   # what the last screen that failed to build raised
        # The window and the phone draw on one thread. In tests a message from a server arrives on another one,
        # and an older drawing must not land on top of a newer one.
        self._drawing: Any = contextlib.nullcontext() if hasattr(page, "run_task") else threading.RLock()
        self.broken: Exception | None = None   # the project could not be loaded (show_errors=True)
        try:
            self.load_project()
        except Exception as exc:
            if not show_errors:
                raise
            log.exception("The project could not be loaded")
            self.broken = exc
        self.setup_page()

    # ------------------------------------------------------------------ setup
    def load_project(self) -> None:
        """Import settings, models (auto-migrating the database) and urls."""
        global _prepared
        patterns, _prepared = _prepared, None    # loaded while the phone's Flutter was starting
        if patterns is None:
            patterns = load_code()
        self.router = Router(patterns)
        self.user = self._session_user()

    @staticmethod
    def _session_user() -> Any:
        if "mobix.auth" in settings.INSTALLED_APPS:
            from . import auth
            return auth.current_user()
        from .auth_anon import AnonymousUser
        return AnonymousUser()

    def setup_page(self) -> None:
        p = self.page
        p.title = settings.APP_NAME
        p.on_view_pop = self._on_view_pop
        p.on_open_route = self._on_open_route
        object.__setattr__(p, "_mobix_on_error", self.handler_failed)   # a button's handler raised (native renderer)
        self.setup_theme()
        if self.dev and p.window is not None and (ft.RENDERER == "native" or not getattr(p, "web", False)):
            p.title = f"{settings.APP_NAME} · Mobix live"
            p.window.always_on_top = os.environ.get("MOBIX_ON_TOP", "1") == "1"
            device_name = os.environ.get("MOBIX_DEVICE") or settings.PREVIEW_DEVICE
            if device_name != "none":
                from .device import DEVICES, Frame
                if device_name not in DEVICES:
                    raise ValueError(f"Unknown device '{device_name}'. Choose: {', '.join(DEVICES)} or none")
                if self.frame is None or self.frame.device is not DEVICES[device_name]:
                    self.frame = Frame(p, DEVICES[device_name], self.back)
                self.frame.setup_window()
                self.frame.start_clock()
            else:
                self.frame = None
                p.window.width = settings.PREVIEW_WIDTH
                p.window.height = settings.PREVIEW_HEIGHT
                p.window.resizable = True

    def setup_theme(self) -> None:
        """Apply mobix.theme (THEME, THEME_COLOR, THEME_MODE, FONT) to the page."""
        p = self.page
        theme.bind(p)
        self._navs.clear()
        p.theme_mode = theme.flet_mode()
        p.theme, p.dark_theme = theme.flet_theme(False), theme.flet_theme(True)
        fonts = theme.font_map(os.path.join(_project_dir(), "assets"))
        if fonts:
            p.fonts = fonts
        p.on_platform_brightness_change = self._brightness_changed

    def apply_theme(self) -> None:
        """Redraw the whole app after the theme or light/dark mode changed (ui.ThemeModeSwitch)."""
        self.setup_theme()
        if self.frame is not None:
            self.frame.restyle()
        self.rerender_all()

    def _brightness_changed(self, e: Any = None) -> None:
        if theme.mode() == "system":   # the phone switched light/dark: our own colours follow
            self.apply_theme()

    def start(self) -> None:
        if self.broken is not None:     # a failed migration, an import error: say it, instead of a blank screen
            self.stack = [(Request(self, "/", {}, {}), self.error_view("(start)", self.broken, False))]
            self.sync(animate=False)
            return
        # MOBIX_START_ROUTE opens another screen first (handy for screenshots and while you design one)
        self.navigate(os.environ.get("MOBIX_START_ROUTE") or settings.INITIAL_ROUTE, replace=True)
        session = getattr(self.page, "_session", None)
        route = getattr(session, "launch_route", None)
        if route and route != settings.INITIAL_ROUTE:      # opened by a tap on a notification
            session.launch_route = None
            self.navigate(route)

    # ------------------------------------------------------------- rendering
    def build(self, url: str, can_go_back: bool | None = None) -> tuple[Request, ft.View]:
        if can_go_back is None:
            can_go_back = bool(self.stack)
        try:
            for _ in range(5):  # follow Redirects, but never loop forever
                match = self.router.resolve(url)
                request = Request(self, url, match.params, match.query)
                result = match.route.view(request, **match.params)
                if not isinstance(result, Redirect):
                    return request, self._to_view(result, url, can_go_back)
                url = self.router.to_url(result.target, **result.params)
            raise RuntimeError("Too many redirects")
        except Exception as exc:  # show the error on the phone instead of crashing
            log.exception("Error while rendering %s", url)
            self.last_error = exc
            request = Request(self, url, {}, {})
            return request, self.error_view(url, exc, can_go_back)

    def _to_view(self, result: Any, url: str, can_go_back: bool) -> ft.View:
        pill = None
        if isinstance(result, Screen) and result.tabs and result.navigation_bar is None:
            if theme.current().nav_style == "pill":
                pill = self._pill_bar(result.tabs, url)
            else:
                result.navigation_bar = self._tab_bar(result.tabs, url)
            can_go_back = can_go_back and not any(t.route == url.split("?")[0] for t in result.tabs)
        if isinstance(result, Screen) and pill is not None:
            view = result.to_view(url, can_go_back)
            view.bottom_appbar = ft.BottomAppBar(content=pill, bgcolor=ft.Colors.TRANSPARENT, elevation=0,
                                                 padding=0, height=pill.total_height,
                                                 shadow_color=ft.Colors.TRANSPARENT)
            return view
        if isinstance(result, ft.View):
            result.route = result.route or url
            return result
        if isinstance(result, Screen):
            return result.to_view(url, can_go_back)
        if isinstance(result, (list, tuple)):
            return Screen(body=list(result), appbar=False).to_view(url, can_go_back)
        if isinstance(result, ft.Control):
            return Screen(body=[result], appbar=False).to_view(url, can_go_back)
        raise TypeError(f"A view must return a Screen, a list of controls or a control, not {type(result).__name__}")

    @staticmethod
    def _selected_tab(tabs: list[Any], url: str) -> int:
        here = url.split("?")[0]
        selected = 0
        for i, tab in enumerate(tabs):
            if here == tab.route or (tab.route != "/" and here.startswith(tab.route.rstrip("/") + "/")):
                selected = i
        return selected

    def _nav_key(self, tabs: list[Any], kind: str) -> tuple:
        # one bar per stack depth: a pushed screen with tabs must not share the bar below it
        return (kind, len(self.stack), tuple((t.label, t.route) for t in tabs))

    def _pill_bar(self, tabs: list[Any], url: str) -> Any:
        from .components import NavBar

        selected = self._selected_tab(tabs, url)
        key = self._nav_key(tabs, "pill")
        bar = self._navs.get(key)
        if bar is None:
            bar = NavBar(tabs, selected, on_select=lambda i: self.navigate(tabs[i].route, replace=True))
            self._navs[key] = bar
        else:
            bar.select(selected)
        return bar

    def _tab_bar(self, tabs: list[Any], url: str) -> ft.NavigationBar:
        from .i18n import gettext  # labels are translated when drawn, so a language switch shows at once

        selected = self._selected_tab(tabs, url)
        key = self._nav_key(tabs, "material")
        bar = self._navs.get(key)

        def change(e: Any) -> None:
            index = e.control.selected_index
            if index != self._selected_tab(tabs, self.stack[-1][0].url if self.stack else "/"):
                self.navigate(tabs[index].route, replace=True)

        from .components import _icon  # Tab icons may be names ("home") or ui.Icons members

        destinations = [ft.NavigationBarDestination(
            label=gettext(t.label), icon=_icon(t.icon) or ft.Icons.CIRCLE_OUTLINED,
            selected_icon=_icon(t.selected_icon or t.icon, True) if (t.selected_icon or isinstance(t.icon, str))
            else None) for t in tabs]
        if bar is None:
            bar = ft.NavigationBar(selected_index=selected, on_change=change, destinations=destinations)
            self._navs[key] = bar
        else:  # same bar, new index: Flutter slides the indicator
            bar.selected_index = selected
            for d, new in zip(bar.destinations, destinations):
                d.label = new.label
        return bar

    def background(self, work: Any, then: Any = None, error: Any = None) -> None:
        def runner() -> None:
            try:
                result = work()
            except Exception as exc:  # report on the UI thread
                log.exception("Background work failed")
                self._call_ui(error or (lambda ex: self.toast(gettext("Error: {error}", error=ex))), exc)
                return
            if then is not None:
                self._call_ui(then, result)

        if hasattr(self.page, "run_thread"):
            self.page.run_thread(runner)
        else:  # tests / fake pages
            runner()

    def _call_ui(self, fn: Any, arg: Any) -> None:
        async def call() -> None:
            fn(arg)

        if hasattr(self.page, "run_task"):
            try:
                self.page.run_task(call)
                return
            except Exception:
                pass
        fn(arg)

    def error_view(self, url: str, exc: BaseException, can_go_back: bool) -> ft.View:
        """The screen shown when a view raised: what broke, and a way on (Try again, Back or Home).

        While you develop (``runserver``) it shows the whole traceback. In an APK it shows a short,
        readable reason and keeps the full traceback in the log (``adb logcat | grep mobix``).
        """
        if isinstance(exc, Resolver404):
            title, detail = gettext("Screen not found"), str(exc)
        elif isinstance(exc, db.DoesNotExist):   # like Django's Http404: the item was deleted or never existed
            title, detail = gettext("Not found"), str(exc) if self.dev else gettext("This item no longer exists.")
        elif self.dev:
            title, detail = f"{type(exc).__name__}", "".join(traceback.format_exception(exc))
        else:
            title, detail = gettext("Something went wrong."), gettext("This screen could not open.")
        fg = ft.Colors.WHITE if self.dev else None
        controls: list[Any] = [
            ft.Text(gettext("While opening {url}", url=url), color=fg, weight=ft.FontWeight.BOLD),
            ft.Text(detail, selectable=True, font_family="monospace" if self.dev else None, size=12 if self.dev else 15,
                    color=fg),
        ]
        if not self.dev and not isinstance(exc, (Resolver404, db.DoesNotExist)):
            controls.append(ft.Text(error_summary(exc), selectable=True, size=12, font_family="monospace",
                                    color=ft.Colors.ON_SURFACE_VARIANT))
        if self.dev:
            controls.append(ft.Text("Fix the code and save: the preview reloads by itself.",
                                    color=ft.Colors.AMBER_200, italic=True))
        buttons = [ft.FilledButton(gettext("Try again"), icon=ft.Icons.REFRESH, on_click=lambda e: self.retry(url))]
        if can_go_back:
            buttons.append(ft.OutlinedButton(gettext("Back"), icon=ft.Icons.ARROW_BACK, on_click=lambda e: self.back()))
        elif url.split("?")[0] != self.router.to_url(settings.INITIAL_ROUTE).split("?")[0]:
            buttons.append(ft.OutlinedButton(gettext("Home"), icon=ft.Icons.HOME_OUTLINED,
                                             on_click=lambda e: self.navigate(settings.INITIAL_ROUTE, replace=True)))
        controls.append(ft.Container(height=8))
        controls.append(ft.Row(buttons, spacing=12, wrap=True))
        return ft.View(
            route=url,
            data="mobix-error",
            bgcolor=ft.Colors.RED_900 if self.dev else None,
            scroll=ft.ScrollMode.AUTO,
            padding=20,
            appbar=ft.AppBar(title=ft.Text(title), bgcolor=ft.Colors.RED_700,
                             automatically_imply_leading=can_go_back),
            controls=controls,
        )

    def retry(self, url: str) -> None:
        """Build the error screen's own URL again (Try again)."""
        if self.broken is not None:
            self.broken = None
            try:
                self.load_project()
            except Exception as exc:
                self.broken = exc
            self.stack.clear()
            self.start()
            return
        for i, (req, view) in enumerate(self.stack):
            if getattr(view, "data", None) == "mobix-error" and req.url == url:
                motion.set_enabled(True)
                self._put(i, self.build(url, can_go_back=i > 0))
                self.sync(animate=False)
                return
        self.navigate(url, replace=not self.stack)

    def handler_failed(self, exc: BaseException) -> None:
        """A button's handler raised: the screen stays where it is and a short message says what broke."""
        try:
            self.toast(gettext("Error: {error}", error=error_summary(exc)))
            self.page.update()
        except Exception:
            log.exception("Could not show the error")

    def _put(self, index: int, built: tuple[Request, ft.View]) -> None:
        """Place a freshly built screen at ``index``, reusing the View that is already there."""
        request, view = built
        if index < len(self.stack):
            before, old = self.stack[index]
            if before.url.split("?")[0] == request.url.split("?")[0]:   # the same screen again
                self._keep(old, view)
            self.stack[index] = (request, morph(old, view))
            self._dirty.add(id(old))
        else:
            self.stack.append(built)
            self._dirty.add(id(view))

    def _keep(self, old: ft.View, new: ft.View) -> None:
        """Let the new controls take the place of the old ones, so the phone redraws only what changed."""
        session = getattr(self.page, "_session", None)
        if session is None or not hasattr(session, "nodes"):    # the Flet renderer does its own
            return
        from .render.reconcile import reconcile
        reconcile(session, [(getattr(old, p, None), getattr(new, p, None)) for p in VIEW_PARTS if p != "data"], old)

    def sync(self, animate: bool = True) -> None:
        views = [view for _, view in self.stack]
        if self.frame is not None and views:  # phone preview: screens slide inside the device body
            root = self.frame.root
            if len(self.page.views) != 1 or self.page.views[0] is not root:
                self.page.views.clear()
                self.page.views.append(root)
            self.frame.show(views, self._dirty, animate, theme.current().transition)
        elif len(self.page.views) != len(views) or any(a is not b for a, b in zip(self.page.views, views)):
            self.page.views.clear()
            self.page.views.extend(views)
        self._dirty.clear()
        self.page.update()
        motion.flush(self.page)

    # ------------------------------------------------------------ navigation
    def navigate(self, target: str, replace: bool = False, **params: Any) -> None:
        """Open a screen. ``replace=True`` swaps the whole stack (tabs, after login) without a page transition."""
        url = self.router.to_url(target, **params) if not target.startswith("/") or params else target
        motion.set_enabled(True)   # a screen that opens plays its entrance animations
        if replace and self.stack:
            del self.stack[1:]
            self._put(0, self.build(url, can_go_back=False))
            self.sync(animate=False)
            return
        if replace:
            self.stack.clear()
        self.stack.append(self.build(url))
        self.sync()

    def back(self, refresh: bool = False) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            if refresh:
                self.refresh()  # redraw the screen we came back to, in place
                return
            self.sync()

    def refresh(self, request: Request | None = None) -> None:
        """Redraw one screen (or the top one) in place, keeping the back stack and the page itself."""
        with self._drawing:
            self._refresh(request)

    def _refresh(self, request: Request | None) -> None:
        if not self.stack:
            return
        index, found = len(self.stack) - 1, False
        for i, (req, _) in enumerate(self.stack):
            if req is request:
                index, found = i, True
        url = self.stack[index][0].url
        if request is not None and (found or request.url.split("?")[0] == url.split("?")[0]):
            url = request.url   # an older request of the same screen (a background callback) may carry a new query
        motion.set_enabled(False)  # redrawn in place: no entrance animations again
        try:
            request_, view = self.build(url, can_go_back=index > 0)
        finally:
            motion.set_enabled(True)
        old_view = self.stack[index][1]
        if getattr(view, "data", None) == "mobix-error" and getattr(old_view, "data", None) != "mobix-error" \
                and not self.dev:
            # An APK keeps the screen the person was on (with its scroll and input) and says what broke.
            self.toast(gettext("Error: {error}", error=error_summary(self.last_error)))
            self.page.update()
            return
        self._put(index, (request_, view))
        self.sync()

    def rerender_all(self) -> None:
        """Redraw every open screen in place (hot reload): no page is closed or opened again."""
        urls = [req.url for req, _ in self.stack] or [settings.INITIAL_ROUTE]
        del self.stack[len(urls):]
        motion.set_enabled(False)
        try:
            for i, url in enumerate(urls):
                self._put(i, self.build(url, can_go_back=i > 0))
        finally:
            motion.set_enabled(True)
        self.sync(animate=False)

    def toast(self, message: str) -> None:
        self.page.show_dialog(ft.SnackBar(ft.Text(message), duration=1500))

    def _on_open_route(self, e: Any) -> None:
        """A notification was tapped while the app was open."""
        route = getattr(e, "data", None)
        if isinstance(route, str) and route.startswith("/") and (not self.stack or self.stack[-1][0].url != route):
            self.navigate(route)

    def _on_view_pop(self, e: Any = None) -> None:
        self.back()

    # ------------------------------------------------------------ dev reload
    def reload_code(self) -> None:
        """Forget the project's modules, import them again and redraw every screen."""
        import importlib.util

        root = _project_dir()
        sys.dont_write_bytecode = True  # an edit within the same second could reuse a stale .pyc
        for name, mod in list(sys.modules.items()):
            f = getattr(mod, "__file__", None) or ""
            if f and os.path.abspath(f).startswith(root + os.sep) and not name.startswith("mobix"):
                del sys.modules[name]
                try:
                    os.remove(importlib.util.cache_from_source(f))
                except (OSError, ValueError, NotImplementedError):
                    pass
        importlib.invalidate_caches()
        for table, model in list(db.registry.items()):
            if model.__module__ not in sys.modules:
                del db.registry[table]
        try:
            self.load_project()
            self.setup_page()
            if self.broken is not None:
                self.broken = None
                self.stack.clear()
        except Exception as exc:
            log.exception("Reload failed")
            self.stack = [(Request(self, "/", {}, {}), self.error_view("(reload)", exc, False))]
            self.sync(animate=False)
            return
        self.rerender_all()


_prepared: list | None = None
_loaded = False         # the project's code could be loaded, the last time it was tried


def load_code() -> list:
    """Import the project (settings, apps, models, urls), migrate the database, return urlpatterns."""
    global _loaded
    _loaded = False
    settings.reload()
    from . import i18n
    i18n.reset()
    load_installed_apps()
    models_name = settings.MODELS_MODULE
    try:
        importlib.import_module(models_name)
    except ModuleNotFoundError as exc:
        if exc.name != models_name:
            raise
    urlconf = importlib.import_module(settings.ROOT_URLCONF)
    patterns = getattr(urlconf, "urlpatterns", None)
    if patterns is None:
        raise RuntimeError(f"{settings.ROOT_URLCONF}.py must define 'urlpatterns'")
    db.migrate()
    if "mobix.sync" in sys.modules:       # a model is registered with it
        from . import sync
        sync.setup()
    prune_admin()
    _loaded = True
    return list(patterns)


def prepare() -> None:
    """Load the project before the first client connects (the built app on a phone)."""
    global _prepared
    _prepared = load_code()
    import importlib.util
    for name in ("mobix.components",):    # what the first screen will need
        if importlib.util.find_spec(name) is not None:
            importlib.import_module(name)


def background_job(what: str) -> str:
    """Android woke the app without a screen (SyncJob.kt). ``what``: "sync" or "send". See ``sync.background``."""
    if not _loaded:             # an update that doesn't start: the next opening says what is wrong
        return "done"
    if "mobix.sync" not in sys.modules:
        return "off"
    from . import sync

    return sync.background(send_only=what == "send")


def material_theme(seed: str, dark: bool) -> ft.Theme:
    """The Flutter theme of the app (kept for older code; see mobix.theme)."""
    return theme.flet_theme(dark)


def prune_admin() -> None:
    """Forget admin registrations of models that no longer exist (after a hot reload)."""
    admin = sys.modules.get("mobix.admin")
    if admin is not None:
        for slug, ma in list(admin.site.items()):
            if db.registry.get(slug) is not ma.model:
                del admin.site[slug]


def load_installed_apps() -> None:
    """Import every app in INSTALLED_APPS, like Django: the app, its models, its
    AppConfig.ready(), and (when the admin is installed) its admin.py."""
    from . import apps

    apps.registry.clear()
    configs = []
    for entry in settings.INSTALLED_APPS:
        cfg = apps.config_for(entry)
        apps.registry[cfg.label] = cfg
        configs.append(cfg)
        if not cfg.name.startswith("mobix.") and hasattr(cfg.module, "__path__"):
            try:
                importlib.import_module(f"{cfg.name}.models")
            except ModuleNotFoundError as exc:
                if exc.name != f"{cfg.name}.models":
                    raise
    for cfg in configs:
        hook = getattr(cfg.module, "ready", None)   # built-in apps (mobix.auth, mobix.admin)
        if callable(hook):
            hook()
        cfg.ready()
    if any(c.name == "mobix.admin" for c in configs):
        from . import admin

        admin.autodiscover()


def _window_size() -> tuple[int, int]:
    """How big a browser window with the preview starts (it adjusts itself once the phone is drawn)."""
    from .device import DEVICES, Frame

    try:
        name = os.environ.get("MOBIX_DEVICE") or settings.PREVIEW_DEVICE
        if name not in DEVICES:
            return int(settings.PREVIEW_WIDTH), int(settings.PREVIEW_HEIGHT) + Frame.TITLE_BAR
        w, h = Frame(None, DEVICES[name], lambda: None, browser=True).size
        return w, h + Frame.TITLE_BAR
    except Exception:           # broken settings are shown on the screen, not here
        return 460, 960


def run(dev: bool | None = None) -> None:
    """Start the app. ``main.py`` of every Mobix project calls this."""
    if dev is None:
        dev = os.environ.get("MOBIX_DEV") == "1"
    from ._android import log_to_logcat

    log_to_logcat()   # on the phone: print() and tracebacks to logcat (python.stdout / python.stderr)
    project = _project_dir()
    if project not in sys.path:
        sys.path.insert(0, project)

    def main(page: ft.Page) -> None:
        app = MobixApp(page, dev=dev, show_errors=True)
        page.data = app
        if dev:
            from .dev import start_watcher
            reloader = start_watcher(app, project)
            close = getattr(getattr(page, "_session", None), "add_close_hook", None)
            if close is not None:   # one watcher per window: stop it when that window goes away
                close(reloader.stop)
        app.start()
        if "mobix.sync" in sys.modules and settings.SYNC_URL and app.broken is None:
            from . import sync
            stop = sync.start(app)
            close = getattr(getattr(page, "_session", None), "add_close_hook", None)
            if close is not None:
                close(stop)
        if settings.PUSH_URL and app.broken is None:
            from . import push
            push.start(app)

    mode = os.environ.get("MOBIX_VIEW", "window")
    port = int(os.environ.get("MOBIX_PORT", "0"))
    host = os.environ.get("MOBIX_HOST") or None
    assets = os.path.join(project, "assets")
    assets_dir = assets if os.path.isdir(assets) else "assets"
    if ft.RENDERER == "native":
        watch = None
        if mode == "phone":
            from ._phone import watcher
            watch = watcher(port)
        ft.run(main, port=port, host=host, assets_dir=assets_dir, phones=mode == "phone",
               prepare=None if dev else prepare, watch_phones=watch, browser=os.environ.get("MOBIX_BROWSER"),
               job=None if dev else background_job,
               size=_window_size() if dev else (460, 960))
        return
    view = ft.AppView.FLET_APP
    if mode == "web":
        view = ft.AppView.WEB_BROWSER
    elif mode == "phone":  # Wi-Fi: phones open it in the browser, this computer gets the phone window too
        os.environ["FLET_FORCE_WEB_SERVER"] = "1"   # serve over HTTP without opening a browser here
        view = ft.AppView.WEB_BROWSER
        if os.environ.get("MOBIX_WINDOW", "1") == "1":
            import threading
            threading.Thread(target=_open_window, args=(port, assets_dir), daemon=True).start()
    ft.run(main, view=view, port=port, host=host, assets_dir=assets_dir)


def _open_window(port: int, assets_dir: str) -> None:
    """Open the desktop phone window on the same server the phones use (one more session)."""
    import socket
    import time

    for _ in range(200):  # wait up to 20 s for the server
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)
    try:
        from flet_desktop import open_flet_view
        open_flet_view(f"http://127.0.0.1:{port}", os.path.abspath(assets_dir), False)
    except Exception as exc:  # no desktop client here (a server): phones still work
        log.warning("Could not open the preview window: %s", exc)
