"""Changing models without losing the data on people's phones.

New tables and new columns need nothing: they are added when the app starts. A migration is for what
Mobix can't guess: a field that was renamed or removed, a new type, data that has to move.

    python manage.py makemigrations      # compares your models with what you shipped, asks, writes the file

    # notes/migrations/0001_rename_title_to_name.py
    from mobix import migrations

    class Migration(migrations.Migration):
        operations = [
            migrations.RenameField("note", "title", "name"),
        ]

The files go into the APK. On each phone the ones it hasn't run yet run once, in order, before the
first screen, also when the person skipped a few versions. A migration runs in one transaction: all of
it, or none of it. On a new install the tables are made from your models as they are today, and the
old migrations are marked as done.

``RunPython`` gets no arguments and can use your models. Columns that are gone from the model are still
there until ``RemoveField``, and each object carries them:

    def join_names():
        for p in Person.objects.all():
            p.full_name = f"{p.first} {p.last}"
            p.save()

    operations = [migrations.RunPython(join_names),
                  migrations.RemoveField("person", "first"), migrations.RemoveField("person", "last")]
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable

from . import db
from .conf import settings

log = logging.getLogger("mobix")

__all__ = ["Migration", "RenameField", "RemoveField", "AlterField", "RenameModel", "DeleteModel", "RunPython",
           "RunSQL", "MigrationError"]

TABLE = "mobix_migrations"
SCHEMA_FILE = "mobix-schema.json"      # next to manage.py: the models as they were at the last build or makemigrations


class MigrationError(Exception):
    pass


# --------------------------------------------------------------------------
# What a table looks like now, and rebuilding it
# --------------------------------------------------------------------------

def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def tables() -> set[str]:
    return {r[0] for r in db.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def columns(table: str) -> dict[str, str]:
    """column -> its definition in SQL, as the table is now."""
    ex = db.connection.execute
    unique = set()
    for index in ex(f"PRAGMA index_list({_q(table)})"):
        if index["unique"] and index["origin"] == "u":
            cols = [r["name"] for r in ex(f"PRAGMA index_info({_q(index['name'])})")]
            if len(cols) == 1:
                unique.add(cols[0])
    links = {r["from"]: r for r in ex(f"PRAGMA foreign_key_list({_q(table)})")}
    out = {}
    for c in ex(f"PRAGMA table_info({_q(table)})"):
        name = c["name"]
        if c["pk"]:
            out[name] = f"{_q(name)} INTEGER PRIMARY KEY AUTOINCREMENT"
            continue
        parts = [_q(name), c["type"] or "TEXT"]
        if c["notnull"]:
            parts.append("NOT NULL")
        if c["dflt_value"] is not None:
            parts.append(f"DEFAULT {c['dflt_value']}")
        if name in unique:
            parts.append("UNIQUE")
        if name in links:
            to = links[name]
            parts.append(f'REFERENCES {_q(to["table"])}({_q(to["to"] or "id")}) ON DELETE {to["on_delete"]}')
        out[name] = " ".join(parts)
    return out


def rebuild(table: str, wanted: dict[str, str], select: dict[str, str] | None = None) -> None:
    """Make ``table`` anew with the ``wanted`` columns and copy the rows (SQLite can't change a column in place).

    Needs foreign keys switched off (see ``_foreign_keys_off``): dropping the old table would otherwise
    delete the rows of every table that points to it.
    """
    ex = db.connection.execute
    if ex("PRAGMA foreign_keys").fetchone()[0]:
        raise MigrationError("rebuild() needs foreign keys off")
    select = select or {}
    extras = [(r["type"], r["name"], r["sql"]) for r in ex(
        "SELECT type, name, sql FROM sqlite_master WHERE tbl_name=? AND type IN ('index','trigger') AND sql IS NOT NULL",
        [table])]
    sequence = None
    if "sqlite_sequence" in tables():
        row = ex("SELECT seq FROM sqlite_sequence WHERE name=?", [table]).fetchone()
        sequence = row[0] if row else None
    new = f"new__{table}"
    ex(f"DROP TABLE IF EXISTS {_q(new)}")
    ex(f"CREATE TABLE {_q(new)} ({', '.join(wanted.values())})")
    have = columns(table)
    copied = [c for c in wanted if c in have or c in select]
    ex(f"INSERT INTO {_q(new)} ({', '.join(map(_q, copied))}) "
       f"SELECT {', '.join(select.get(c, _q(c)) for c in copied)} FROM {_q(table)}")
    ex(f"DROP TABLE {_q(table)}")
    ex(f"ALTER TABLE {_q(new)} RENAME TO {_q(table)}")
    if sequence is not None:          # ids of deleted rows are not given out again
        if ex("SELECT 1 FROM sqlite_sequence WHERE name=?", [table]).fetchone():
            ex("UPDATE sqlite_sequence SET seq=? WHERE name=?", [sequence, table])
        else:
            ex("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", [table, sequence])
    gone = [c for c in have if c not in wanted]
    for _, name, sql in extras:
        if any(re.search(rf'(?<!\w){re.escape(c)}(?!\w)', sql.split("ON", 1)[-1]) for c in gone):
            continue
        ex(sql)


class _foreign_keys_off:
    """Foreign keys off for a block (PRAGMA foreign_keys does nothing inside a transaction)."""

    def __enter__(self) -> None:
        db.connection.lock.acquire()
        self.on = db.connection.execute("PRAGMA foreign_keys").fetchone()[0]
        if db.atomic._depth and self.on:
            db.connection.lock.release()
            raise MigrationError("Migrations can't run inside db.atomic()")
        db.connection.execute("PRAGMA foreign_keys = OFF")

    def __exit__(self, *exc: Any) -> None:
        try:
            if self.on:
                db.connection.execute("PRAGMA foreign_keys = ON")
        finally:
            db.connection.lock.release()


def add_missing(models: list[Any]) -> list[str]:
    """Create the tables and add the columns that the models have and the database doesn't."""
    changes = []
    for model in models:
        table = model._meta.table
        existing = {r["name"] for r in db.connection.execute(f"PRAGMA table_info({_q(table)})")}
        if not existing:
            cols = ", ".join(f.ddl() for f in model._meta.fields.values())
            db.connection.execute(f"CREATE TABLE IF NOT EXISTS {_q(table)} ({cols})")
            changes.append(f"Created table {table}")
            continue
        for f in model._meta.fields.values():
            if f.column not in existing:
                ddl = f.ddl().replace(" UNIQUE", "")
                if not f.null and f.get_default() is None:
                    ddl = ddl.replace(" NOT NULL", "")     # the rows that are there have no value for it
                db.connection.execute(f"ALTER TABLE {_q(table)} ADD COLUMN {ddl}")
                changes.append(f"Added column {table}.{f.column}")
    return changes


def loosen(models: list[Any]) -> list[str]:
    """Columns that would make every new row fail: NOT NULL in the table, but gone from the model without
    a migration, or ``null=True`` in the model now. They become optional; their data stays."""
    todo: dict[str, list[str]] = {}
    for model in models:
        table, fields = model._meta.table, {f.column: f for f in model._meta.fields.values()}
        for c in db.connection.execute(f"PRAGMA table_info({_q(table)})"):
            if c["notnull"] and not c["pk"]:
                f = fields.get(c["name"])
                if (f is None and c["dflt_value"] is None) or (f is not None and f.null):
                    todo.setdefault(table, []).append(c["name"])
    if not todo:
        return []
    with _foreign_keys_off(), db.atomic():
        for table, names in todo.items():
            now = columns(table)
            for n in names:
                now[n] = now[n].replace(" NOT NULL", "", 1)
            rebuild(table, now)
    return [f"{table}.{n} may be empty now" for table, names in todo.items() for n in names]


# --------------------------------------------------------------------------
# Operations
# --------------------------------------------------------------------------

class Operation:
    """One step of a migration. ``app`` is the label of the app whose migration it is."""

    def run(self, app: str) -> None:
        raise NotImplementedError

    def __repr__(self) -> str:
        args = ", ".join(_source(v) for v in self._args())
        return f"migrations.{type(self).__name__}({args})"

    def _args(self) -> list[Any]:
        return []


def _source(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False) if isinstance(v, str) else repr(v)


def _models(app: str) -> list[Any]:
    return [m for m in db.registry.values() if app_of(m) == app]


def _table(app: str, model: str) -> str | None:
    """The table of a model by name, also of one that is gone from models.py. None: this phone has no such table."""
    have = tables()
    guess = (app + "_" if app else "") + model.lower()
    if guess in have:
        return guess
    for m in _models(app):
        if m.__name__.lower() == model.lower():
            return m._meta.table if m._meta.table in have else None
    return model if model in have else None


def _find(have: Any, name: str) -> str | None:
    """A field's column: itself, or ``<name>_id`` for a ForeignKey."""
    return name if name in have else f"{name}_id" if f"{name}_id" in have else None


def _drop_indexes(table: str, column: str) -> None:
    """Mobix's own indexes on a column (made again from the models afterwards)."""
    ex = db.connection.execute
    for index in ex(f"PRAGMA index_list({_q(table)})"):
        if index["origin"] == "c" and index["name"].startswith(f"idx_{table}_"):
            if column in [r["name"] for r in ex(f"PRAGMA index_info({_q(index['name'])})")]:
                ex(f"DROP INDEX {_q(index['name'])}")


class RenameField(Operation):
    """The field has a new name; every value moves along."""

    def __init__(self, model: str, old: str, new: str) -> None:
        self.model, self.old, self.new = model, old, new

    def _args(self) -> list[Any]:
        return [self.model, self.old, self.new]

    def run(self, app: str) -> None:
        table = _table(app, self.model)
        if table is None:
            return
        have = columns(table)
        old = _find(have, self.old)
        if old is None:
            return
        new = self.new + "_id" if old == f"{self.old}_id" and old != self.old and not self.new.endswith("_id") else self.new
        ex = db.connection.execute
        _drop_indexes(table, old)
        if new in have:
            # The app already ran with the new name and an empty new column (on your computer, or a version
            # shipped without this migration): old values fill what was not written since.
            default = next((r["dflt_value"] for r in ex(f"PRAGMA table_info({_q(table)})") if r["name"] == new), None)
            empty = f"{_q(new)} IS NULL" + (f" OR {_q(new)} = {default}" if default is not None else "")
            ex(f"UPDATE {_q(table)} SET {_q(new)} = {_q(old)} WHERE ({empty}) AND {_q(old)} IS NOT NULL")
            rebuild(table, {c: ddl for c, ddl in have.items() if c != old})
        else:
            ex(f"ALTER TABLE {_q(table)} RENAME COLUMN {_q(old)} TO {_q(new)}")
        _sync_renamed(table, old=old, new=new)


class RemoveField(Operation):
    """The field and its values are deleted."""

    def __init__(self, model: str, name: str) -> None:
        self.model, self.name = model, name

    def _args(self) -> list[Any]:
        return [self.model, self.name]

    def run(self, app: str) -> None:
        table = _table(app, self.model)
        if table is None:
            return
        have = columns(table)
        column = _find(have, self.name)
        if column is None or column == "id":
            return
        rebuild(table, {c: ddl for c, ddl in have.items() if c != column})


class AlterField(Operation):
    """The field has another type, or another ``null`` / ``unique``: the column follows the model as it is now.

    Values are converted (``"12"`` to ``12``). One that can't be becomes the field's default. ``convert``
    does it your way: ``AlterField("item", "price", convert=lambda v: int(v * 100))``.
    """

    def __init__(self, model: str, name: str, convert: Callable[[Any], Any] | None = None) -> None:
        self.model, self.name, self.convert = model, name, convert

    def _args(self) -> list[Any]:
        return [self.model, self.name]

    def run(self, app: str) -> None:
        table = _table(app, self.model)
        model = next((m for m in _models(app) if m._meta.table == table), None)
        if table is None or model is None or self.name not in model._meta.fields:
            return              # removed or renamed again since: a later migration deals with it
        f = model._meta.fields[self.name]
        have = columns(table)
        if f.column not in have:
            return
        failed: list[BaseException] = []

        def change(value: Any) -> Any:
            try:
                return convert_value(f, value, self.convert)
            except Exception as exc:     # sqlite3 hides what a function raised
                failed.append(exc)
                raise

        with db.connection.lock:
            db.connection.get().create_function("mobix_convert", 1, change)
            try:
                rebuild(table, {**have, f.column: f.ddl()}, {f.column: f"mobix_convert({_q(f.column)})"})
            except Exception as exc:
                if failed:
                    raise failed[0] from exc
                raise
            finally:
                db.connection.get().create_function("mobix_convert", 1, None)


def convert_value(f: Any, value: Any, convert: Callable[[Any], Any] | None = None) -> Any:
    """One value from the database, for a column of the field ``f``."""
    if convert is not None:
        value = f.to_db(convert(value))
    elif value is not None:
        try:
            if f.sql_type == "INTEGER" and isinstance(value, str):
                word = value.strip().lower()
                value = {"true": 1, "yes": 1, "on": 1, "false": 0, "no": 0, "off": 0}.get(word, word)
                value = int(value) if re.fullmatch(r"[+-]?\d+", str(value)) else int(float(value))
            elif f.sql_type == "INTEGER":
                value = int(value)
            elif f.sql_type == "REAL":
                value = float(value)
            elif not isinstance(value, str):
                value = str(value)
            if type(f).from_db is not db.Field.from_db:
                f.from_db(value)                         # a date must read as a date later
            if isinstance(f, db.CharField):
                value = value[:f.max_length]
        except (ValueError, TypeError, OverflowError):
            value = None
    if value is None and not f.null:
        value = f.to_db(f.get_default())
        if value is None:
            value = {"INTEGER": 0, "REAL": 0.0}.get(f.sql_type, "")
    return value


class RenameModel(Operation):
    """The model has a new name; its table and the links to it move along."""

    def __init__(self, old: str, new: str) -> None:
        self.old, self.new = old, new

    def _args(self) -> list[Any]:
        return [self.old, self.new]

    def run(self, app: str) -> None:
        old = _table(app, self.old)
        if old is None:
            return
        model = next((m for m in _models(app) if m.__name__.lower() == self.new.lower()), None)
        new = model._meta.table if model else (app + "_" if app else "") + self.new.lower()
        if old == new:
            return
        ex = db.connection.execute
        for index in ex(f"PRAGMA index_list({_q(old)})"):
            if index["origin"] == "c" and index["name"].startswith(f"idx_{old}_"):
                ex(f"DROP INDEX {_q(index['name'])}")
        if new in tables():       # the app already ran with the new name
            if ex(f"SELECT 1 FROM {_q(new)} LIMIT 1").fetchone() is None:
                ex(f"DROP TABLE {_q(new)}")
            else:
                both = ", ".join(_q(c) for c in columns(old) if c in columns(new))
                ex(f"INSERT OR IGNORE INTO {_q(new)} ({both}) SELECT {both} FROM {_q(old)}")
                ex(f"DROP TABLE {_q(old)}")
                _sync_renamed(old, table=new)
                return
        ex(f"ALTER TABLE {_q(old)} RENAME TO {_q(new)}")
        _sync_renamed(old, table=new)


class DeleteModel(Operation):
    """The model's table and everything in it are deleted."""

    def __init__(self, name: str) -> None:
        self.name = name

    def _args(self) -> list[Any]:
        return [self.name]

    def run(self, app: str) -> None:
        table = _table(app, self.name)
        if table is not None:
            db.connection.execute(f"DROP TABLE {_q(table)}")


class RunPython(Operation):
    """Your own function, with your models: move or fill data."""

    def __init__(self, function: Callable[[], Any]) -> None:
        self.function = function

    def _args(self) -> list[Any]:
        return [self.function]

    def run(self, app: str) -> None:
        add_missing(list(db.registry.values()))     # so the models work as they are now
        self.function()


class RunSQL(Operation):
    """Your own SQL: one statement, or a list of them."""

    def __init__(self, sql: str | list[str]) -> None:
        self.sql = [sql] if isinstance(sql, str) else list(sql)

    def _args(self) -> list[Any]:
        return [self.sql]

    def run(self, app: str) -> None:
        add_missing(list(db.registry.values()))
        for sql in self.sql:
            db.connection.execute(sql)


class Migration:
    operations: list[Operation] = []


def _sync_renamed(name: str, table: str | None = None, old: str = "", new: str = "") -> None:
    """Changes that mobix.sync has not sent yet keep their place under the new name."""
    if "mobix_sync_changes" not in tables():
        return
    if table:
        db.connection.execute("UPDATE OR REPLACE mobix_sync_changes SET tbl=? WHERE tbl=?", [table, name])
        db.connection.execute("UPDATE OR REPLACE mobix_sync_map SET tbl=? WHERE tbl=?", [table, name])
    else:
        db.connection.execute("UPDATE OR REPLACE mobix_sync_changes SET col=? WHERE tbl=? AND col=?", [new, name, old])


# --------------------------------------------------------------------------
# Finding and running them
# --------------------------------------------------------------------------

def app_of(model: Any) -> str | None:
    """The label of the app a model belongs to ("" for a models.py without apps, None for Mobix's own)."""
    module = model.__module__
    if module.startswith("mobix.") or module == "mobix":
        return None
    return module[: -len(".models")].replace(".", "_") if module.endswith(".models") else ""


def folders() -> dict[str, Path]:
    """app label -> its migrations folder (which may not exist)."""
    from . import apps

    out = {}
    for cfg in apps.registry.values():
        path = getattr(cfg.module, "__path__", None)
        if path and not cfg.name.startswith("mobix"):
            out[cfg.name.replace(".", "_")] = Path(list(path)[0]) / "migrations"
    flat = sys.modules.get(settings.MODELS_MODULE)
    if getattr(flat, "__file__", None):
        out[""] = Path(flat.__file__).parent / "migrations"       # type: ignore[union-attr, arg-type]
    return out


def files(folder: Path) -> list[Path]:
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".py") and n[0] not in "_.")
    except OSError:
        return []
    return [folder / n for n in names]


