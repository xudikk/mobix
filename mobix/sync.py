"""Models that stay in step with a server, and work without internet.

    # settings.py
    SYNC_URL = "https://example.com/api/"

    # notes/models.py
    from mobix import db, sync

    @sync.register("notes/")                 # https://example.com/api/notes/
    class Note(db.Model):
        title = db.CharField(max_length=200)

    sync.login(token)                        # once, after your server gave the person a token

Nothing else changes in the app: views read and write the models as always, from the phone's own
database. What was added, edited or deleted is sent when there is a connection, and what others changed
comes back. A plain Django REST Framework ``ModelViewSet`` is enough on the server, or anything that
speaks the same: GET a list, POST, PATCH ``notes/5/`` and DELETE ``notes/5/`` with JSON.

Two people change the same record: only the fields each one touched are sent, so both edits stay. For the
same field the one that arrives last wins.

``SYNC_BACKGROUND = True`` in the settings goes on while the app is closed: Android starts the app's Python
for a moment when there is a connection (SyncJob.kt), and tries again later when the server can't be reached.

SQLite triggers write down every change, so ``save()``, ``update()``, ``bulk_create()``, deletes that
cascade and raw SQL all count.
"""

from __future__ import annotations

import datetime as _dt
import logging
import threading
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

from . import db, http, storage
from .conf import settings
from .i18n import gettext

log = logging.getLogger("mobix")

__all__ = ["register", "login", "logout", "run", "now", "status", "background", "Result", "Status"]

CHANGES, MAP, STATE = "mobix_sync_changes", "mobix_sync_map", "mobix_sync_state"
NEW, GONE = "+", "-"
_TOKEN = "mobix.sync.token"
_run_lock = threading.Lock()


@dataclass
class Synced:
    model: Any
    endpoint: str
    names: dict[str, str]                 # field -> its name on the server
    id: str = "id"
    uid: str | None = None
    since: str | None = None
    updated: str = "updated"
    deleted: str = "deleted"
    readonly: bool = False
    params: dict[str, Any] = field(default_factory=dict)
    existing: bool = True

    @property
    def table(self) -> str:
        return self.model._meta.table

    @property
    def columns(self) -> list[str]:
        return [self.model._meta.fields[n].column for n in self.names]


registry: dict[str, Synced] = {}


def register(endpoint: str, *, fields: list[str] | None = None, exclude: list[str] | tuple = (),
             rename: dict[str, str] | None = None, id: str = "id", uid: str | None = None, since: str | None = None,
             updated: str = "updated", deleted: str = "deleted", readonly: bool = False,
             params: dict[str, Any] | None = None, existing: bool = True) -> Callable[[Any], Any]:
    """Keep a model in step with ``SYNC_URL + endpoint``.

    ``fields`` / ``exclude``: which fields travel (all by default). ``rename={"title": "name"}``: another name on the
    server. ``id``: the server's key in each record. ``readonly=True``: only receive.
    ``uid="uid"``: a field of the server's model that keeps this phone's own id of a record, so a record is never
    made twice when the answer got lost. ``since="updated_after"``: ask only for what changed since the last time,
    with that query parameter; the records then carry ``updated`` (a time) and ``deleted`` (true for deleted ones).
    ``existing=False``: rows made before the model was registered stay on the phone.
    """
    def wrap(model: Any) -> Any:
        known = [n for n in model._meta.fields if n != "id"]
        for n in [*(fields or []), *exclude, *(rename or {})]:
            if n not in known:
                raise ValueError(f"sync.register: {model.__name__} has no field {n!r}")
        names = {n: (rename or {}).get(n, n) for n in (fields or known) if n not in exclude}
        registry[model._meta.table] = Synced(model, endpoint, names, id, uid, since, updated, deleted, readonly,
                                             dict(params or {}), existing)
        return model
    return wrap


# --------------------------------------------------------------------------
# Writing changes down
# --------------------------------------------------------------------------

def _models() -> list[Synced]:
    """The registered models, those others point to first."""
    left = {t: s for t, s in registry.items() if db.registry.get(t) is s.model}      # not from before a hot reload
    out: list[Synced] = []
    while left:
        ready = [t for t, s in left.items() if not any(
            isinstance(f, db.ForeignKey) and f.to._meta.table in left and f.to._meta.table != t
            for f in s.model._meta.fields.values())] or list(left)[:1]       # a circle: any order
        for t in ready:
            out.append(left.pop(t))
    return out


