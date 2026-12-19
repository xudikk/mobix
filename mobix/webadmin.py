"""The Mobix admin: a small, safe website for your app's data.

    mobix runserver          # starts it next to the preview: http://127.0.0.1:8000/admin/
    mobix admin              # only the admin
    mobix admin --port 9000

It reads and writes the project's development database (``db.sqlite3``) with
the same models as the app. Every model passed to ``admin.register()`` gets a
list with search, filters and pages, and add, edit and delete forms.

Security: it listens on 127.0.0.1 only and refuses other Host headers (no DNS
rebinding); only active staff accounts can sign in, with the same scrypt
passwords and 5-tries-per-5-minutes limit as the app; the session cookie is
HttpOnly and SameSite=Strict and only a hash of it is kept; every form carries
a CSRF token; pages send a strict Content-Security-Policy (no scripts at all),
X-Frame-Options DENY and no-store. It uses only the Python standard library.
"""

from __future__ import annotations

import datetime as _dt
import html
import json
import logging
import sqlite3
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import db
from .conf import settings
from .security import token, token_hash

log = logging.getLogger("mobix.admin")

SESSION_HOURS = 12
MAX_BODY = 1_000_000
COOKIE = "mobix_admin"   # + "_<port>": cookies are shared by every port of 127.0.0.1
FK_CHOICES_LIMIT = 500

_sessions: dict[str, dict[str, Any]] = {}       # token hash -> {"user", "csrf", "expires"}
_secret = token(32)                              # signs login-form tokens; new every start
LOGIN_TOKEN_SECONDS = 2 * 3600
_sessions_lock = threading.Lock()


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def tr(lang: str, text: str, **values: Any) -> str:
    """Translate for this request only (the running app keeps its own language)."""
    from .i18n import load

    out = (load(lang).get(text) if lang != "en" else None) or text
    return out.format(**values) if values else out


def label_for(f: db.Field) -> str:
    return f.verbose_name or f.name.replace("_", " ").capitalize()


def display(obj: db.Model, name: str) -> str:
    value = getattr(obj, name, "")
    if isinstance(value, bool):
        return "✔" if value else "✘"
    if isinstance(value, _dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if value is None:
        return "—"
    text = str(value)
    return text if len(text) <= 80 else text[:77] + "…"


def editable_fields(ma: Any) -> list[db.Field]:
    meta = ma.model._meta
    names = [n for n in meta.fields if n != "id"] if ma.fields == "__all__" else list(ma.fields)
    out = []
    for n in names:
        if n in ma.exclude or n == "password":
            continue
        f = meta.get_field(n)
        if isinstance(f, db.AutoField):
            continue
        if isinstance(f, db.DateTimeField) and (f.auto_now or f.auto_now_add):
            continue
        out.append(f)
    return out


def required(f: db.Field) -> bool:
    if isinstance(f, (db.BooleanField, db.TextField)):
        return False
    return not (f.null or f.blank)


def parse_value(f: db.Field, raw: str | None, lang: str) -> Any:
    """Turn a submitted string into a field value, or raise ValueError with a message to show."""
    if isinstance(f, db.BooleanField):
        return raw is not None
    raw = (raw or "").strip() if not isinstance(f, (db.TextField, db.JSONField)) else (raw or "")
    if raw == "":
        if required(f):
            raise ValueError(tr(lang, "This field is required."))
        if isinstance(f, (db.CharField, db.TextField)) and not f.null:
            return ""
        return None
    try:
        if isinstance(f, db.ForeignKey):
            pk = int(raw)
            if not f.to.objects.filter(pk=pk).exists():
                raise ValueError
            return pk
        if isinstance(f, db.IntegerField):
            return int(raw)
        if isinstance(f, db.FloatField):
            return float(raw.replace(",", "."))
        if isinstance(f, db.DateTimeField):
            return _dt.datetime.fromisoformat(raw)
        if isinstance(f, db.JSONField):
            return json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError(tr(lang, "Enter a valid value.")) from None
    if isinstance(f, db.CharField) and len(raw) > f.max_length:
        raise ValueError(tr(lang, "At most {n} characters.", n=f.max_length))
    return raw


def widget(f: db.Field, value: Any, lang: str, readonly: bool = False) -> str:
    name = esc(f.name)
    attrs = f' name="{name}" id="f_{name}"' + (" required" if required(f) and not readonly else "") + \
        (" disabled" if readonly else "")
    if isinstance(f, db.BooleanField):
        return f'<input type="checkbox"{attrs}{" checked" if value else ""}>'
    if isinstance(f, db.ForeignKey):
        options = [] if required(f) else ['<option value="">—</option>']
        for o in f.to.objects.all()[:FK_CHOICES_LIMIT]:
            sel = " selected" if value is not None and str(o.pk) == str(value) else ""
            options.append(f'<option value="{o.pk}"{sel}>{esc(o)}</option>')
        return f"<select{attrs}>{''.join(options)}</select>"
    if isinstance(f, db.TextField):
        return f"<textarea{attrs} rows=\"6\">{esc(value)}</textarea>"
    if isinstance(f, db.JSONField):
        text = "" if value is None else (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False,
                                                                                         indent=2))
        return f'<textarea{attrs} rows="6" class="mono">{esc(text)}</textarea>'
    if isinstance(f, db.IntegerField):
        return f'<input type="number" step="1"{attrs} value="{esc(value)}">'
    if isinstance(f, db.FloatField):
        return f'<input type="number" step="any"{attrs} value="{esc(value)}">'
    if isinstance(f, db.DateTimeField):
        v = value.strftime("%Y-%m-%dT%H:%M") if isinstance(value, _dt.datetime) else (value or "")
        return f'<input type="datetime-local"{attrs} value="{esc(v)}">'
    kind = "email" if "email" in f.name else "text"
    maxlength = f' maxlength="{f.max_length}"' if isinstance(f, db.CharField) else ""
    return f'<input type="{kind}"{attrs}{maxlength} value="{esc(value)}">'


