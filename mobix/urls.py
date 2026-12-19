"""URL routing, the Django way.

    # urls.py
    from mobix import path
    from . import views   # or: import views

    urlpatterns = [
        path("/", views.home, name="home"),
        path("/notes/<int:pk>", views.note_detail, name="note-detail"),
    ]

Converters: ``<str:x>`` (default), ``<int:x>``, ``<slug:x>``, ``<path:x>``.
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

        url = _PARAM.sub(sub, self.pattern)
        if params:  # leftovers become the query string
            url += "?" + urlencode(params)
        return url


def path(pattern: str, view: Callable[..., Any], name: str | None = None) -> Route:
    """Declare one screen of the app."""
    return Route(pattern, view, name)


def include(module: Any) -> list[Route]:
    """Another module's urlpatterns, Django style: ``*include("shop.urls")``."""
    import importlib

    mod = importlib.import_module(module) if isinstance(module, str) else module
    patterns = getattr(mod, "urlpatterns", None)
    if patterns is None:
        raise AttributeError(f"{getattr(mod, '__name__', module)} has no urlpatterns")
    return list(patterns)


@dataclass
class Match:
    route: Route
    params: dict[str, Any]
    query: dict[str, str]
    url: str


class Router:
    def __init__(self, patterns: list[Route]) -> None:
        self.patterns = list(patterns)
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
