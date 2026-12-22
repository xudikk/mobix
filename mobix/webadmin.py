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
        if isinstance(f, db.DateField):
            return _dt.date.fromisoformat(raw)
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
    if isinstance(f, db.DateField):
        return f'<input type="date"{attrs} value="{esc(value.isoformat() if hasattr(value, "isoformat") else value)}">'
    kind = "email" if "email" in f.name else "text"
    maxlength = f' maxlength="{f.max_length}"' if isinstance(f, db.CharField) else ""
    return f'<input type="{kind}"{attrs}{maxlength} value="{esc(value)}">'


CSS = """
:root{--brand:#6d4aff;--brand-2:#8b6cff;--brand-ink:#fff;--bg:#f4f5fa;--card:#fff;--ink:#1d1b26;--muted:#6e6a7c;
--line:#e7e5ef;--side:#17142a;--side-2:#221e3a;--side-ink:#cfcbe6;--side-mute:#8c86ab;--danger:#d93a3a;--ok:#14a36b;
--warn:#e59a11;--radius:16px;--shadow:0 1px 2px rgba(20,16,40,.05),0 6px 24px rgba(20,16,40,.06)}
[data-theme=dark]{--bg:#0f0d18;--card:#1a1726;--ink:#ece9f6;--muted:#a39fb8;--line:#2b2740;--side:#0b0a12;--side-2:#17142a;
--brand:#9b82ff;--brand-2:#b4a1ff;--brand-ink:#170f3a;--shadow:0 1px 2px rgba(0,0,0,.3),0 8px 28px rgba(0,0,0,.35)}
@media (prefers-color-scheme:dark){[data-theme=auto]{--bg:#0f0d18;--card:#1a1726;--ink:#ece9f6;--muted:#a39fb8;--line:#2b2740;
--side:#0b0a12;--side-2:#17142a;--brand:#9b82ff;--brand-2:#b4a1ff;--brand-ink:#170f3a;--shadow:0 1px 2px rgba(0,0,0,.3),0 8px 28px rgba(0,0,0,.35)}}
*{box-sizing:border-box}html,body{margin:0}body{font:14.5px/1.55 Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:var(--bg);color:var(--ink);-webkit-font-smoothing:antialiased}a{color:var(--brand);text-decoration:none}
svg.i{width:18px;height:18px;flex:none;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.shell{display:grid;grid-template-columns:264px 1fr;min-height:100vh}
.side{background:linear-gradient(180deg,var(--side),var(--side-2));color:var(--side-ink);padding:18px 14px;position:sticky;top:0;
height:100vh;overflow:auto}
.brand{display:flex;align-items:center;gap:10px;padding:6px 10px 18px;color:#fff;font-weight:700;font-size:16px}
.brand .mark{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,var(--brand),#c86bff);display:grid;
place-items:center;color:#fff;font-size:15px;box-shadow:0 6px 18px rgba(109,74,255,.45)}
.brand small{display:block;font-weight:500;font-size:11.5px;color:var(--side-mute)}
.nav a{display:flex;align-items:center;gap:11px;padding:9px 12px;border-radius:11px;color:var(--side-ink);font-weight:500;margin:1px 0}
.nav a:hover{background:rgba(255,255,255,.06);color:#fff}.nav a.on{background:linear-gradient(90deg,rgba(124,92,255,.35),rgba(124,92,255,.12));
color:#fff;box-shadow:inset 3px 0 0 var(--brand-2)}.nav a .n{margin-left:auto;font-size:11.5px;color:var(--side-mute);
background:rgba(255,255,255,.07);border-radius:999px;padding:1px 8px}
.nav h6{margin:18px 12px 6px;font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--side-mute);font-weight:700}
.main{min-width:0;display:flex;flex-direction:column}
.top{display:flex;align-items:center;gap:12px;padding:12px 28px;background:var(--card);border-bottom:1px solid var(--line);position:sticky;
top:0;z-index:5}
.top .crumbs{color:var(--muted);font-size:13px;display:flex;gap:6px;align-items:center;flex-wrap:wrap}.top .crumbs a{color:var(--muted)}
.top .crumbs a:hover{color:var(--brand)}.top .grow{flex:1}
.tool{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:36px;min-width:36px;padding:0 10px;border-radius:10px;
color:var(--muted);border:1px solid var(--line);background:var(--card);font:inherit;cursor:pointer}.tool:hover{color:var(--brand);border-color:var(--brand)}
.langs{display:flex;gap:4px}.langs a{font-size:12px;font-weight:600;padding:5px 9px;border-radius:8px;color:var(--muted);text-transform:uppercase}
.langs a.on{background:var(--brand);color:var(--brand-ink)}
.who{display:flex;align-items:center;gap:10px}.avatar{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font-weight:700;
color:#fff;background:linear-gradient(135deg,var(--brand),#c86bff);font-size:13px}.who .name{font-weight:600;font-size:13.5px}
.who form{margin:0}
.content{padding:26px 28px 40px;max-width:1240px;width:100%}
h1{font-size:24px;margin:0;letter-spacing:-.01em}.head{display:flex;align-items:center;gap:14px;margin-bottom:20px;flex-wrap:wrap}
.head .sub{color:var(--muted);font-size:13.5px;margin-top:2px}.head .grow{flex:1}
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px;margin-bottom:8px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:18px;box-shadow:var(--shadow);display:flex;
gap:14px;align-items:flex-start;transition:transform .15s,box-shadow .15s}.stat:hover{transform:translateY(-2px)}
.stat .ic{width:44px;height:44px;border-radius:13px;display:grid;place-items:center;color:#fff}
.stat .ic svg{width:21px;height:21px}.stat .t{font-weight:600}.stat .v{font-size:26px;font-weight:700;line-height:1.1;margin-top:2px}
.stat .v small{font-size:13px;font-weight:500;color:var(--muted);margin-left:4px}.stat .links{display:flex;gap:12px;margin-top:8px;font-size:13px}
.c0{background:linear-gradient(135deg,#6d4aff,#9b6bff)}.c1{background:linear-gradient(135deg,#0ea5e9,#38bdf8)}
.c2{background:linear-gradient(135deg,#10b981,#34d399)}.c3{background:linear-gradient(135deg,#f59e0b,#fbbf24)}
.c4{background:linear-gradient(135deg,#ef4444,#f97373)}.c5{background:linear-gradient(135deg,#ec4899,#f472b6)}
.group{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:26px 0 12px;font-weight:700}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow)}
.toolbar{display:flex;gap:10px;align-items:center;padding:14px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.search{flex:1;min-width:220px;display:flex;align-items:center;gap:8px;background:var(--bg);border:1px solid var(--line);
border-radius:11px;padding:0 12px;color:var(--muted)}.search input{border:0;background:transparent;padding:10px 0;outline:none}
.search:focus-within{border-color:var(--brand);box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 18%,transparent)}
input,select,textarea{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:11px;padding:10px 12px;
width:100%;transition:border-color .15s,box-shadow .15s}input:focus,select:focus,textarea:focus{outline:none;border-color:var(--brand);
box-shadow:0 0 0 3px color-mix(in srgb,var(--brand) 18%,transparent)}textarea.mono{font-family:ui-monospace,monospace;font-size:13px}
input[type=checkbox]{width:20px;height:20px;accent-color:var(--brand);padding:0}
.btn{display:inline-flex;align-items:center;gap:7px;border:0;border-radius:11px;padding:10px 16px;font:inherit;font-weight:600;cursor:pointer;
background:linear-gradient(135deg,var(--brand),var(--brand-2));color:var(--brand-ink);white-space:nowrap;box-shadow:0 4px 14px
color-mix(in srgb,var(--brand) 35%,transparent)}.btn:hover{filter:brightness(1.06);text-decoration:none}
.btn.ghost{background:var(--card);color:var(--ink);border:1px solid var(--line);box-shadow:none}.btn.ghost:hover{border-color:var(--brand);color:var(--brand)}
.btn.danger{background:var(--danger);color:#fff;box-shadow:none}.btn.danger-text:hover{color:var(--danger);border-color:var(--danger)}.btn.link{background:none;box-shadow:none;color:var(--muted);padding:6px}
.btn svg.i{width:16px;height:16px}
.filters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding:10px 14px;border-bottom:1px solid var(--line);font-size:13px}
.filters .lbl{color:var(--muted);font-weight:600;margin-right:2px}
.chip{border:1px solid var(--line);border-radius:999px;padding:4px 12px;color:var(--ink);font-size:13px;background:var(--card)}
.chip:hover{border-color:var(--brand);color:var(--brand)}.chip.on{background:var(--brand);color:var(--brand-ink);border-color:var(--brand)}
.tablewrap{overflow-x:auto}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:12px 16px;border-bottom:1px solid var(--line);
white-space:nowrap}th{font-size:11.5px;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.06em;background:
color-mix(in srgb,var(--card) 94%,var(--brand))}tbody tr{transition:background .12s}tbody tr:hover{background:color-mix(in srgb,var(--card) 92%,var(--brand))}
tbody tr:last-child td{border-bottom:0}td a{font-weight:600}
.yes,.no{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:600;padding:2px 9px;border-radius:999px}
.yes{background:color-mix(in srgb,var(--ok) 16%,transparent);color:var(--ok)}.no{background:color-mix(in srgb,var(--muted) 14%,transparent);color:var(--muted)}
.pages{display:flex;gap:10px;align-items:center;justify-content:space-between;padding:12px 16px;color:var(--muted);font-size:13px;border-top:1px solid var(--line)}
.pager{display:flex;gap:6px}.pager a,.pager span{min-width:34px;height:34px;display:grid;place-items:center;border-radius:9px;border:1px solid var(--line);
color:var(--ink);padding:0 8px}.pager span.on{background:var(--brand);color:var(--brand-ink);border-color:var(--brand)}
.empty{padding:50px 20px;text-align:center;color:var(--muted)}.empty svg{width:56px;height:56px;stroke:var(--line);margin-bottom:8px}
.formcard{padding:24px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:4px 20px}.grid .wide{grid-column:1/-1}
.row{margin-bottom:16px}.row label{display:block;font-weight:600;margin-bottom:6px;font-size:13.5px}.row.check label{display:flex;gap:10px;
align-items:center;font-weight:500}.req{color:var(--danger)}.err{color:var(--danger);font-size:13px;margin-top:5px}.help{color:var(--muted);font-size:12.5px;margin-top:5px}
.actions{display:flex;gap:10px;align-items:center;padding:14px 24px;border-top:1px solid var(--line);background:color-mix(in srgb,var(--card) 96%,var(--brand));
border-radius:0 0 var(--radius) var(--radius);position:sticky;bottom:0}.actions .spacer{flex:1}
.msg{display:flex;align-items:center;gap:10px;background:color-mix(in srgb,var(--ok) 12%,var(--card));border:1px solid color-mix(in srgb,var(--ok) 35%,var(--card));
border-radius:12px;padding:11px 14px;margin-bottom:16px;font-weight:500}.msg.bad{background:color-mix(in srgb,var(--danger) 10%,var(--card));
border-color:color-mix(in srgb,var(--danger) 35%,var(--card))}
.muted{color:var(--muted)}.foot{color:var(--muted);font-size:12.5px;padding:0 28px 22px}
.burger{display:none}.burger summary{list-style:none;cursor:pointer}.burger summary::-webkit-details-marker{display:none}
.login{min-height:100vh;display:grid;place-items:center;padding:20px;background:radial-gradient(1200px 600px at 10% -10%,
color-mix(in srgb,var(--brand) 30%,transparent),transparent),radial-gradient(900px 500px at 110% 110%,color-mix(in srgb,#c86bff 25%,transparent),transparent),var(--bg)}
.login .box{width:100%;max-width:400px}.login .card{padding:28px}.login .brand{color:var(--ink);justify-content:center;padding:0 0 18px;font-size:18px}
.login .brand small{color:var(--muted)}.login h1{font-size:18px;margin:0}.login .btn{width:100%;justify-content:center;padding:12px}
@media (max-width:920px){.shell{grid-template-columns:1fr}.side{display:none}.burger{display:block}
.burger[open] .side{display:block;position:fixed;inset:0 auto 0 0;width:280px;z-index:20;height:100vh}
.burger[open] summary{position:fixed;inset:0;z-index:19;width:auto;height:auto;border:0;border-radius:0;background:rgba(10,8,20,.45)}
.burger[open] summary svg{display:none}
.top{padding:10px 14px}.content{padding:18px 14px 30px}.grid{grid-template-columns:1fr}.who .name{display:none}.langs{display:none}}
"""