def setup() -> None:
    """Make sync's tables and triggers. Called at start, after the migrations."""
    models = _models()
    if not models:
        return
    ex = db.connection.execute
    with db.atomic():
        ex(f"CREATE TABLE IF NOT EXISTS {CHANGES} (seq INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT NOT NULL, "
           "local_id INTEGER NOT NULL, col TEXT NOT NULL, UNIQUE (tbl, local_id, col))")
        ex(f"CREATE TABLE IF NOT EXISTS {MAP} (tbl TEXT NOT NULL, local_id INTEGER NOT NULL, remote_id TEXT, "
           "uid TEXT, tried INTEGER NOT NULL DEFAULT 0, error TEXT, error_seq INTEGER, "
           "PRIMARY KEY (tbl, local_id), UNIQUE (tbl, remote_id))")
        ex(f"CREATE TABLE IF NOT EXISTS {STATE} (k TEXT PRIMARY KEY, v TEXT)")
        ex(f"INSERT OR IGNORE INTO {STATE} VALUES ('applying', '0')")
        ex(f"UPDATE {STATE} SET v='0' WHERE k='applying'")
        have = {r["name"]: r["sql"] for r in ex(
            "SELECT name, sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'mobix_sync_%'")}
        wanted = {}
        for s in models:
            if not s.readonly:
                wanted.update(_triggers(s))
        for name in have:
            if have[name] != wanted.get(name):
                ex(f'DROP TRIGGER "{name}"')
        for name, sql in wanted.items():
            if have.get(name) != sql:
                ex(sql)
        for s in models:
            if _state(f"seen:{s.table}") is None:
                if s.existing and not s.readonly:
                    ex(f'INSERT OR IGNORE INTO {CHANGES} (tbl, local_id, col) SELECT ?, "id", ? FROM "{s.table}" '
                       'ORDER BY "id"', [s.table, NEW])
                _set_state(f"seen:{s.table}", "1")


def _triggers(s: Synced) -> dict[str, str]:
    t = s.table
    on = f"WHEN (SELECT v FROM {STATE} WHERE k='applying') = '0'"
    # REPLACE: a change made while the last one is being sent gets a new number, and is sent again
    note = lambda row, what: (f"INSERT OR REPLACE INTO {CHANGES} (tbl, local_id, col) "  # noqa: E731
                              f"SELECT '{t}', {row}.\"id\", {what}")
    edits = " ".join(f"{note('NEW', repr(c))} WHERE OLD.\"{c}\" IS NOT NEW.\"{c}\";" for c in s.columns)
    make = lambda kind, when, body: (f'CREATE TRIGGER "mobix_sync_{t}_{kind}" AFTER {when} ON "{t}" {on} '  # noqa: E731
                                     f"BEGIN {body} END")
    return {f"mobix_sync_{t}_new": make("new", "INSERT", note("NEW", repr(NEW)) + ";"),
            f"mobix_sync_{t}_edit": make("edit", "UPDATE", edits),
            f"mobix_sync_{t}_gone": make("gone", "DELETE",
                                         f"DELETE FROM {CHANGES} WHERE tbl='{t}' AND local_id=OLD.\"id\"; "
                                         + note("OLD", repr(GONE)) + ";")}


def _state(key: str) -> str | None:
    row = db.connection.execute(f"SELECT v FROM {STATE} WHERE k=?", [key]).fetchone()
    return row[0] if row else None


def _set_state(key: str, value: str | None) -> None:
    db.connection.execute(f"INSERT OR REPLACE INTO {STATE} VALUES (?, ?)", [key, value])


class _applying(db.atomic):
    """Write what the server sent: the triggers keep quiet, and it is saved as a whole."""

    def __init__(self, owner: bool = False) -> None:
        self.owner = owner

    def __enter__(self) -> "_applying":
        super().__enter__()
        if not self.owner and _account != _round_account:      # logged out while the server was answering
            super().__exit__(_Stop, None, None)
            raise _Stop("login", "")
        db.connection.execute(f"UPDATE {STATE} SET v='1' WHERE k='applying'")
        return self

    def __exit__(self, *exc: Any) -> None:
        try:
            if exc[0] is None:
                db.connection.execute(f"UPDATE {STATE} SET v='0' WHERE k='applying'")
        finally:
            super().__exit__(*exc)


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------

