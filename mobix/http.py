"""A small HTTP/JSON client for talking to your API (standard library only).

    from mobix import http

    api = http.Client("https://api.example.com", headers={"Authorization": f"Bearer {token}"})
    todos = api.get("/todos", params={"done": "false"}).json()
    api.post("/todos", json={"title": "New"}).raise_for_status()

Network calls block, so run them off the UI thread from a view:

    request.background(lambda: api.get("/todos").json(), then=show_todos)

HTTPS certificates are checked (with certifi's bundle when available, which
Mobix adds to every APK). Plain http:// is refused unless you pass
``allow_http=True``.
"""

from __future__ import annotations

import json as _json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

DEFAULT_TIMEOUT = 15.0


class HTTPError(Exception):
    def __init__(self, response: "Response") -> None:
        super().__init__(f"HTTP {response.status} for {response.url}")
        self.response = response


class NetworkError(Exception):
    """No connection, DNS failure, timeout or TLS problem."""


@dataclass
class Response:
    status: int
    url: str
    headers: dict[str, str]
    content: bytes = field(repr=False)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return _json.loads(self.content or b"null")

    def raise_for_status(self) -> "Response":
        if not self.ok:
            raise HTTPError(self)
        return self


def _ssl_context() -> ssl.SSLContext:
    from ._tls import context

    return context()


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but never carry a token to another server or fall back from https to http."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if old.scheme == "https" and new.scheme != "https":
            raise urllib.error.URLError(f"Refusing a redirect from https to {new.scheme}")
        out = super().redirect_request(req, fp, code, msg, headers, newurl)
        if out is not None and (old.scheme, old.netloc) != (new.scheme, new.netloc):
            for name in list(out.headers):
                if name.lower() in ("authorization", "cookie", "x-api-key"):
                    del out.headers[name]
        return out


class Client:
    def __init__(self, base_url: str = "", headers: dict[str, str] | None = None,
                 timeout: float = DEFAULT_TIMEOUT, allow_http: bool = False) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Accept": "application/json", "User-Agent": "mobix", **(headers or {})}
        self.timeout = timeout
        self.allow_http = allow_http
        self._ssl = _ssl_context()
        self._opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=self._ssl), _Redirects())

    def url(self, path: str, params: dict[str, Any] | None = None) -> str:
        full = path if path.startswith(("http://", "https://")) else f"{self.base_url}/{path.lstrip('/')}"
        if params:
            full += ("&" if "?" in full else "?") + urllib.parse.urlencode(params, doseq=True)
        return full

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json: Any = None,
                data: bytes | dict[str, Any] | None = None, headers: dict[str, str] | None = None,
                timeout: float | None = None) -> Response:
        url = self.url(path, params)
        scheme = urllib.parse.urlsplit(url).scheme
        if scheme not in ("https", "http") or (scheme == "http" and not self.allow_http):
            raise NetworkError(f"Refusing {scheme or 'relative'} URL {url!r}: use https (or allow_http=True)")
        hdrs = {**self.headers, **(headers or {})}
        body: bytes | None = None
        if json is not None:
            body = _json.dumps(json, ensure_ascii=False).encode()
            hdrs["Content-Type"] = "application/json"
        elif isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        elif data is not None:
            body = data
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method.upper())
        try:
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                return Response(resp.status, resp.geturl(), dict(resp.headers), resp.read())
        except urllib.error.HTTPError as exc:
            return Response(exc.code, url, dict(exc.headers or {}), exc.read() or b"")
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError) as exc:
            raise NetworkError(str(getattr(exc, "reason", exc))) from exc

    def get(self, path: str, **kw: Any) -> Response:
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw: Any) -> Response:
        return self.request("POST", path, **kw)

    def put(self, path: str, **kw: Any) -> Response:
        return self.request("PUT", path, **kw)

    def patch(self, path: str, **kw: Any) -> Response:
        return self.request("PATCH", path, **kw)

    def delete(self, path: str, **kw: Any) -> Response:
        return self.request("DELETE", path, **kw)


_default = None


def get(url: str, **kw: Any) -> Response:
    global _default
    _default = _default or Client()
    return _default.get(url, **kw)


def post(url: str, **kw: Any) -> Response:
    global _default
    _default = _default or Client()
    return _default.post(url, **kw)