def load(path: Path, app: str) -> Migration:
    import importlib.util

    # Read from the file each time (not sys.modules), so an edit counts at once while you develop.
    spec = importlib.util.spec_from_file_location(f"mobix_migration_{app}_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls = getattr(module, "Migration", None)
    if cls is None:
        raise MigrationError(f"{path} has no class Migration")
    return cls()


def applied() -> set[tuple[str, str]]:
    if TABLE not in tables():
        return set()
    return {(r["app"], r["name"]) for r in db.connection.execute(f"SELECT app, name FROM {TABLE}")}


def status() -> list[tuple[str, str, bool]]:
    """(app, migration, already run) of every migration file."""
    done = applied()
    return [(app, f.stem, (app, f.stem) in done) for app, folder in folders().items() for f in files(folder)]


def run_pending() -> list[str]:
    """Run the migrations this database hasn't had yet. Called by ``db.migrate()``."""
    found = {app: names for app, folder in folders().items() if (names := files(folder))}
    if not found:
        return []
    done = applied()
    waiting = [(app, f) for app, names in found.items() for f in names if (app, f.stem) not in done]
    if not waiting:
        return []
    ex = db.connection.execute
    ex(f"CREATE TABLE IF NOT EXISTS {TABLE} (app TEXT NOT NULL, name TEXT NOT NULL, applied TEXT NOT NULL, "
       "PRIMARY KEY (app, name))")
    have = tables()
    now = _dt.datetime.now().isoformat(timespec="seconds")
    # A new install: none of the app's tables is there, so they are made from the models as they are today.
    old = {app for app in found if any(a == app for a, _ in done) or _has_tables(app, have)}
    changes, run = [], []
    for app, f in waiting:
        if app in old:
            run.append((app, f))
        else:
            ex(f"INSERT OR REPLACE INTO {TABLE} VALUES (?, ?, ?)", [app, f.stem, now])
    if run:
        _backup()
    for app, f in run:
        label = f"{app + '.' if app else ''}{f.stem}"
        with _foreign_keys_off():
            before = len(ex("PRAGMA foreign_key_check").fetchall())
            try:
                with db.atomic():
                    for op in load(f, app).operations:
                        op.run(app)
                    if len(ex("PRAGMA foreign_key_check").fetchall()) > before:
                        raise MigrationError("it leaves rows that point to rows which are gone (ForeignKey)")
                    ex(f"INSERT OR REPLACE INTO {TABLE} VALUES (?, ?, ?)", [app, f.stem, now])
            except Exception as exc:
                raise MigrationError(f"Migration {label} failed, nothing was changed by it: "
                                     f"{type(exc).__name__}: {exc}") from exc
        changes.append(f"Migrated {label}")
    return changes


def _has_tables(app: str, have: set[str]) -> bool:
    if any(m._meta.table in have for m in _models(app)):
        return True
    return bool(app) and any(t.startswith(app + "_") for t in have)     # all its models were renamed


def _backup() -> None:
    """On your computer: a copy of the database before a migration changes it (db.sqlite3.before-migrate).

    Not on a phone: there the transaction protects the data, and a second copy would only take space.
    """
    import sqlite3

    path = db.connection.path
    if path == ":memory:" or os.environ.get("MOBIX_DATA_DIR") or os.environ.get("MOBIX_TEST"):
        return
    try:
        copy = sqlite3.connect(path + ".before-migrate")
        with db.connection.lock:
            db.connection.get().backup(copy)
        copy.close()
    except (sqlite3.Error, OSError):
        log.warning("No copy of the database was made before migrating", exc_info=True)


# --------------------------------------------------------------------------
# makemigrations
# --------------------------------------------------------------------------

def _describe_models() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for table, m in sorted(db.registry.items()):
        app = app_of(m)
        if app is None:
            continue
        out[table] = {"app": app, "model": m.__name__, "columns": {
            f.column: {"field": name, "kind": type(f).__name__, "sql": f.sql_type, "null": bool(f.null),
                       "unique": bool(f.unique)}
            for name, f in m._meta.fields.items() if name != "id"}}
    return out


def _describe_database(now: dict[str, Any]) -> dict[str, Any]:
    """Without mobix-schema.json: the database on this computer still has the columns that left the models."""
    out: dict[str, Any] = {}
    labels = sorted((a for a in folders() if a), key=len, reverse=True)
    for table in tables():
        known = now.get(table)
        app = known["app"] if known else next((a for a in labels if table.startswith(a + "_")), None)
        if app is None:
            continue
        cols = {}
        for c in db.connection.execute(f"PRAGMA table_info({_q(table)})"):
            if c["pk"]:
                continue
            mine = known["columns"].get(c["name"]) if known else None
            cols[c["name"]] = {"field": mine["field"] if mine else c["name"], "sql": c["type"], "kind": None,
                               "null": mine["null"] if mine else not c["notnull"],
                               "unique": mine["unique"] if mine else False}
        out[table] = {"app": app, "model": known["model"] if known else table[len(app) + 1:], "columns": cols}
    return out


def schema_file() -> Path:
    return Path(os.environ.get("MOBIX_PROJECT_DIR") or os.getcwd()) / SCHEMA_FILE


def _before(now: dict[str, Any]) -> dict[str, Any]:
    written = {(app, f.stem): f for app, folder in folders().items() for f in files(folder)}
    try:
        saved = json.loads(schema_file().read_text("utf-8"))
        state, known = saved["tables"], {tuple(n.split("/")) for n in saved["migrations"]}
    except (OSError, ValueError, KeyError):
        state, known = _describe_database(now), applied()
    for (app, name), f in written.items():         # written by hand since then: nothing to ask about those
        if (app, name) not in known:
            for op in load(f, app).operations:
                _foresee(state, now, app, op)
    return state


def _foresee(state: dict[str, Any], now: dict[str, Any], app: str, op: Operation) -> None:
    """Change the described tables the way ``op`` will change the real ones."""
    model = getattr(op, "model", None) or getattr(op, "name", None) or getattr(op, "old", None)
    table = next((t for t, d in state.items() if d["app"] == app and d["model"].lower() == str(model).lower()), None)
    if table is None:
        return
    cols = state[table]["columns"]
    if isinstance(op, RemoveField):
        cols.pop(_find(cols, op.name), None)
    elif isinstance(op, DeleteModel):
        del state[table]
    elif isinstance(op, RenameModel):
        new = next((t for t, d in now.items() if d["app"] == app and d["model"].lower() == op.new.lower()), None)
        if new:
            state[new] = {**state.pop(table), "model": now[new]["model"]}
    elif isinstance(op, (RenameField, AlterField)):
        old = _find(cols, op.old if isinstance(op, RenameField) else op.name)
        if old is None:
            return
        was = cols.pop(old)
        if isinstance(op, RenameField):
            new = f"{op.new}_id" if old == f"{op.old}_id" and not op.new.endswith("_id") else op.new
            cols[new] = {**was, "field": op.new}
        else:
            cols[old] = now.get(table, state[table])["columns"].get(old, was)


def save_schema() -> None:
    """Remember the models as they are: the next makemigrations compares with this."""
    names = sorted(f"{app}/{f.stem}" for app, folder in folders().items() for f in files(folder))
    text = json.dumps({"about": "Written by mobix (makemigrations and build). Keep it in git.",
                       "migrations": names, "tables": _describe_models()}, indent=1, ensure_ascii=False) + "\n"
    f = schema_file()
    if not f.exists() or f.read_text("utf-8") != text:
        f.write_text(text, "utf-8")


def detect(ask: Callable[[str, str], bool]) -> dict[str, list[Operation]]:
    """What changed in the models, as operations per app. ``ask(question, key)`` answers yes or no;
    the key says the same for a program: ``rename notes.Note.title=name``, ``remove notes.Note.title``."""
    now = _describe_models()
    before = _before(now)
    out: dict[str, list[Operation]] = {}
    add = lambda app, op: out.setdefault(app, []).append(op)  # noqa: E731
    label = lambda t: (t["app"] + "." if t["app"] else "") + t["model"]  # noqa: E731

    new_tables = [t for t in now if t not in before or not before[t]["columns"]]
    if not schema_file().exists():       # made by the app that already ran with the new name, and still empty
        gone_apps = {before[t]["app"] for t in before if t not in now}
        new_tables = [t for t in now if now[t]["app"] in gone_apps and
                      (t not in tables() or db.connection.execute(f"SELECT 1 FROM {_q(t)} LIMIT 1").fetchone() is None)]
    pairs = [(t, t) for t in before if t in now]
    for table in [t for t in before if t not in now]:
        old = before[table]
        for candidate in new_tables:
            new = now[candidate]
            same = set(old["columns"]) & set(new["columns"])
            if new["app"] == old["app"] and (same or not old["columns"]) and ask(
                    f"Did you rename the model {label(old)} to {new['model']}?", f"rename {label(old)}={new['model']}"):
                add(old["app"], RenameModel(old["model"], new["model"]))
                new_tables.remove(candidate)
                pairs = [p for p in pairs if p[1] != candidate] + [(table, candidate)]
                break
        else:
            if ask(f"The model {label(old)} is gone. Delete its table and all its data from people's phones?",
                   f"remove {label(old)}"):
                add(old["app"], DeleteModel(old["model"]))

    for was, table in pairs:
        old, new = before[was], now[table]
        name = new["model"].lower()
        # A column that came with the new name but is known already (no mobix-schema.json) counts as new too.
        fresh = [c for c in new["columns"] if c not in old["columns"]]
        gone = [c for c in old["columns"] if c not in new["columns"]]
        if gone and not schema_file().exists():
            fresh = [c for c in new["columns"] if c not in old["columns"] or _unused(table, c)]
        for c in gone:
            col = old["columns"][c]
            field = col["field"][:-3] if col["kind"] is None and c.endswith("_id") else col["field"]
            for candidate in fresh:
                target = new["columns"][candidate]
                if target["sql"] == col["sql"] and (c.endswith("_id") == candidate.endswith("_id")) and ask(
                        f"Did you rename {label(new)}.{field} to {target['field']}?",
                        f"rename {label(new)}.{field}={target['field']}"):
                    add(new["app"], RenameField(name, field, target["field"]))
                    fresh.remove(candidate)
                    break
            else:
                if ask(f"{label(new)}.{field} is gone. Delete it and its data from people's phones?",
                       f"remove {label(new)}.{field}"):
                    add(new["app"], RemoveField(name, field))
        for c, target in new["columns"].items():
            col = old["columns"].get(c)
            if col is None:
                continue
            kind = col["kind"] is not None and col["kind"] != target["kind"] and {col["kind"], target["kind"]} != \
                {"CharField", "TextField"}
            if col["sql"] != target["sql"] or kind or (col["null"] and not target["null"]) or \
                    col["unique"] != target["unique"]:
                add(new["app"], AlterField(name, target["field"]))
    return out


def _unused(table: str, column: str) -> bool:
    """No row has anything but the default in this column."""
    if table not in tables():
        return True
    info = next((r for r in db.connection.execute(f"PRAGMA table_info({_q(table)})") if r["name"] == column), None)
    if info is None:
        return True
    default = f" AND {_q(column)} != {info['dflt_value']}" if info["dflt_value"] is not None else ""
    return db.connection.execute(f"SELECT 1 FROM {_q(table)} WHERE {_q(column)} IS NOT NULL{default} LIMIT 1").fetchone() is None


def write(app: str, operations: list[Operation], name: str | None = None) -> Path:
    """Write the next numbered migration file of ``app``."""
    folder = folders()[app]
    folder.mkdir(exist_ok=True)
    init = folder / "__init__.py"
    if not init.exists():
        init.write_text("", "utf-8")
    numbers = [int(m.group(1)) for f in files(folder) if (m := re.match(r"(\d+)_", f.name))]
    if not name:
        first = operations[0] if operations else None
        name = {RenameField: lambda o: f"rename_{o.old}_to_{o.new}", RemoveField: lambda o: f"remove_{o.name}",
                AlterField: lambda o: f"alter_{o.name}", RenameModel: lambda o: f"rename_{o.old}_to_{o.new}",
                DeleteModel: lambda o: f"delete_{o.name}"}.get(type(first), lambda o: "custom")(first)
        if len(operations) > 1:
            name += f"_and_{len(operations) - 1}_more"
    slug = re.sub(r"\W+", "_", name).strip("_").lower()
    f = folder / f"{max(numbers, default=0) + 1:04d}_{slug}.py"
    body = "".join(f"        {op!r},\n" for op in operations)
    if not operations:
        body = ("        # migrations.RenameField(\"note\", \"title\", \"name\"),\n"
                "        # migrations.RunPython(my_function),\n")
    f.write_text(f'from mobix import migrations\n\n\nclass Migration(migrations.Migration):\n    operations = [\n{body}    ]\n',
                 "utf-8")
    return f


def pending_questions() -> list[str]:
    """What makemigrations would ask or write now (``mobix build`` warns with this)."""
    asked: list[str] = []

    def ask(question: str, key: str) -> bool:
        if key.startswith("remove "):
            asked.append(f"{key[7:]} is gone from your models")
        return False
    found = detect(ask)
    return asked + [repr(op) for ops in found.values() for op in ops]


def report(changes: dict[str, list[Operation]]) -> list[str]:
    """In words, for the terminal."""
    out = []
    for ops in changes.values():
        for op in ops:
            if isinstance(op, RenameField):
                out.append(f"rename {op.model}.{op.old} to {op.new}")
            elif isinstance(op, RemoveField):
                out.append(f"delete {op.model}.{op.name} and its data")
            elif isinstance(op, AlterField):
                out.append(f"change the type or options of {op.model}.{op.name} (a value that can't be converted "
                           "becomes the default)")
            elif isinstance(op, RenameModel):
                out.append(f"rename the model {op.old} to {op.new}")
            elif isinstance(op, DeleteModel):
                out.append(f"delete the model {op.name} and its data")
    return out