def login(token: str, scheme: str = "Token") -> None:
    """The person's token on your server, sent as ``Authorization: Token ...`` (``scheme="Bearer"`` for JWT and
    OAuth). Kept in the app's private database."""
    storage.set(_TOKEN, f"{scheme} {token}")
    global _last
    _last = Result()
    wake()


def logout() -> None:
    """Forget the token and delete the synced models' rows from this phone, so the next person doesn't see them.

    Changes that were not sent yet are lost: look at ``sync.status().pending`` first.
    """
    global _account
    with db.connection.lock:            # not _run_lock: a slow answer must not hold up the screen
        _account += 1
        storage.delete(_TOKEN)
        if not _is_set_up():
            return
        with _applying(owner=True):
            for s in reversed(_models()):
                db.connection.execute(f'DELETE FROM "{s.table}"')
            db.connection.execute(f"DELETE FROM {CHANGES}")
            db.connection.execute(f"DELETE FROM {MAP}")
            db.connection.execute(f"DELETE FROM {STATE} WHERE k LIKE 'since:%' OR k='last'")


def _is_set_up() -> bool:
    return db.connection.execute("SELECT 1 FROM sqlite_master WHERE name=?", [CHANGES]).fetchone() is not None


def _client() -> http.Client:
    base = str(settings.SYNC_URL or "")
    if not base:
        raise ValueError('Set SYNC_URL in settings.py, like "https://example.com/api/"')
    headers = {}
    token = storage.get(_TOKEN)
    if token:
        headers["Authorization"] = token
    host = urllib.parse.urlsplit(base).hostname or ""
    return http.Client(base, headers=headers, timeout=20, allow_http=_own_network(host))


def _own_network(host: str) -> bool:
    """Plain http only to a server on this computer or in the home network, while developing."""
    import ipaddress

    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


# --------------------------------------------------------------------------
# One round
# --------------------------------------------------------------------------

@dataclass
class Result:
    """What one round did. ``state``: "ok", "offline" (tried again by itself), "login" (the server wants a new
    token) or "error" (the server's answer makes no sense; ``error`` says why)."""

    state: str = "ok"
    sent: int = 0
    received: int = 0
    error: str = ""

    def __bool__(self) -> bool:
        return self.state == "ok"


_last = Result()
_busy = False
_account = _round_account = 0       # a round that began before logout() writes nothing after it


class _Stop(Exception):
    def __init__(self, state: str, error: str) -> None:
        self.state, self.error = state, error


def run() -> Result:
    """Send and receive now, and wait for it. Network: not on the UI thread, see ``sync.now(request)``."""
    global _last, _busy, _round_account
    with _run_lock:
        _round_account = _account
        result = Result()
        if not _models():
            return result
        if not _is_set_up():
            setup()
        _busy = True
        try:
            api = _client()
            models = _models()
            for s in models:
                if s.uid and _query(f"SELECT 1 FROM {MAP} WHERE tbl=? AND tried=1 AND remote_id IS NULL LIMIT 1", [s.table]):
                    _pull(api, s, result)        # was that record made, though the answer got lost?
            for s in models:
                if not s.readonly:
                    _push(api, s, result)
            for s in reversed(models):
                if not s.readonly:
                    _push_deleted(api, s, result)
            for s in models:
                _pull(api, s, result)
            with _applying():
                _set_state("last", _dt.datetime.now().isoformat(timespec="seconds"))
        except _Stop as stop:
            result.state, result.error = stop.state, stop.error
        finally:
            _busy = False
        _last = result
        return result


def _query(sql: str, params: list[Any]) -> list[Any]:
    return db.connection.execute(sql, params).fetchall()


def _call(api: http.Client, method: str, url: str, **kw: Any) -> http.Response:
    try:
        r = api.request(method, url, **kw)
    except http.NetworkError as exc:
        raise _Stop("offline", str(exc)) from exc
    if r.status == 401 or (r.status == 403 and method == "GET"):
        raise _Stop("login", _reason(r))
    if r.status >= 500 or r.status in (408, 429):
        raise _Stop("offline", f"{r.status} {r.url}")
    return r