ICONS = {
    "dashboard": '<rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5c2 .6 3.2 2.5 3.5 5.5"/>',
    "box": '<path d="M3 7.5 12 3l9 4.5v9L12 21l-9-4.5z"/><path d="M3 7.5 12 12l9-4.5M12 12v9"/>',
    "cart": '<circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/><path d="M2.5 3.5h2.6l2.4 12h11.2l2-8.5H6.2"/>',
    "receipt": '<path d="M6 2.5h12v19l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    "note": '<path d="M5 3.5h10l4 4v13H5z"/><path d="M15 3.5v4h4M8.5 12h7M8.5 16h5"/>',
    "tag": '<path d="M3 12.5V4h8.5l9.5 9.5-8.5 8.5z"/><circle cx="7.5" cy="8.5" r="1.4"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/>',
    "check": '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="m8 12 3 3 5-6"/>',
    "contacts": '<rect x="4" y="3" width="16" height="18" rx="3"/><circle cx="12" cy="10" r="3"/><path d="M8 17c.7-2 2.2-3 4-3s3.3 1 4 3"/>',
    "folder": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H10l2 2.5h7.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 9.5h18M3 15h18M9.5 9.5V20"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4-4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "logout": '<path d="M15 4h3.5A1.5 1.5 0 0 1 20 5.5v13a1.5 1.5 0 0 1-1.5 1.5H15"/><path d="M10 16.5 14.5 12 10 7.5M14.5 12H4"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4M5.2 18.8l1.4-1.4M17.4 6.6l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "trash": '<path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
    "save": '<path d="M5 3.5h11l3.5 3.5v13.5H5z"/><path d="M8 3.5v5h7v-5M8 20.5v-6h8v6"/>',
    "star": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    "inbox": '<path d="M3 13.5 5.5 5h13l2.5 8.5V19a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 19z"/><path d="M3 13.5h5l1.5 2.5h5l1.5-2.5h5"/>',
}