CSS = """
:root{--bg:#f6f6fb;--card:#fff;--ink:#1c1b22;--muted:#6b6878;--line:#e6e4ee;--brand:#6750a4;--brand-ink:#fff;
--danger:#b3261e;--ok:#1e6b3a;--radius:14px}
@media (prefers-color-scheme:dark){:root{--bg:#141318;--card:#1d1b22;--ink:#e7e1ea;--muted:#a29dab;--line:#2d2a33;
--brand:#cfbcff;--brand-ink:#381e72}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:var(--bg);color:var(--ink)}a{color:var(--brand);text-decoration:none}a:hover{text-decoration:underline}
header{display:flex;align-items:center;gap:16px;padding:14px 24px;background:var(--card);border-bottom:1px solid var(--line)}
header .logo{font-weight:700;font-size:18px;color:var(--ink)}header .logo span{color:var(--brand)}
header nav{margin-left:auto;display:flex;align-items:center;gap:14px;color:var(--muted);font-size:14px}
main{max-width:1100px;margin:24px auto;padding:0 20px}h1{font-size:24px;margin:0 0 16px}
.crumbs{color:var(--muted);font-size:14px;margin-bottom:8px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px}
h2.group{font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:22px 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:18px}
.card h2{font-size:16px;margin:0 0 4px}.card .n{color:var(--muted);font-size:14px}
.card .links{margin-top:10px;display:flex;gap:12px;font-size:14px}
.bar{display:flex;gap:10px;align-items:center;margin-bottom:14px;flex-wrap:wrap}
.bar form{display:flex;gap:8px;flex:1;min-width:240px}
input,select,textarea{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:9px 12px;width:100%}textarea.mono{font-family:ui-monospace,monospace;font-size:13px}
input[type=checkbox]{width:20px;height:20px;accent-color:var(--brand)}
.btn{display:inline-block;border:0;border-radius:999px;padding:9px 18px;font:inherit;font-weight:600;cursor:pointer;
background:var(--brand);color:var(--brand-ink);white-space:nowrap}.btn:hover{text-decoration:none;filter:brightness(1.05)}
.btn.ghost{background:transparent;color:var(--brand);border:1px solid var(--line)}.btn.danger{background:var(--danger);color:#fff}
.btn.link{background:none;color:var(--muted);padding:0;font-weight:400}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
overflow:hidden}th,td{text-align:left;padding:10px 14px;border-bottom:1px solid var(--line)}
th{font-size:13px;color:var(--muted);font-weight:600;background:color-mix(in srgb,var(--card) 92%,var(--brand))}
tr:last-child td{border-bottom:0}tbody tr:hover{background:color-mix(in srgb,var(--card) 94%,var(--brand))}
.filters{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;font-size:14px}
.chip{border:1px solid var(--line);border-radius:999px;padding:4px 12px;color:var(--ink)}
.chip.on{background:var(--brand);color:var(--brand-ink);border-color:var(--brand)}
.pages{display:flex;gap:10px;align-items:center;justify-content:space-between;margin-top:12px;color:var(--muted);font-size:14px}
.form{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:22px;max-width:720px}
.row{margin-bottom:16px}.row label{display:block;font-weight:600;margin-bottom:6px}.row.check label{display:flex;gap:10px;
align-items:center}.err{color:var(--danger);font-size:14px;margin-top:4px}.help{color:var(--muted);font-size:13px}
.actions{display:flex;gap:10px;align-items:center;margin-top:20px}.actions .spacer{flex:1}
.msg{background:color-mix(in srgb,var(--ok) 15%,var(--card));border:1px solid color-mix(in srgb,var(--ok) 40%,var(--card));
border-radius:12px;padding:10px 14px;margin-bottom:16px}.msg.bad{background:color-mix(in srgb,var(--danger) 12%,var(--card));
border-color:color-mix(in srgb,var(--danger) 40%,var(--card))}
.login{max-width:380px;margin:10vh auto}.login .form{max-width:none}.muted{color:var(--muted)}
footer{max-width:1100px;margin:30px auto;padding:0 20px;color:var(--muted);font-size:13px}
"""

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self' data:; form-action 'self'; "
                               "frame-ancestors 'none'; base-uri 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------