def _reason(r: http.Response) -> str:
    """The server's own words about a refusal: {"title": ["Too long"]} becomes "title: Too long"."""
    try:
        data = r.json()
    except ValueError:
        return f"HTTP {r.status}"
    if isinstance(data, dict):
        parts = []
        for k, v in list(data.items())[:4]:
            text = " ".join(map(str, v)) if isinstance(v, list) else str(v)
            parts.append(text if k in ("detail", "non_field_errors") else f"{k}: {text}")
        return "; ".join(parts)[:300] or f"HTTP {r.status}"
    return str(data)[:300]


def _item_url(s: Synced, remote_id: str) -> str:
    end = "/" if s.endpoint.endswith("/") else ""
    return f"{s.endpoint.rstrip('/')}/{urllib.parse.quote(remote_id, safe='')}{end}"


def _json(r: http.Response) -> Any:
    try:
        return r.json()
    except ValueError:
        raise _Stop("error", f"{r.url} answered something that is not JSON") from None


# ---- values

def _to_server(s: Synced, name: str, value: Any) -> Any:
    """A column's value as JSON. ValueError: it points to a record the server doesn't have yet."""
    f = s.model._meta.fields[name]
    if isinstance(f, db.ForeignKey):
        if value is None:
            return None
        if f.to._meta.table not in registry:
            return value
        row = _query(f"SELECT remote_id FROM {MAP} WHERE tbl=? AND local_id=?", [f.to._meta.table, value])
        if not row or row[0][0] is None:
            raise ValueError(name)
        rid = row[0][0]
        return int(rid) if rid.isdigit() else rid
    value = f.from_db(value)
    if isinstance(value, _dt.datetime):          # naive here means the phone's own time
        return value.astimezone().isoformat()
    if isinstance(value, (_dt.date, _dt.time)):
        return value.isoformat()
    return value


def _from_server(s: Synced, name: str, value: Any) -> Any:
    """JSON as the column's value. LookupError: it points to a record that is not here."""
    f = s.model._meta.fields[name]
    if isinstance(f, db.ForeignKey):
        if isinstance(value, dict):              # a nested record
            value = value.get("id")
        if value is None:
            return None
        if f.to._meta.table not in registry:
            return value
        row = _query(f"SELECT local_id FROM {MAP} WHERE tbl=? AND remote_id=?", [f.to._meta.table, str(value)])
        if not row:
            raise LookupError(name)
        return row[0][0]
    if isinstance(f, db.DateTimeField) and isinstance(value, str):
        t = _time(value)
        value = t.astimezone().replace(tzinfo=None) if t.tzinfo else t
    if value is None and not f.null:
        value = f.get_default()
    return f.to_db(value)


def _time(text: str) -> _dt.datetime:
    import re

    text = re.sub(r"[zZ]$", "+00:00", text)
    text = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], text)      # Python 3.10 wants 3 or 6
    return _dt.datetime.fromisoformat(text)


# ---- sending

def _waiting(s: Synced) -> list[tuple[int, set[str], int]]:
    """(row, changed columns, number of the last change), in the order they were made."""
    rows: dict[int, tuple[set[str], int]] = {}
    for r in _query(f"SELECT seq, local_id, col FROM {CHANGES} WHERE tbl=? ORDER BY seq", [s.table]):
        cols, _ = rows.setdefault(r["local_id"], (set(), 0))
        cols.add(r["col"])
        rows[r["local_id"]] = (cols, r["seq"])
    return [(i, cols, seq) for i, (cols, seq) in rows.items()]


def _known(s: Synced, local_id: int) -> Any:
    row = _query(f"SELECT * FROM {MAP} WHERE tbl=? AND local_id=?", [s.table, local_id])
    return row[0] if row else None


def _done(s: Synced, local_id: int, seq: int) -> None:
    db.connection.execute(f"DELETE FROM {CHANGES} WHERE tbl=? AND local_id=? AND seq<=?", [s.table, local_id, seq])