def icon(name: str) -> str:
    return f'<svg class="i" viewBox="0 0 24 24" aria-hidden="true">{ICONS.get(name, ICONS["table"])}</svg>'


GUESS = (("user", "users"), ("account", "users"), ("product", "box"), ("item", "box"), ("cart", "cart"),
         ("order", "receipt"), ("invoice", "receipt"), ("note", "note"), ("post", "note"), ("article", "note"),
         ("tag", "tag"), ("categor", "folder"), ("message", "chat"), ("comment", "chat"), ("task", "check"),
         ("todo", "check"), ("contact", "contacts"), ("person", "contacts"))


def model_icon(ma) -> str:
    name = getattr(ma, "icon", None)
    if name:
        return name
    low = ma.model.__name__.lower()
    return next((ic for key, ic in GUESS if key in low), "table")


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
            if path == "/admin/theme/" and method == "GET":
                theme = (query.get("t") or ["auto"])[0]
                theme = theme if theme in ("auto", "light", "dark") else "auto"
                back = (query.get("next") or ["/admin/"])[0]
                back = back if back.startswith("/admin/") and not back.startswith("//") else "/admin/"
                return self.redirect(back, [f"mobix_admin_theme={theme}; Path=/admin; SameSite=Strict; Max-Age=31536000"])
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
    @property
    def theme(self) -> str:
        t = self.cookie("mobix_admin_theme") or "auto"
        return t if t in ("auto", "light", "dark") else "auto"

    def _sidebar(self, active: str) -> str:
        from . import admin, apps

        groups: dict[str, list[str]] = {}
        for slug, ma in sorted(admin.site.items(), key=lambda kv: kv[1].title.lower()):
            label = ma.app_label.rsplit(".", 1)[-1]
            cfg = apps.registry.get(label)
            heading = cfg.verbose_name if cfg else label.replace("_", " ").title()
            groups.setdefault(heading, []).append(
                f'<a href="/admin/{esc(slug)}/" class="{"on" if slug == active else ""}">'
                f'{icon(model_icon(ma))}<span>{esc(self.t(ma.title))}</span></a>')
        nav = [f'<a href="/admin/" class="{"on" if active == "" else ""}">{icon("dashboard")}'
               f'<span>{esc(self.t("Dashboard"))}</span></a>']
        for heading, links in sorted(groups.items(), key=lambda kv: (kv[0] == "Accounts", kv[0])):
            nav.append(f"<h6>{esc(self.t(heading))}</h6>" + "".join(links))
        initial = esc((settings.APP_NAME or "M")[:1].upper())
        return (f'<aside class="side"><div class="brand"><div class="mark">{initial}</div><div>{esc(settings.APP_NAME)}'
                f'<small>{esc(self.t("Administration"))}</small></div></div><nav class="nav">{"".join(nav)}</nav></aside>')

    def page(self, user: Any, title: str, body: str, crumbs: str = "", active: str | None = None) -> str:
        here = urllib.parse.quote(self.path)
        head = ("<!doctype html><html lang=\"" + esc(self.lang) + f"\" data-theme=\"{self.theme}\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                f"<title>{esc(title)} · {esc(settings.APP_NAME)} admin</title>"
                "<link rel=\"stylesheet\" href=\"/admin/static/admin.css\"></head><body>")
        if user is None:  # login and error pages: no sidebar
            return head + body + "</body></html>"
        langs = "".join(
            f'<a href="/admin/lang/?l={code}&next={here}" class="{"on" if code == self.lang else ""}">{code}</a>'
            for code in dict.fromkeys(["en", *settings.LANGUAGES]))
        dark = self.theme == "dark"
        theme_link = (f'<a class="tool" title="{esc(self.t("Light mode" if dark else "Dark mode"))}" '
                      f'href="/admin/theme/?t={"light" if dark else "dark"}&next={here}">{icon("sun" if dark else "moon")}</a>')
        initials = esc("".join(p[:1] for p in user.username.replace(".", " ").split()[:2]).upper() or "?")
        side = self._sidebar("" if active is None else active)
        top = (f'<header class="top"><details class="burger"><summary class="tool">{icon("menu")}</summary>{side}</details>'
               f'<div class="crumbs">{crumbs}</div><div class="grow"></div><div class="langs">{langs}</div>{theme_link}'
               f'<div class="who"><div class="avatar">{initials}</div><span class="name">{esc(user.username)}</span>'
               f'<form method="post" action="/admin/logout/">{self.hidden_csrf(user)}'
               f'<button class="tool" title="{esc(self.t("Log out"))}">{icon("logout")}</button></form></div></header>')
        foot = esc(self.t("it edits this project's development database"))
        return (head + f'<div class="shell">{side}<div class="main">{top}<main class="content">{body}</main>'
                f'<div class="foot">Mobix admin · {foot}</div></div></div></body></html>')

    def crumbs(self, *parts: tuple[str, str | None]) -> str:
        out = [f'<a href="/admin/">{icon("dashboard")}</a>']
        for text, href in parts:
            out.append("›")
            out.append(f'<a href="{esc(href)}">{esc(text)}</a>' if href else f"<span>{esc(text)}</span>")
        return "".join(out)

    def not_found(self, user: Any) -> None:
        body = (f'<div class="card empty">{icon("inbox")}<h1>{esc(self.t("Not found"))}</h1>'
                f'<p><a href="/admin/">{esc(self.t("Dashboard"))}</a></p></div>')
        self.send(HTTPStatus.NOT_FOUND, self.page(user, self.t("Not found"), body))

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
        initial = esc((settings.APP_NAME or "M")[:1].upper())
        body = (
            f'<div class="login"><div class="box"><div class="brand"><div class="mark">{initial}</div><div>'
            f'<h1>{esc(settings.APP_NAME)} admin</h1><small>{esc(self.t("Administration"))}</small></div></div>'
            '<div class="card">'
            + (f'<div class="msg bad">{esc(error)}</div>' if error else "")
            + f'<form method="post" action="/admin/login/?next={urllib.parse.quote(nxt)}">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            f'<div class="row"><label for="u">{esc(self.t("Username"))}</label>'
            f'<input id="u" name="username" autocomplete="username" required autofocus value="{esc(username)}"></div>'
            f'<div class="row"><label for="p">{esc(self.t("Password"))}</label>'
            f'<input id="p" name="password" type="password" autocomplete="current-password" required></div>'
            f'<button class="btn">{esc(self.t("Log in"))}</button>'
            f'<p class="help">{esc(self.t("Staff accounts only. Create one with: mobix createsuperuser"))}</p>'
            "</form></div></div></div>")
        self.send(HTTPStatus.OK if not error else HTTPStatus.UNAUTHORIZED, self.page(None, self.t("Log in"), body))

    def index(self, user: Any) -> None:
        from . import admin, apps

        groups: dict[str, list[str]] = {}
        ordered = sorted(admin.site.items(), key=lambda kv: kv[1].title.lower())
        for n, (slug, ma) in enumerate(ordered):
            try:
                count, note = str(ma.model.objects.count()), self.t("rows")
            except sqlite3.OperationalError:  # table not created yet: run mobix migrate
                count, note = "—", self.t("Run mobix migrate")
            label = ma.app_label.rsplit(".", 1)[-1]
            cfg = apps.registry.get(label)
            heading = cfg.verbose_name if cfg else label.replace("_", " ").title()
            groups.setdefault(heading, []).append(
                f'<div class="stat"><div class="ic c{n % 6}">{icon(model_icon(ma))}</div><div>'
                f'<div class="t"><a href="/admin/{esc(slug)}/">{esc(self.t(ma.title))}</a></div>'
                f'<div class="v">{esc(count)} <small>{esc(note)}</small></div>'
                f'<div class="links"><a href="/admin/{esc(slug)}/">{esc(self.t("Open"))}</a>'
                f'<a href="/admin/{esc(slug)}/add/">+ {esc(self.t("Add"))}</a></div></div></div>')
        sections = "".join(f'<div class="group">{esc(self.t(h))}</div><div class="stats">{"".join(cards)}</div>'
                           for h, cards in sorted(groups.items(), key=lambda kv: (kv[0] == "Accounts", kv[0])))
        body = (f'<div class="head"><div><h1>{esc(self.t("Dashboard"))}</h1><div class="sub">'
                f'{esc(self.t("Welcome, {name}", name=user.username))}</div></div></div>'
                + (sections or f'<div class="card empty">{icon("inbox")}<p>'
                   f'{esc(self.t("Nothing registered yet. Use admin.register(Model)."))}</p></div>'))
        self.send(HTTPStatus.OK, self.page(user, self.t("Dashboard"), body, self.crumbs(), active=""))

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
                value = getattr(obj, c, None) if c != "__str__" else None
                if isinstance(value, bool):
                    text = (f'<span class="yes">✓ {esc(self.t("Yes"))}</span>' if value else
                            f'<span class="no">{esc(self.t("No"))}</span>')
                else:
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
            filters.append(f'<div class="filters"><span class="lbl">{esc(self.t(label_for(f)))}</span>{chips}</div>')
        search = ""
        if ma.search_fields:
            hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in active.items())
            search = (f'<form class="search" method="get" action="/admin/{esc(ma.slug)}/">{icon("search")}{hidden}'
                      f'<input name="q" value="{esc(q)}" placeholder="{esc(self.t("Search"))}…"></form>')
        numbers: list[str] = []
        for n in range(1, pages + 1):
            if n in (1, pages) or abs(n - page_no) <= 2:
                numbers.append(f'<span class="on">{n}</span>' if n == page_no else f'<a href="{esc(link(p=n))}">{n}</a>')
            elif numbers[-1] != "<span>…</span>":
                numbers.append("<span>…</span>")
        pager = (f'<div class="pages"><span>{esc(self.t("{n} rows", n=total))}</span>'
                 f'<div class="pager">{"".join(numbers) if pages > 1 else ""}</div></div>')
        table = (f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body_rows)}</tbody></table></div>'
                 if rows else f'<div class="empty">{icon("inbox")}<p>{esc(self.t("No rows."))}</p></div>')
        notice = ""
        if "saved" in query:
            notice = f'<div class="msg">✓ {esc(self.t("Saved"))}</div>'
        elif "deleted" in query:
            notice = f'<div class="msg">✓ {esc(self.t("Deleted"))}</div>'
        add = f'<a class="btn" href="/admin/{esc(ma.slug)}/add/">{icon("plus")}{esc(self.t("Add"))}</a>'
        body = (f'<div class="head"><div><h1>{esc(self.t(ma.title))}</h1><div class="sub">'
                f'{esc(self.t("{n} rows", n=total))}</div></div><div class="grow"></div>{add}</div>{notice}'
                '<div class="card">' + (f'<div class="toolbar">{search}</div>' if search else "")
                + "".join(filters) + table + pager + "</div>")
        self.send(HTTPStatus.OK, self.page(user, self.t(ma.title), body, self.crumbs((self.t(ma.title), None)),
                                           active=ma.slug))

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
            label = esc(self.t(label_for(f))) + (' <span class="req">*</span>' if required(f) and not ro else "")
            wide = " wide" if isinstance(f, (db.TextField, db.JSONField)) else ""
            if isinstance(f, db.BooleanField):
                rows.append(f'<div class="row check"><label>{widget(f, values[f.name], self.lang, ro)} {label}</label>'
                            f"{err}</div>")
            else:
                rows.append(f'<div class="row{wide}"><label for="f_{esc(f.name)}">{label}</label>'
                            f"{widget(f, values[f.name], self.lang, ro)}{err}</div>")
        for name in ma.readonly_fields:  # auto fields shown, not edited
            f = ma.model._meta.fields.get(name)
            if f is not None and f not in fields and obj is not None:
                rows.append(f'<div class="row"><label>{esc(self.t(label_for(f)))}</label>'
                            f'<div class="muted">{esc(display(obj, name))}</div></div>')
        if is_user:
            err = f'<div class="err">{esc(errors["new_password"])}</div>' if "new_password" in errors else ""
            hint = self.t("Leave empty to keep the current password.") if obj is not None else ""
            star = "" if obj is not None else ' <span class="req">*</span>'
            rows.append(f'<div class="row"><label for="f_new_password">{esc(self.t("New password"))}{star}</label>'
                        f'<input type="password" name="new_password" id="f_new_password" autocomplete="new-password">'
                        f'<div class="help">{esc(hint)}</div>{err}</div>')
        general = f'<div class="msg bad">{esc(errors["__all__"])}</div>' if "__all__" in errors else ""
        if errors and "__all__" not in errors:
            general = f'<div class="msg bad">{esc(self.t("Please fix the errors below."))}</div>'
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if "saved" in q and data is None:
            general = f'<div class="msg">✓ {esc(self.t("Saved"))}</div>'
        delete = (f'<a class="btn ghost danger-text" href="/admin/{esc(ma.slug)}/{obj.pk}/delete/">'
                  f'{icon("trash")}{esc(self.t("Delete"))}</a>' if obj is not None else "")
        title = (self.t("Edit {name}") if obj is not None else self.t("Add {name}")).format(name=self.t(ma.title))
        action = f"/admin/{ma.slug}/{obj.pk}/" if obj is not None else f"/admin/{ma.slug}/add/"
        sub = f'<div class="sub">{esc(obj)}</div>' if obj is not None else ""
        body = (f'<div class="head"><div><h1>{esc(title)}</h1>{sub}</div></div>{general}'
                f'<form class="card" method="post" action="{esc(action)}">{self.hidden_csrf(user)}'
                f'<div class="formcard"><div class="grid">{"".join(rows)}</div></div>'
                f'<div class="actions"><button class="btn">{icon("save")}{esc(self.t("Save"))}</button>'
                f'<button class="btn ghost" name="_addanother" value="1">{esc(self.t("Save and add another"))}</button>'
                f'<span class="spacer"></span>{delete}</div></form>')
        crumbs = self.crumbs((self.t(ma.title), f"/admin/{ma.slug}/"), (str(obj) if obj else self.t("Add"), None))
        status = HTTPStatus.BAD_REQUEST if errors else HTTPStatus.OK
        self.send(status, self.page(user, title, body, crumbs, active=ma.slug))

    def delete(self, user: Any, ma: Any, obj: Any, data: dict[str, list[str]] | None) -> None:
        from .auth import User

        if ma.model is User and obj.pk == user.pk:
            msg = self.t("You can't delete the account you are signed in with.")
            return self.send(HTTPStatus.BAD_REQUEST, self.page(user, self.t("Delete"), f'<div class="msg bad">{esc(msg)}</div>',
                                                               active=ma.slug))
        if data is not None:
            obj.delete()
            return self.redirect(f"/admin/{ma.slug}/?deleted=1")
        body = (f'<div class="head"><h1>{esc(self.t("Delete this row?"))}</h1></div>'
                f'<form class="card" method="post">{self.hidden_csrf(user)}<div class="formcard">'
                f'<p><strong>{esc(obj)}</strong></p><p class="muted">{esc(self.t("This cannot be undone."))}</p></div>'
                f'<div class="actions"><button class="btn danger">{icon("trash")}{esc(self.t("Delete"))}</button>'
                f'<a class="btn ghost" href="/admin/{esc(ma.slug)}/{obj.pk}/">{esc(self.t("Cancel"))}</a></div></form>')
        crumbs = self.crumbs((self.t(ma.title), f"/admin/{ma.slug}/"), (str(obj), None))
        self.send(HTTPStatus.OK, self.page(user, self.t("Delete"), body, crumbs, active=ma.slug))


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
