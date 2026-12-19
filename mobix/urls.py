"""URL routing, the Django way.

    # mysite/urls.py
    from mobix.urls import include, path

    urlpatterns = [
        path("", include("notes.urls")),
        path("accounts/", include("mobix.auth.urls")),   # login, register, account
    ]

    # notes/urls.py
    from mobix.urls import path
    from . import views

    app_name = "notes"                        # optional namespace: reverse("notes:detail")
    urlpatterns = [
        path("", views.index, name="index"),
        path("<int:pk>/", views.detail, name="detail"),
    ]

Patterns work with or without slashes ("notes/<int:pk>/" and "/notes/<int:pk>"
are the same screen). Converters: ``<str:x>`` (default), ``<int:x>``,
``<slug:x>``, ``<path:x>``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlsplit

_CONVERTERS: dict[str, tuple[str, Callable[[str], Any]]] = {
    "str": (r"[^/]+", str),
    "int": (r"[0-9]+", int),
    "slug": (r"[-a-zA-Z0-9_]+", str),
    "path": (r".+", str),
}

_PARAM = re.compile(r"<(?:(?P<conv>\w+):)?(?P<name>\w+)>")


class NoReverseMatch(Exception):
    pass


class Resolver404(Exception):
    pass


@dataclass
class Route:
    pattern: str
    view: Callable[..., Any]
    name: str | None = None
    regex: re.Pattern[str] = field(init=False, repr=False)
    converters: dict[str, Callable[[str], Any]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.pattern.startswith("/"):
            self.pattern = "/" + self.pattern
        self.converters = {}
        parts, last = [], 0
        for m in _PARAM.finditer(self.pattern):
            parts.append(re.escape(self.pattern[last:m.start()]))
            conv = m.group("conv") or "str"
            if conv not in _CONVERTERS:
                raise ValueError(f"Unknown path converter '{conv}' in {self.pattern}")
            regex, func = _CONVERTERS[conv]
            parts.append(f"(?P<{m.group('name')}>{regex})")
            self.converters[m.group("name")] = func
            last = m.end()
        parts.append(re.escape(self.pattern[last:]))
        self.regex = re.compile("^" + "".join(parts).rstrip("/") + "/?$")

    def match(self, route: str) -> dict[str, Any] | None:
        m = self.regex.match(route)
        if not m:
            return None
        return {k: self.converters[k](v) for k, v in m.groupdict().items()}

    def build(self, **params: Any) -> str:
        missing = set(self.converters) - set(params)
        if missing:
            raise NoReverseMatch(f"Route '{self.name}' needs: {', '.join(sorted(missing))}")

        def sub(m: re.Match[str]) -> str:
            return str(params.pop(m.group("name")))

        url = _PARAM.sub(sub, self.pattern).rstrip("/") or "/"   # "notes/<int:pk>/" -> "/notes/3"
        if params:  # leftovers become the query string
            url += "?" + urlencode(params)
        return url


def path(pattern: str, view: Any, name: str | None = None) -> Any:
    """Declare one screen, or mount another urls module: ``path("shop/", include("shop.urls"))``."""
    if isinstance(view, Included):
        prefix = pattern.strip("/")
        routes = []
        for r in view.routes:
            sub = r.pattern.strip("/")
            joined = "/".join(p for p in (prefix, sub) if p)
            full = f"{view.namespace}:{r.name}" if view.namespace and r.name and ":" not in r.name else r.name
            routes.append(Route("/" + joined, r.view, full))
        return routes
    if isinstance(view, (list, tuple)):  # a plain list of routes
        return path(pattern, Included(list(_flatten(view)), None), name)
    return Route(pattern, view, name)


re_path = path


class Included(list):
    """What include() returns: routes plus the module's ``app_name`` namespace."""

    def __init__(self, routes: list[Route], namespace: str | None) -> None:
        super().__init__(routes)
        self.routes = routes
        self.namespace = namespace


def _flatten(items: Any) -> Any:
    for item in items:
        if isinstance(item, (list, tuple)):
            yield from _flatten(item)
        else:
            yield item


def include(module: Any, namespace: str | None = None) -> Included:
    """Another module's urlpatterns, Django style: ``path("shop/", include("shop.urls"))``.

    Also works spread into a list (``*include("shop.urls")``). ``"mobix.auth.urls"``
    names the screens of a built-in app.
    """
    import importlib

    if isinstance(module, str):
        try:
            mod: Any = importlib.import_module(module)
        except ModuleNotFoundError as exc:
            parent, _, attr = module.rpartition(".")
            if not parent or exc.name != module:
                raise
            mod = getattr(importlib.import_module(parent), attr, None)
            if mod is None:
                raise
    else:
        mod = module
    if isinstance(mod, (list, tuple)):
        return Included(list(_flatten(mod)), namespace)
    patterns = getattr(mod, "urlpatterns", None)
    if patterns is None:
        raise AttributeError(f"{getattr(mod, '__name__', module)} has no urlpatterns")
    return Included(list(_flatten(patterns)), namespace or getattr(mod, "app_name", None))


@dataclass
class Match:
    route: Route
    params: dict[str, Any]
    query: dict[str, str]
    url: str


class Router:
    def __init__(self, patterns: list[Any]) -> None:
        self.patterns = list(_flatten(patterns))
        names = [r.name for r in self.patterns if r.name]
        dupes = {n for n in names if names.count(n) > 1}
        if dupes:
            raise ValueError(f"Duplicate route names: {', '.join(sorted(dupes))}")

    def resolve(self, url: str) -> Match:
        parts = urlsplit(url)
        route_path = parts.path or "/"
        for r in self.patterns:
            params = r.match(route_path)
            if params is not None:
                return Match(r, params, dict(parse_qsl(parts.query)), url)
        raise Resolver404(f"No screen for '{route_path}'. Add it to urlpatterns in urls.py")

    def reverse(self, name: str, **params: Any) -> str:
        for r in self.patterns:
            if r.name == name:
                return r.build(**params)
        raise NoReverseMatch(f"No route named '{name}'")

    def to_url(self, target: str, **params: Any) -> str:
        """Accept either a route name ('note-detail') or a literal URL ('/notes/3')."""
        if target.startswith("/"):
            return target + ("?" + urlencode(params) if params else "")
        return self.reverse(target, **params)