def _refused(s: Synced, local_id: int, seq: int, why: str) -> None:
    """The server doesn't accept it: kept, shown in ``status().problems``, sent again after the next edit."""
    db.connection.execute(f"UPDATE {MAP} SET error=?, error_seq=? WHERE tbl=? AND local_id=?", [why, seq, s.table, local_id])
    log.warning("sync: the server refused %s %s: %s", s.model.__name__, local_id, why)


def _push(api: http.Client, s: Synced, result: Result) -> None:
    again: list[tuple[int, set[str], int]] = []
    for turn in (_waiting(s), again):
        for local_id, cols, seq in list(turn):
            if GONE in cols:
                continue
            if not _push_row(api, s, local_id, cols, seq, result) and turn is not again:
                again.append((local_id, cols, seq))       # it points to a later row of the same model


def _push_row(api: http.Client, s: Synced, local_id: int, cols: set[str], seq: int, result: Result) -> bool:
    rows = _query(f'SELECT * FROM "{s.table}" WHERE "id"=?', [local_id])
    if not rows:
        _done(s, local_id, seq)
        return True
    known = _known(s, local_id)
    if known is None:
        db.connection.execute(f"INSERT INTO {MAP} (tbl, local_id, uid) VALUES (?, ?, ?)", [s.table, local_id, uuid.uuid4().hex])
        known = _known(s, local_id)
    if known["error"] and seq <= (known["error_seq"] or 0):
        return True
    fields = s.model._meta.fields
    remote = known["remote_id"]
    names = [n for n in s.names if remote is None or NEW in cols or fields[n].column in cols]
    try:
        body = {s.names[n]: _to_server(s, n, rows[0][fields[n].column]) for n in names}
    except ValueError:
        return False
    if remote is None:
        if s.uid:
            body[s.uid] = known["uid"]
        db.connection.execute(f"UPDATE {MAP} SET tried=1 WHERE tbl=? AND local_id=?", [s.table, local_id])
        r = _call(api, "POST", s.endpoint, json=body, params=s.params, headers={"Idempotency-Key": known["uid"]})
    elif body:
        r = _call(api, "PATCH", _item_url(s, remote), json=body, params=s.params)
    else:
        _done(s, local_id, seq)
        return True
    if not r.ok:
        # 404 for a record we know: deleted there, most likely. The list that follows decides, not this answer.
        _refused(s, local_id, seq, gettext("Deleted on the server") if r.status in (404, 410) and remote else _reason(r))
        return True
    data = _json(r) if r.content else None
    with _applying():
        if remote is None:
            if not isinstance(data, dict) or data.get(s.id) is None:
                raise _Stop("error", f"The answer to POST {s.endpoint} has no {s.id!r}")
            db.connection.execute(f"UPDATE {MAP} SET remote_id=? WHERE tbl=? AND local_id=?",
                                  [str(data[s.id]), s.table, local_id])
        db.connection.execute(f"UPDATE {MAP} SET error=NULL, error_seq=NULL, tried=0 WHERE tbl=? AND local_id=?",
                              [s.table, local_id])
        _done(s, local_id, seq)
        if isinstance(data, dict):
            try:
                _store(s, data, local_id)          # what the server filled in or tidied up
            except (LookupError, ValueError, TypeError):
                pass
    result.sent += 1
    return True


def _push_deleted(api: http.Client, s: Synced, result: Result) -> None:
    for local_id, cols, seq in _waiting(s):
        if GONE not in cols:
            continue
        known = _known(s, local_id)
        if known is not None and known["remote_id"] is not None:
            if known["error"] and seq <= (known["error_seq"] or 0):
                continue
            r = _call(api, "DELETE", _item_url(s, known["remote_id"]), params=s.params)
            if not r.ok and r.status not in (404, 410):
                _refused(s, local_id, seq, _reason(r))
                continue
            result.sent += 1
        elif known is not None and known["tried"] and s.uid:
            continue           # it may exist there: the next list tells, by its uid
        with db.atomic():
            _done(s, local_id, seq)
            db.connection.execute(f"DELETE FROM {MAP} WHERE tbl=? AND local_id=?", [s.table, local_id])


# ---- receiving