def login_token() -> str:
    """A token for the login form: a timestamp signed with this server's secret (no cookie needed)."""
    import hashlib
    import hmac

    stamp = str(int(time.time()))
    return stamp + "." + hmac.new(_secret.encode(), stamp.encode(), hashlib.sha256).hexdigest()[:32]


def login_token_ok(value: str) -> bool:
    import hashlib
    import hmac

    stamp, _, sig = (value or "").partition(".")
    if not stamp.isdigit() or time.time() - int(stamp) > LOGIN_TOKEN_SECONDS:
        return False
    good = hmac.new(_secret.encode(), stamp.encode(), hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(sig, good)


def new_session(user_id: int) -> tuple[str, str]:
    raw = token()
    csrf = token(16)
    with _sessions_lock:
        now = time.time()
        for k in [k for k, s in _sessions.items() if s["expires"] < now]:
            del _sessions[k]
        _sessions[token_hash(raw)] = {"user": user_id, "csrf": csrf, "expires": now + SESSION_HOURS * 3600}
    return raw, csrf


def get_session(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    with _sessions_lock:
        s = _sessions.get(token_hash(raw))
        if s is None or s["expires"] < time.time():
            return None
        s["expires"] = time.time() + SESSION_HOURS * 3600   # sliding expiry
        return s


def end_session(raw: str | None) -> None:
    if raw:
        with _sessions_lock:
            _sessions.pop(token_hash(raw), None)


# --------------------------------------------------------------------------
# The request handler
# --------------------------------------------------------------------------


class AdminHandler(BaseHTTPRequestHandler):
    server_version = "MobixAdmin"
    sys_version = ""
    allowed_hosts: set[str] = set()

    # ---- plumbing ---------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # quiet; errors still go to the log
        log.debug("%s %s", self.address_string(), fmt % args)

    def cookie(self, name: str) -> str | None:
        """Read one cookie. Browsers share cookies between all ports of 127.0.0.1, so
        other local apps' cookies arrive here too; http.cookies gives up on the whole
        header at the first one it doesn't like, so this parser skips bad ones instead."""
        for part in (self.headers.get("Cookie") or "").split(";"):
            key, sep, value = part.strip().partition("=")
            if sep and key == name:
                return value.strip().strip('"')
        return None

    @property
    def lang(self) -> str:
        wanted = self.cookie("mobix_admin_lang") or str(settings.LANGUAGE)
        return wanted if wanted in list(settings.LANGUAGES) + ["en"] else "en"

    def t(self, text: str, **values: Any) -> str:
        return tr(self.lang, text, **values)

    def send(self, status: int, body: str | bytes, content_type: str = "text/html; charset=utf-8",
             headers: dict[str, str] | None = None, cookies: list[str] | None = None) -> None:
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for k, v in {**SECURITY_HEADERS, **(headers or {})}.items():
            self.send_header(k, v)
        for c in cookies or []:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def redirect(self, location: str, cookies: list[str] | None = None) -> None:
        self.send(HTTPStatus.SEE_OTHER, b"", headers={"Location": location}, cookies=cookies)

    def host_ok(self) -> bool:
        return (self.headers.get("Host") or "").lower() in self.allowed_hosts

    def origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:  # old browsers and same-origin GETs; the CSRF token still has to match
            return True
        return urllib.parse.urlsplit(origin).netloc.lower() in self.allowed_hosts

    def form(self) -> dict[str, list[str]] | None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return None
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        return urllib.parse.parse_qs(body, keep_blank_values=True, max_num_fields=500)

    @property
    def cookie_name(self) -> str:
        return f"{COOKIE}_{self.server.server_address[1]}"

    def user(self) -> Any:
        s = get_session(self.cookie(self.cookie_name))
        if not s:
            return None
        from .auth import User

        u = User.objects.filter(pk=s["user"]).first()
        if u is None or not u.is_active or not u.is_staff:
            return None
        u._admin_csrf = s["csrf"]
        return u

    # ---- entry points -----------------------------------------------------
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        self.handle_request("GET")

    def do_POST(self) -> None:
        self.handle_request("POST")

    def handle_request(self, method: str) -> None:
        if not self.host_ok():
            self.send(HTTPStatus.BAD_REQUEST, "Bad Host header", "text/plain; charset=utf-8")
            return
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        query = urllib.parse.parse_qs(url.query)
        try:
            if path in ("/", "/admin"):
                return self.redirect("/admin/")
            if path == "/admin/static/admin.css":
                return self.send(HTTPStatus.OK, CSS, "text/css; charset=utf-8",
                                 headers={"Cache-Control": "max-age=3600"})
            if path == "/admin/lang/" and method == "GET":
                lang = (query.get("l") or ["en"])[0]
                if lang not in list(settings.LANGUAGES) + ["en"]:
                    lang = "en"
                back = (query.get("next") or ["/admin/"])[0]
                back = back if back.startswith("/admin/") and not back.startswith("//") else "/admin/"
                return self.redirect(back, [f"mobix_admin_lang={lang}; Path=/admin; SameSite=Strict; Max-Age=31536000"])
            if path == "/admin/login/":
                return self.login(method)
            user = self.user()
            if user is None:
                return self.redirect("/admin/login/?next=" + urllib.parse.quote(path))
            data = None
            if method == "POST":
                data = self.form()
                if data is None:
                    return self.send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Too large", "text/plain")
                if not self.origin_ok() or (data.get("csrf") or [""])[0] != user._admin_csrf:
                    return self.send(HTTPStatus.FORBIDDEN, self.page(user, self.t("Forbidden"),
                                     f"<p>{esc(self.t('The form expired. Go back, reload the page and try again.'))}</p>"))
            if path == "/admin/logout/" and method == "POST":
                end_session(self.cookie(self.cookie_name))
                return self.redirect("/admin/login/", [f"{self.cookie_name}=; Path=/admin; Max-Age=0; HttpOnly; SameSite=Lax"])
            if path == "/admin/":
                return self.index(user)
            parts = [p for p in path[len("/admin/"):].split("/") if p]
            from . import admin

            if not parts or parts[0] not in admin.site:
                return self.not_found(user)
            ma = admin.site[parts[0]]
            if len(parts) == 1:
                return self.changelist(user, ma, query)
            if parts[1] == "add" and len(parts) == 2:
                return self.change(user, ma, None, data)
            if not parts[1].isdigit():
                return self.not_found(user)
            obj = ma.model.objects.filter(pk=int(parts[1])).first()
            if obj is None:
                return self.not_found(user)
            if len(parts) == 2:
                return self.change(user, ma, obj, data)
            if len(parts) == 3 and parts[2] == "delete":
                return self.delete(user, ma, obj, data)
            return self.not_found(user)
        except Exception:  # never show a traceback to the browser
            log.exception("Admin error on %s", path)
            self.send(HTTPStatus.INTERNAL_SERVER_ERROR,
                      self.page(None, "Error", f"<p>{esc(self.t('Something went wrong.'))}</p>"))

    # ---- layout -----------------------------------------------------------
    def page(self, user: Any, title: str, body: str, crumbs: str = "") -> str:
        here = urllib.parse.quote(self.path)
        langs = " ".join(
            f'<a href="/admin/lang/?l={code}&next={here}" class="chip{" on" if code == self.lang else ""}">{code}</a>'
            for code in dict.fromkeys(["en", *settings.LANGUAGES]))
        nav = ""
        if user is not None:
            nav = (f'<span>{esc(user.username)}</span>'
                   f'<form method="post" action="/admin/logout/"><input type="hidden" name="csrf" '
                   f'value="{esc(user._admin_csrf)}"><button class="btn link">{esc(self.t("Log out"))}</button></form>')
        return (
            "<!doctype html><html lang=\"" + esc(self.lang) + "\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{esc(title)} · {esc(settings.APP_NAME)} admin</title>"
            "<link rel=\"stylesheet\" href=\"/admin/static/admin.css\"></head><body>"
            f"<header><a class=\"logo\" href=\"/admin/\">{esc(settings.APP_NAME)} <span>admin</span></a>"
            f"<nav>{langs}{nav}</nav></header><main>"
            + (f'<div class="crumbs">{crumbs}</div>' if crumbs else "")
            + body + "</main><footer>Mobix admin · it edits this project's development database</footer>"
            "</body></html>")

    def not_found(self, user: Any) -> None:
        self.send(HTTPStatus.NOT_FOUND, self.page(user, self.t("Not found"),
                                                  f"<h1>{esc(self.t('Not found'))}</h1>"))

    def hidden_csrf(self, user: Any) -> str:
        return f'<input type="hidden" name="csrf" value="{esc(user._admin_csrf)}">'

    # ---- pages ------------------------------------------------------------
    def login(self, method: str) -> None:
        from .auth import LoginError, authenticate

        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        nxt = (query.get("next") or ["/admin/"])[0]
        nxt = nxt if nxt.startswith("/admin/") and not nxt.startswith("//") else "/admin/"
        error = ""
        username = ""
        if method == "POST":
            data = self.form() or {}
            username = (data.get("username") or [""])[0][:150]
            password = (data.get("password") or [""])[0]
            if not self.origin_ok() or not login_token_ok((data.get("csrf") or [""])[0]):
                error = self.t("The form expired. Go back, reload the page and try again.")
            else:
                try:
                    user = authenticate(username, password)
                    if not user.is_staff:
                        raise LoginError(self.t("This account can't open the admin."))
                except LoginError as exc:
                    error = str(exc)
                else:
                    user.last_login = _dt.datetime.now().replace(microsecond=0)
                    user.save()
                    raw, _ = new_session(user.pk)
                    return self.redirect(nxt, [
                        f"{self.cookie_name}={raw}; Path=/admin; HttpOnly; SameSite=Lax; Max-Age={SESSION_HOURS * 3600}"])
        csrf = login_token()
        body = (
            '<div class="login"><h1>' + esc(settings.APP_NAME) + " admin</h1>"
            + (f'<div class="msg bad">{esc(error)}</div>' if error else "")
            + f'<form class="form" method="post" action="/admin/login/?next={urllib.parse.quote(nxt)}">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            f'<div class="row"><label for="u">{esc(self.t("Username"))}</label>'
            f'<input id="u" name="username" autocomplete="username" required autofocus value="{esc(username)}"></div>'
            f'<div class="row"><label for="p">{esc(self.t("Password"))}</label>'
            f'<input id="p" name="password" type="password" autocomplete="current-password" required></div>'
            f'<div class="actions"><button class="btn">{esc(self.t("Log in"))}</button></div>'
            f'<p class="help">{esc(self.t("Staff accounts only. Create one with: mobix createsuperuser"))}</p>'
            "</form></div>")
        self.send(HTTPStatus.OK if not error else HTTPStatus.UNAUTHORIZED, self.page(None, self.t("Log in"), body))

    def index(self, user: Any) -> None:
        from . import admin, apps

        groups: dict[str, list[str]] = {}
        for slug, ma in sorted(admin.site.items(), key=lambda kv: kv[1].title.lower()):
            try:
                count = self.t("{n} rows", n=ma.model.objects.count())
            except sqlite3.OperationalError:  # table not created yet: run mobix migrate
                count = self.t("Run mobix migrate")
            label = ma.app_label.rsplit(".", 1)[-1]
            cfg = apps.registry.get(label)
            heading = cfg.verbose_name if cfg else label.replace("_", " ").title()
            groups.setdefault(heading, []).append(
                f'<div class="card"><h2><a href="/admin/{esc(slug)}/">{esc(self.t(ma.title))}</a></h2>'
                f'<div class="n">{esc(count)}</div>'
                f'<div class="links"><a href="/admin/{esc(slug)}/">{esc(self.t("Open"))}</a>'
                f'<a href="/admin/{esc(slug)}/add/">+ {esc(self.t("Add"))}</a></div></div>')
        sections = "".join(f'<h2 class="group">{esc(self.t(h))}</h2><div class="cards">{"".join(cards)}</div>'
                           for h, cards in sorted(groups.items(), key=lambda kv: (kv[0] == "Accounts", kv[0])))
        body = f"<h1>{esc(self.t('Admin'))}</h1>" + (sections or
            f'<p class="muted">{esc(self.t("Nothing registered yet. Use admin.register(Model)."))}</p>')
        self.send(HTTPStatus.OK, self.page(user, self.t("Admin"), body))

    def changelist(self, user: Any, ma: Any, query: dict[str, list[str]]) -> None:
        meta = ma.model._meta
        q = (query.get("q") or [""])[0].strip()[:200]
        qs = ma.model.objects.all()
        if ma.ordering:
            qs = qs.order_by(*ma.ordering)
        active: dict[str, str] = {}
        for name in ma.list_filter:
            value = (query.get(name) or [""])[0]
            if value == "":
                continue
            f = meta.get_field(name)
            if isinstance(f, db.BooleanField):
                qs = qs.filter(**{name: value == "1"})
                active[name] = value
            elif isinstance(f, db.ForeignKey) and value.isdigit():
                qs = qs.filter(**{f.column: int(value)})
                active[name] = value
        ids: list[int] | None = None
        if q and ma.search_fields:
            found: set[int] = set()
            for name in ma.search_fields:
                found.update(qs.filter(**{f"{name}__icontains": q}).values_list("id", flat=True))
            ids = sorted(found)
            qs = qs.filter(id__in=ids) if ids else qs.filter(id=-1)
        total = qs.count()
        per = max(1, int(ma.list_per_page))
        pages = max(1, (total + per - 1) // per)
        try:
            page_no = min(max(1, int((query.get("p") or ["1"])[0])), pages)
        except ValueError:
            page_no = 1
        rows = list(qs[(page_no - 1) * per: page_no * per])
        columns = ma.list_display or ["__str__"]
        head = "".join(f"<th>{esc(self.t(label_for(meta.get_field(c))) if c != '__str__' else self.t(ma.title))}</th>"
                       for c in columns)
        body_rows = []
        for obj in rows:
            cells = []
            for i, c in enumerate(columns):
                text = esc(obj) if c == "__str__" else esc(display(obj, c))
                cells.append(f'<td><a href="/admin/{esc(ma.slug)}/{obj.pk}/">{text}</a></td>' if i == 0 else
                             f"<td>{text}</td>")
            body_rows.append(f"<tr>{''.join(cells)}</tr>")

        def link(**changes: Any) -> str:
            params = {"q": q, "p": page_no, **active}
            params.update(changes)
            clean = {k: v for k, v in params.items() if v not in ("", None) and not (k == "p" and v == 1)}
            return f"/admin/{ma.slug}/" + ("?" + urllib.parse.urlencode(clean) if clean else "")

        filters = []
        for name in ma.list_filter:
            f = meta.get_field(name)
            opts: list[tuple[str, str]] = [("", self.t("All"))]
            if isinstance(f, db.BooleanField):
                opts += [("1", self.t("Yes")), ("0", self.t("No"))]
            elif isinstance(f, db.ForeignKey):
                opts += [(str(o.pk), str(o)) for o in f.to.objects.all()[:30]]
            chips = "".join(f'<a class="chip{" on" if active.get(name, "") == v else ""}" '
                            f'href="{esc(link(**{name: v}, p=1))}">{esc(text)}</a>' for v, text in opts)
            filters.append(f'<div class="filters"><span class="muted">{esc(self.t(label_for(f)))}:</span>{chips}</div>')
        search = ""
        if ma.search_fields:
            hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in active.items())
            search = (f'<form method="get" action="/admin/{esc(ma.slug)}/">{hidden}'
                      f'<input name="q" value="{esc(q)}" placeholder="{esc(self.t("Search"))}">'
                      f'<button class="btn ghost">{esc(self.t("Search"))}</button></form>')
        pager = (f'<div class="pages"><span>{esc(self.t("{n} rows", n=total))}</span><span>'
                 + (f'<a href="{esc(link(p=page_no - 1))}">← </a>' if page_no > 1 else "")
                 + f" {page_no} / {pages} "
                 + (f'<a href="{esc(link(p=page_no + 1))}"> →</a>' if page_no < pages else "")
                 + "</span></div>")
        table = (f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>" if rows else
                 f'<p class="muted">{esc(self.t("No rows."))}</p>')
        notice = ""
        if "saved" in query:
            notice = f'<div class="msg">{esc(self.t("Saved"))}</div>'
        elif "deleted" in query:
            notice = f'<div class="msg">{esc(self.t("Deleted"))}</div>'
        body = (f"<h1>{esc(self.t(ma.title))}</h1>{notice}"
                f'<div class="bar">{search}<a class="btn" href="/admin/{esc(ma.slug)}/add/">+ {esc(self.t("Add"))}</a></div>'
                + "".join(filters) + table + pager)
        crumbs = f'<a href="/admin/">{esc(self.t("Admin"))}</a> › {esc(self.t(ma.title))}'
        self.send(HTTPStatus.OK, self.page(user, self.t(ma.title), body, crumbs))

    def change(self, user: Any, ma: Any, obj: Any, data: dict[str, list[str]] | None) -> None:
        from .auth import User

        fields = editable_fields(ma)
        is_user = ma.model is User
        errors: dict[str, str] = {}
        values: dict[str, Any] = {}
        for f in fields:
            values[f.name] = obj.__dict__.get(f.column) if obj is not None else f.get_default()
        if data is not None:
            for f in fields:
                if f.name in ma.readonly_fields:
                    continue
                raw = (data.get(f.name) or [None])[0]
                try:
                    values[f.name] = parse_value(f, raw, self.lang)
                except ValueError as exc:
                    values[f.name] = raw
                    errors[f.name] = str(exc)
            new_password = (data.get("new_password") or [""])[0] if is_user else ""
            if is_user and (new_password or obj is None):
                from .security import validate_password

                problems = validate_password(new_password, str(values.get("username", "")))
                if problems:
                    errors["new_password"] = " ".join(self.t(p) for p in problems)
            if not errors:
                target = obj or ma.model()
                for f in fields:
                    if f.name not in ma.readonly_fields:
                        setattr(target, f.column if isinstance(f, db.ForeignKey) else f.name, values[f.name])
                if is_user and new_password:
                    target.set_password(new_password)
                try:
                    target.save()
                except sqlite3.IntegrityError as exc:
                    msg = str(exc)
                    if "UNIQUE" in msg:
                        col = msg.rsplit(".", 1)[-1]
                        errors[col if col in values else "__all__"] = self.t("This value is already used.")
                    else:
                        errors["__all__"] = self.t("Could not save: {error}", error=msg)
                except ValueError as exc:
                    errors["__all__"] = str(exc)
                else:
                    if "_addanother" in data:
                        return self.redirect(f"/admin/{ma.slug}/add/?saved=1")
                    return self.redirect(f"/admin/{ma.slug}/?saved={target.pk}")
        rows = []
        for f in fields:
            ro = f.name in ma.readonly_fields
            err = f'<div class="err">{esc(errors[f.name])}</div>' if f.name in errors else ""
            label = esc(self.t(label_for(f))) + (" *" if required(f) and not ro else "")
            if isinstance(f, db.BooleanField):
                rows.append(f'<div class="row check"><label>{widget(f, values[f.name], self.lang, ro)} {label}</label>'
                            f"{err}</div>")
            else:
                rows.append(f'<div class="row"><label for="f_{esc(f.name)}">{label}</label>'
                            f"{widget(f, values[f.name], self.lang, ro)}{err}</div>")
        for name in ma.readonly_fields:  # auto fields shown, not edited
            f = ma.model._meta.fields.get(name)
            if f is not None and f not in fields and obj is not None:
                rows.append(f'<div class="row"><label>{esc(self.t(label_for(f)))}</label>'
                            f'<div class="muted">{esc(display(obj, name))}</div></div>')
        if is_user:
            err = f'<div class="err">{esc(errors["new_password"])}</div>' if "new_password" in errors else ""
            hint = self.t("Leave empty to keep the current password.") if obj is not None else ""
            rows.append(f'<div class="row"><label for="f_new_password">{esc(self.t("New password"))}'
                        f'{"" if obj is not None else " *"}</label>'
                        f'<input type="password" name="new_password" id="f_new_password" autocomplete="new-password">'
                        f'<div class="help">{esc(hint)}</div>{err}</div>')
        general = f'<div class="msg bad">{esc(errors["__all__"])}</div>' if "__all__" in errors else ""
        if errors and "__all__" not in errors:
            general = f'<div class="msg bad">{esc(self.t("Please fix the errors below."))}</div>'
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if "saved" in q and data is None:
            general = f'<div class="msg">{esc(self.t("Saved"))}</div>'
        delete = (f'<a class="btn ghost" href="/admin/{esc(ma.slug)}/{obj.pk}/delete/">{esc(self.t("Delete"))}</a>'
                  if obj is not None else "")
        title = (self.t("Edit {name}") if obj is not None else self.t("Add {name}")).format(name=self.t(ma.title))
        action = f"/admin/{ma.slug}/{obj.pk}/" if obj is not None else f"/admin/{ma.slug}/add/"
        body = (f"<h1>{esc(title)}</h1>{general}"
                f'<form class="form" method="post" action="{esc(action)}">{self.hidden_csrf(user)}{"".join(rows)}'
                f'<div class="actions"><button class="btn">{esc(self.t("Save"))}</button>'
                f'<button class="btn ghost" name="_addanother" value="1">{esc(self.t("Save and add another"))}</button>'
                f'<span class="spacer"></span>{delete}</div></form>')
        crumbs = (f'<a href="/admin/">{esc(self.t("Admin"))}</a> › '
                  f'<a href="/admin/{esc(ma.slug)}/">{esc(self.t(ma.title))}</a> › {esc(obj if obj else self.t("Add"))}')
        status = HTTPStatus.BAD_REQUEST if errors else HTTPStatus.OK
        self.send(status, self.page(user, title, body, crumbs))

    def delete(self, user: Any, ma: Any, obj: Any, data: dict[str, list[str]] | None) -> None:
        from .auth import User

        if ma.model is User and obj.pk == user.pk:
            msg = self.t("You can't delete the account you are signed in with.")
            return self.send(HTTPStatus.BAD_REQUEST, self.page(user, self.t("Delete"), f'<div class="msg bad">{esc(msg)}</div>'))
        if data is not None:
            obj.delete()
            return self.redirect(f"/admin/{ma.slug}/?deleted=1")
        body = (f"<h1>{esc(self.t('Delete this row?'))}</h1>"
                f'<form class="form" method="post">{self.hidden_csrf(user)}<p><strong>{esc(obj)}</strong></p>'
                f'<p class="muted">{esc(self.t("This cannot be undone."))}</p>'
                f'<div class="actions"><button class="btn danger">{esc(self.t("Delete"))}</button>'
                f'<a class="btn ghost" href="/admin/{esc(ma.slug)}/{obj.pk}/">{esc(self.t("Cancel"))}</a></div></form>')
        crumbs = (f'<a href="/admin/">{esc(self.t("Admin"))}</a> › '
                  f'<a href="/admin/{esc(ma.slug)}/">{esc(self.t(ma.title))}</a> › {esc(obj)}')
        self.send(HTTPStatus.OK, self.page(user, self.t("Delete"), body, crumbs))


# --------------------------------------------------------------------------
# Starting it
# --------------------------------------------------------------------------


def make_server(port: int = 8000, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    handler = type("Handler", (AdminHandler,), {})
    server = ThreadingHTTPServer((host, port), handler)
    real_port = server.server_address[1]
    names = {"127.0.0.1", "localhost", "[::1]"}
    handler.allowed_hosts = {f"{n}:{real_port}" for n in names} | ({n for n in names} if real_port == 80 else set())
    server.daemon_threads = True
    return server


def _bind(port: int) -> ThreadingHTTPServer:
    """Bind to ``port``, or the next free one (like a second runserver in Django needs a port)."""
    last: OSError | None = None
    for p in range(port, port + 20):
        try:
            return make_server(p)
        except OSError as exc:
            last = exc
    raise OSError(f"no free port from {port} to {port + 19}") from last


def start_in_background(port: int = 8000) -> str | None:
    """Start the admin in a thread (used by `mobix runserver`). Returns its address."""
    try:
        server = _bind(port)
    except OSError as exc:
        print(f"  ! Admin not started: {exc}. Use --admin-port.")
        return None
    threading.Thread(target=server.serve_forever, name="mobix-admin", daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/admin/"


def serve(port: int = 8000) -> None:
    server = _bind(port)
    print(f"  Admin: http://127.0.0.1:{server.server_address[1]}/admin/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    finally:
        server.server_close()