def _pages(api: http.Client, s: Synced, params: dict[str, Any]) -> Iterator[list[Any]]:
    """A plain list, or {"results": [...], "next": "https://..."} page by page."""
    r = _call(api, "GET", s.endpoint, params=params)
    base = urllib.parse.urlsplit(api.base_url)
    for _ in range(10_000):
        if not r.ok:
            raise _Stop("error", f"{r.url}: {_reason(r)}")
        data = _json(r)
        rows = data.get("results") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise _Stop("error", f"{r.url} did not answer with a list")
        yield rows
        link = data.get("next") if isinstance(data, dict) else None
        if not link:
            return
        to = urllib.parse.urlsplit(urllib.parse.urljoin(r.url, str(link)))
        if to.hostname != base.hostname:         # the token goes to your server only
            raise _Stop("error", f"The next page is on another server: {to.hostname}")
        # Behind a proxy Django often writes http:// and its inner port: stay on the address we were given.
        r = _call(api, "GET", urllib.parse.urlunsplit((base.scheme, base.netloc, to.path, to.query, "")))


def _pull(api: http.Client, s: Synced, result: Result) -> None:
    params = dict(s.params)
    marker = _state(f"since:{s.table}") if s.since else None
    if marker:
        # A little before the newest one we have: records saved in the same moment may have come later.
        params[s.since] = (_time(marker) - _dt.timedelta(seconds=5)).isoformat()      # type: ignore[index]
    seen: set[str] = set()
    newest = _time(marker) if marker else None
    complete = True
    for rows in _pages(api, s, params):
        with _applying():
            for item in rows:
                if not isinstance(item, dict) or item.get(s.id) is None:
                    raise _Stop("error", f"A record of {s.endpoint} has no {s.id!r}")
                seen.add(str(item[s.id]))
                if s.since:
                    try:
                        at = _time(str(item[s.updated]))
                    except (KeyError, ValueError):
                        raise _Stop("error", f"A record of {s.endpoint} has no time in {s.updated!r}") from None
                    newest = max(newest, at) if newest else at
                try:
                    if _receive(s, item):
                        result.received += 1
                except (LookupError, ValueError, TypeError) as exc:
                    complete = False
                    log.warning("sync: %s %s was left out: %s: %s", s.endpoint, item[s.id], type(exc).__name__, exc)
    with _applying():
        if not s.since:                   # the whole list: what is not in it was deleted there
            for r in _query(f"SELECT local_id, remote_id FROM {MAP} WHERE tbl=? AND remote_id IS NOT NULL", [s.table]):
                if r["remote_id"] not in seen:
                    _forget(s, r["local_id"])
                    result.received += 1
        elif newest and complete:
            _set_state(f"since:{s.table}", newest.isoformat())
        for t in _models():               # rows that went along with a deleted one (ForeignKey CASCADE)
            db.connection.execute(
                f'DELETE FROM {MAP} WHERE tbl=? AND local_id NOT IN (SELECT "id" FROM "{t.table}") '
                f"AND local_id NOT IN (SELECT local_id FROM {CHANGES} WHERE tbl=? AND col=?)", [t.table, t.table, GONE])


def _forget(s: Synced, local_id: int) -> None:
    ex = db.connection.execute
    ex(f'DELETE FROM "{s.table}" WHERE "id"=?', [local_id])
    ex(f"DELETE FROM {CHANGES} WHERE tbl=? AND local_id=?", [s.table, local_id])
    ex(f"DELETE FROM {MAP} WHERE tbl=? AND local_id=?", [s.table, local_id])


def _receive(s: Synced, item: dict[str, Any]) -> bool:
    """One record of the server's list. True: something changed here."""
    rid = str(item[s.id])
    row = _query(f"SELECT local_id FROM {MAP} WHERE tbl=? AND remote_id=?", [s.table, rid])
    if not row and s.uid and item.get(s.uid):      # made by this phone, and the answer to it was lost
        mine = str(item[s.uid]).replace("-", "")
        row = _query(f"SELECT local_id FROM {MAP} WHERE tbl=? AND uid=? AND remote_id IS NULL", [s.table, mine])
        if row:
            ex = db.connection.execute
            ex(f"UPDATE {MAP} SET remote_id=?, tried=0, error=NULL WHERE tbl=? AND local_id=?", [rid, s.table, row[0][0]])
    local_id = row[0][0] if row else None
    if s.since and item.get(s.deleted):
        if local_id is None:
            return False
        _forget(s, local_id)
        return True
    return _store(s, item, local_id)


def _store(s: Synced, item: dict[str, Any], local_id: int | None) -> bool:
    ex = db.connection.execute
    fields = s.model._meta.fields
    if local_id is not None:
        now = _query(f'SELECT * FROM "{s.table}" WHERE "id"=?', [local_id])
        if not now:
            return False                              # deleted here, and that is on its way
        waiting = {r["col"] for r in _query(f"SELECT col FROM {CHANGES} WHERE tbl=? AND local_id=?", [s.table, local_id])}
        values = {}
        for n, theirs in s.names.items():
            c = fields[n].column
            if theirs in item and c not in waiting and NEW not in waiting:
                v = _from_server(s, n, item[theirs])
                if v != now[0][c]:
                    values[c] = v
        if not values:
            return False
        ex(f'UPDATE "{s.table}" SET {", ".join(f"{chr(34)}{c}{chr(34)}=?" for c in values)} WHERE "id"=?',
           [*values.values(), local_id])
        return True
    given = {fields[n].column: _from_server(s, n, item[theirs]) for n, theirs in s.names.items() if theirs in item}
    obj = s.model()
    row = {f.column: f.to_db(obj.__dict__.get(f.column)) for n, f in fields.items() if n != "id"}
    for n, f in fields.items():
        if isinstance(f, db.DateTimeField) and (f.auto_now or f.auto_now_add) and f.column not in given:
            row[f.column] = f.to_db(_dt.datetime.now())
    row.update(given)
    cur = ex(f'INSERT INTO "{s.table}" ({", ".join(chr(34) + c + chr(34) for c in row)}) '
             f'VALUES ({", ".join("?" * len(row))})', list(row.values()))
    ex(f"INSERT INTO {MAP} (tbl, local_id, remote_id, uid) VALUES (?, ?, ?, ?)",
       [s.table, cur.lastrowid, str(item[s.id]), uuid.uuid4().hex])
    return True


# --------------------------------------------------------------------------
# For the app's screens
# --------------------------------------------------------------------------

@dataclass
class Status:
    state: str                         # "ok", "syncing", "offline", "login", "error" or "never"
    pending: int                       # rows with changes that were not sent yet
    last: _dt.datetime | None          # the last time everything went through
    error: str
    problems: list[tuple[Any, str]]    # (the object, why the server refused it)

    @property
    def text(self) -> str:
        """One line for the screen, in the app's language."""
        if self.state == "login":
            return gettext("Please log in again to sync.")
        if self.state == "error":
            return gettext("The server's answer was not understood.")
        if self.state == "syncing":
            return gettext("Syncing…")
        if self.pending:
            return gettext("Waiting to be sent: {n}", n=self.pending)
        if self.state == "offline":
            return gettext("Offline. Your changes are kept.")
        return gettext("Everything is synced.") if self.last else gettext("Not synced yet.")


def status() -> Status:
    if not _is_set_up():
        return Status("never", 0, None, "", [])
    pending = _query(f"SELECT COUNT(*) FROM (SELECT DISTINCT tbl, local_id FROM {CHANGES})", [])[0][0]
    last = _state("last")
    problems = []
    for r in _query(f"SELECT tbl, local_id, error FROM {MAP} WHERE error IS NOT NULL", []):
        s = registry.get(r["tbl"])
        obj = s.model.objects.filter(id=r["local_id"]).first() if s else None
        if obj is not None:
            problems.append((obj, r["error"]))
    state = "syncing" if _busy else _last.state if last or not _last else "never"
    return Status(state, pending, _dt.datetime.fromisoformat(last) if last else None, _last.error, problems)


def now(request: Any, then: Callable[[Result], Any] | None = None) -> None:
    """Sync off the UI thread, for a button or pulling down. ``then(result)`` runs on the UI; without it the
    screen is refreshed."""
    request.background(run, then or (lambda result: request.refresh()))


# --------------------------------------------------------------------------
# While the app is closed
# --------------------------------------------------------------------------

MIN_BACKGROUND = 900                   # seconds; Android runs nothing more often than every 15 minutes


def background(send_only: bool = False) -> str:
    """One round for Android's job (SyncJob.kt), and what Android should do next.

    "done": wait for the next time. "retry": no connection or the server is down, so try again, each time after a
    longer pause. "off": SYNC_BACKGROUND is off in this version of the app, so plan nothing any more.
    ``send_only``: the person has just left the app; without unsent changes the server is not asked.
    """
    if not (settings.SYNC_BACKGROUND and settings.SYNC_URL and _models()):
        return "off"
    if send_only and not _Worker._something_to_send():
        return "done"
    result = run()
    if result.received and _worker is not None:       # the app is open after all
        _worker._refresh()
    log.info("sync in the background: %s, sent %s, received %s", result.state, result.sent, result.received)
    return "retry" if result.state == "offline" else "done"


def _plan_background(app: Any) -> None:
    """Tell Android how often to sync while the app is closed (0: not at all, also when it was on before)."""
    page = getattr(app, "page", None)
    session = getattr(page, "_session", None)
    if getattr(page, "platform", None) != "android" or not hasattr(session, "ask_phone"):
        return
    every = max(MIN_BACKGROUND, int(settings.SYNC_BACKGROUND_EVERY)) if settings.SYNC_BACKGROUND else 0
    session.ask_phone("background_sync", {"every": every * 1000}, lambda planned: None,
                      lambda code, detail: log.warning("SYNC_BACKGROUND: %s %s", code, detail) if every else None)


class _Worker(threading.Thread):
    """Syncs at start, a second after a change, and every SYNC_EVERY seconds while the app is open."""

    def __init__(self) -> None:
        super().__init__(daemon=True, name="mobix-sync")
        self.apps: list[Any] = []
        self.event = threading.Event()
        self.asked = False
        self.stopped = False

    def run(self) -> None:
        fails, due = 0, 0.0
        while not self.stopped:
            changed = self.event.wait(max(0.0, due - time.monotonic()))
            if self.stopped:
                return
            if changed:
                time.sleep(1.0)                # typing and ticking go together in one round
                self.event.clear()
                asked, self.asked = self.asked, False
                if not asked and not self._something_to_send():
                    continue                   # something else was written
            try:
                result = run()
            except Exception:
                log.exception("sync failed")
                result = Result("error")
            self.event.clear()                 # its own writes
            if self._something_to_send() and result:
                self.event.set()               # changed while it was sending
            fails = 0 if result else fails + 1
            every = float(settings.SYNC_EVERY or 0)
            wait = min(300.0, 5.0 * 2 ** min(fails, 6)) if fails else (every if every > 0 else 1e6)
            if result.state == "login":
                wait = 1e6                     # until sync.login()
            due = time.monotonic() + wait
            if result.received:
                self._refresh()

    @staticmethod
    def _something_to_send() -> bool:
        try:
            return bool(_query(f"SELECT 1 FROM {CHANGES} c LEFT JOIN {MAP} m ON m.tbl=c.tbl AND m.local_id=c.local_id "
                               "WHERE m.error IS NULL OR c.seq > COALESCE(m.error_seq, 0) LIMIT 1", []))
        except Exception:
            return False

    def _refresh(self) -> None:
        for app in list(self.apps):
            app._call_ui(lambda _, app=app: _redraw(app), None)


def _redraw(app: Any) -> None:
    """Show what came in, unless the person is typing something on that screen."""
    from .test import walk

    if app.stack and not any(getattr(c, "_type", "") == "textfield" and getattr(c, "value", None)
                             for c in walk(app.stack[-1][1])):
        app.refresh()


_worker: _Worker | None = None


def wake() -> None:
    """Sync soon (the app calls this after ``login()``)."""
    if _worker is not None:
        _worker.asked = True
        _worker.event.set()


def start(app: Any) -> Callable[[], None]:
    """Sync by itself while ``app`` is open. Called by ``mobix.run()`` when SYNC_URL is set. Returns a stop function."""
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = _Worker()
        db.connection.on_change = _worker.event.set
        _worker.start()
    worker = _worker
    worker.apps.append(app)
    _plan_background(app)

    def stop() -> None:
        if app in worker.apps:
            worker.apps.remove(app)
        if not worker.apps:
            worker.stopped = True
            db.connection.on_change = None
            worker.event.set()
    return stop
