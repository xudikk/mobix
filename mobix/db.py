"""A small Django-style ORM over SQLite.

    from mobix import db

    class Note(db.Model):
        title = db.CharField(max_length=200)
        done = db.BooleanField(default=False)
        created = db.DateTimeField(auto_now_add=True)

    Note.objects.create(title="Buy milk")
    Note.objects.filter(done=False).order_by("-created")

Tables are created and new columns are added automatically when the app
starts (``mobix migrate`` does the same by hand). There are no migration
files to write: removing or renaming a column is not automatic yet.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import threading
from typing import Any, Iterator

from .conf import data_dir, settings

__all__ = [
    "Model", "Field", "AutoField", "CharField", "TextField", "IntegerField",
    "FloatField", "BooleanField", "DateField", "DateTimeField", "JSONField", "ForeignKey",
    "QuerySet", "connection", "migrate", "registry", "atomic", "DoesNotExist",
    "MultipleObjectsReturned",
]


class DoesNotExist(Exception):
    pass


class MultipleObjectsReturned(Exception):
    pass


# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------


class Connection:
    """One shared SQLite connection, safe to use from the UI and worker threads."""

    def __init__(self) -> None:
        self._conn: sqlite3.Connection | None = None
        self._path: str | None = None
        self.lock = threading.RLock()

    @property
    def path(self) -> str:
        if self._path is None:
            name = settings.DATABASE
            if name != ":memory:" and os.path.isabs(name) and (os.environ.get("MOBIX_DATA_DIR") or os.environ.get("FLET_APP_STORAGE_DATA")):
                name = os.path.basename(name)  # on the phone: BASE_DIR / "db.sqlite3" goes to the app's data folder
            self._path = name if name == ":memory:" or os.path.isabs(name) else os.path.join(data_dir(), name)
        return self._path

    def use(self, path: str) -> None:
        """Point the ORM at another database file (or ``":memory:"``)."""
        self.close()
        self._path = path
        try:
            from . import storage
            storage._reset_cache()
        except ImportError:
            pass

    def get(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
            self._conn.row_factory = sqlite3.Row
            for pragma in ("foreign_keys = ON", "journal_mode = WAL", "synchronous = NORMAL",
                           "temp_store = MEMORY", "cache_size = -8000"):
                self._conn.execute(f"PRAGMA {pragma}")
        return self._conn

    def executemany(self, sql: str, rows: list) -> sqlite3.Cursor:
        with self.lock:
            return self.get().executemany(sql, rows)

    def execute(self, sql: str, params: tuple | list = ()) -> "Result":
        """Run one statement and read its rows while holding the lock.

        One sqlite3 connection is shared by the UI thread and background work (request.background,
        WebSocket listeners). Reading a cursor's rows after the lock was released let another
        thread's statement run on the same connection in between, and a row could come back as
        None (a storage.get() failed with "JSON object must be str, not NoneType").
        """
        with self.lock:
            return Result(self.get().execute(sql, params))

    def close(self) -> None:
        with self.lock:
            if self._conn is not None:
                self._conn.close()
            self._conn = None
            self._path = None


class Result:
    """A statement's rows, read in full while the connection was locked (a cursor that is safe to keep)."""

    __slots__ = ("_rows", "_next", "rowcount", "lastrowid", "description")

    def __init__(self, cursor: sqlite3.Cursor) -> None:
        self.description = cursor.description
        self._rows = cursor.fetchall() if cursor.description is not None else []
        self._next = 0
        self.rowcount = cursor.rowcount
        self.lastrowid = cursor.lastrowid

    def fetchone(self) -> Any:
        if self._next >= len(self._rows):
            return None
        self._next += 1
        return self._rows[self._next - 1]

    def fetchall(self) -> list:
        rest, self._next = self._rows[self._next:], len(self._rows)
        return rest

    def __iter__(self) -> Iterator[Any]:
        return iter(self.fetchall())


connection = Connection()


class atomic:
    """Run a block in one transaction: all of it is saved, or none of it.

        with db.atomic():
            for row in rows:
                Item.objects.create(**row)

    Also much faster for many writes (one disk sync instead of one per row).
    Nested blocks use savepoints.
    """

    _depth = 0

    def __enter__(self) -> "atomic":
        connection.lock.acquire()
        conn = connection.get()
        self.name = f"mobix_sp{atomic._depth}"
        conn.execute("BEGIN" if atomic._depth == 0 else f"SAVEPOINT {self.name}")
        atomic._depth += 1
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        atomic._depth -= 1
        conn = connection.get()
        try:
            if atomic._depth == 0:
                conn.execute("ROLLBACK" if exc_type else "COMMIT")
            elif exc_type:
                conn.execute(f"ROLLBACK TO {self.name}")
                conn.execute(f"RELEASE {self.name}")
            else:
                conn.execute(f"RELEASE {self.name}")
        finally:
            connection.lock.release()


# --------------------------------------------------------------------------
# Fields
# --------------------------------------------------------------------------

_NOT_SET = object()


class Field:
    sql_type = "TEXT"

    def __init__(self, *, default: Any = _NOT_SET, null: bool = False, unique: bool = False,
                 primary_key: bool = False, verbose_name: str | None = None, db_index: bool = False,
                 blank: bool = False) -> None:
        self.db_index = db_index
        self.blank = blank  # forms may leave it empty (like Django's blank=True)
        self.default = default
        self.null = null
        self.unique = unique
        self.primary_key = primary_key
        self.verbose_name = verbose_name
        self.name = ""  # set by ModelBase
        self.model: type[Model] | None = None

    @property
    def column(self) -> str:
        return self.name

    def get_default(self) -> Any:
        if self.default is _NOT_SET:
            return None
        return self.default() if callable(self.default) else self.default

    def to_db(self, value: Any) -> Any:
        return value

    def from_db(self, value: Any) -> Any:
        return value

    def ddl(self) -> str:
        parts = [f'"{self.column}"', self.sql_type]
        if self.primary_key:
            parts.append("PRIMARY KEY")
        if not self.null and not self.primary_key:
            parts.append("NOT NULL")
            default = self.get_default()
            if default is not None:
                parts.append(f"DEFAULT {_sql_literal(self.to_db(default))}")
        if self.unique:
            parts.append("UNIQUE")
        return " ".join(parts)


class AutoField(Field):
    sql_type = "INTEGER"

    def __init__(self) -> None:
        super().__init__(primary_key=True, null=True)

    converts = False

    def ddl(self) -> str:
        return f'"{self.column}" INTEGER PRIMARY KEY AUTOINCREMENT'


class CharField(Field):
    def __init__(self, max_length: int = 255, **kw: Any) -> None:
        kw.setdefault("default", "")
        super().__init__(**kw)
        self.max_length = max_length

    def to_db(self, value: Any) -> Any:
        if value is None:
            return None
        value = str(value)
        if len(value) > self.max_length:
            raise ValueError(f"{self.name}: longer than {self.max_length} characters")
        return value


class TextField(Field):
    def __init__(self, **kw: Any) -> None:
        kw.setdefault("default", "")
        super().__init__(**kw)


class IntegerField(Field):
    sql_type = "INTEGER"

    def to_db(self, value: Any) -> Any:
        return None if value is None else int(value)


class FloatField(Field):
    sql_type = "REAL"

    def to_db(self, value: Any) -> Any:
        return None if value is None else float(value)


class BooleanField(Field):
    sql_type = "INTEGER"

    def __init__(self, **kw: Any) -> None:
        kw.setdefault("default", False)
        super().__init__(**kw)

    def to_db(self, value: Any) -> Any:
        return None if value is None else int(bool(value))

    def from_db(self, value: Any) -> Any:
        return None if value is None else bool(value)


class DateField(Field):
    """A day without a time: ``due = db.DateField(null=True)``. Reads and writes ``datetime.date``."""

    def to_db(self, value: Any) -> Any:
        if isinstance(value, _dt.datetime):
            value = value.date()
        if isinstance(value, _dt.date):
            return value.isoformat()
        return _dt.date.fromisoformat(value).isoformat() if value else None

    def from_db(self, value: Any) -> Any:
        return _dt.date.fromisoformat(value) if isinstance(value, str) and value else value or None


class DateTimeField(Field):
    def __init__(self, auto_now: bool = False, auto_now_add: bool = False, **kw: Any) -> None:
        if auto_now or auto_now_add:
            kw.setdefault("null", True)
        super().__init__(**kw)
        self.auto_now = auto_now
        self.auto_now_add = auto_now_add

    def to_db(self, value: Any) -> Any:
        if isinstance(value, _dt.datetime):
            return value.isoformat(timespec="seconds")
        return value

    def from_db(self, value: Any) -> Any:
        if isinstance(value, str):
            return _dt.datetime.fromisoformat(value)
        return value


class JSONField(Field):
    def to_db(self, value: Any) -> Any:
        return None if value is None else json.dumps(value, ensure_ascii=False)

    def from_db(self, value: Any) -> Any:
        return None if value is None else json.loads(value)


class ForeignKey(Field):
    """Link to another model. ``note.folder`` returns the object, ``note.folder_id`` the id."""

    sql_type = "INTEGER"

    def __init__(self, to: type[Model], on_delete: str = "CASCADE", **kw: Any) -> None:
        super().__init__(**kw)
        self.to = to
        self.on_delete = on_delete.upper()

    @property
    def column(self) -> str:
        return f"{self.name}_id"

    def to_db(self, value: Any) -> Any:
        if isinstance(value, Model):
            return value.pk
        return value

    def ddl(self) -> str:
        null = "" if self.null else " NOT NULL"
        return (f'"{self.column}" INTEGER{null} REFERENCES "{self.to._meta.table}"("id") '
                f"ON DELETE {self.on_delete.replace('_', ' ')}")


def _sql_literal(value: Any) -> str:
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


# --------------------------------------------------------------------------
# Query building
# --------------------------------------------------------------------------

_LOOKUPS = {
    "exact": "= ?", "ne": "!= ?", "gt": "> ?", "gte": ">= ?", "lt": "< ?", "lte": "<= ?",
    "contains": "LIKE ?", "icontains": "LIKE ? COLLATE NOCASE", "startswith": "LIKE ?",
    "in": "IN", "isnull": "IS NULL",
}


class QuerySet:
    def __init__(self, model: type[Model]) -> None:
        self.model = model
        self._where: list[tuple[str, list[Any]]] = []
        self._order: list[str] = []
        self._limit: int | None = None
        self._offset: int = 0
        self._related: list[str] = []

    # -- chaining --------------------------------------------------------
    def _clone(self) -> QuerySet:
        qs = QuerySet(self.model)
        qs._where = list(self._where)
        qs._order = list(self._order)
        qs._limit, qs._offset = self._limit, self._offset
        qs._related = list(self._related)
        return qs

    def select_related(self, *names: str) -> QuerySet:
        """Load these ForeignKeys for all rows in one extra query (avoids N+1 queries)."""
        qs = self._clone()
        for n in names:
            if not isinstance(self.model._meta.get_field(n), ForeignKey):
                raise ValueError(f"'{n}' is not a ForeignKey of {self.model.__name__}")
            qs._related.append(n)
        return qs

    def _conditions(self, kwargs: dict[str, Any]) -> list[tuple[str, list[Any]]]:
        out = []
        for key, value in kwargs.items():
            name, _, lookup = key.partition("__")
            lookup = lookup or "exact"
            if lookup not in _LOOKUPS:
                raise ValueError(f"Unknown lookup '{lookup}' in {key}")
            field = self.model._meta.get_field("id" if name == "pk" else name)
            col = f'"{field.column}"'
            if lookup == "in":
                values = [field.to_db(v) for v in value]
                if not values:
                    out.append(("0", []))
                    continue
                out.append((f"{col} IN ({', '.join('?' * len(values))})", values))
            elif lookup == "isnull":
                out.append((f"{col} IS NULL" if value else f"{col} IS NOT NULL", []))
            elif value is None and lookup == "exact":
                out.append((f"{col} IS NULL", []))
            elif lookup in ("contains", "icontains"):
                out.append((f"{col} {_LOOKUPS[lookup]}", [f"%{value}%"]))
            elif lookup == "startswith":
                out.append((f"{col} {_LOOKUPS[lookup]}", [f"{value}%"]))
            else:
                out.append((f"{col} {_LOOKUPS[lookup]}", [field.to_db(value)]))
        return out

    def filter(self, **kwargs: Any) -> QuerySet:
        qs = self._clone()
        qs._where.extend(self._conditions(kwargs))
        return qs

    def exclude(self, **kwargs: Any) -> QuerySet:
        qs = self._clone()
        for sql, params in self._conditions(kwargs):
            qs._where.append((f"NOT ({sql})", params))
        return qs

    def order_by(self, *fields: str) -> QuerySet:
        qs = self._clone()
        qs._order = []
        for f in fields:
            desc = f.startswith("-")
            name = f.lstrip("-")
            col = self.model._meta.get_field("id" if name == "pk" else name).column
            qs._order.append(f'"{col}" {"DESC" if desc else "ASC"}')
        return qs

    def all(self) -> QuerySet:
        return self._clone()

    # -- SQL -------------------------------------------------------------
    def _where_sql(self) -> tuple[str, list[Any]]:
        if not self._where:
            return "", []
        params: list[Any] = []
        for _, p in self._where:
            params.extend(p)
        return " WHERE " + " AND ".join(f"({s})" for s, _ in self._where), params

    def _select_sql(self) -> tuple[str, list[Any]]:
        where, params = self._where_sql()
        sql = f'SELECT * FROM "{self.model._meta.table}"{where}'
        order = self._order or ([] if not self.model._meta.ordering else
                                self.order_by(*self.model._meta.ordering)._order)
        if order:
            sql += " ORDER BY " + ", ".join(order)
        if self._limit is not None or self._offset:
            sql += f" LIMIT {self._limit if self._limit is not None else -1} OFFSET {self._offset}"
        return sql, params

    # -- evaluation ------------------------------------------------------
    def __iter__(self) -> Iterator[Model]:
        sql, params = self._select_sql()
        rows = connection.execute(sql, params).fetchall()
        from_row = self.model._from_row
        objs = [from_row(r) for r in rows]
        for name in self._related:
            f = self.model._meta.fields[name]
            ids = {o.__dict__[f.column] for o in objs if o.__dict__.get(f.column) is not None}
            related = {r.pk: r for r in f.to.objects.filter(pk__in=list(ids))} if ids else {}
            for o in objs:
                o.__dict__[f"_{name}_cache"] = related.get(o.__dict__.get(f.column))
        return iter(objs)

    def __len__(self) -> int:
        return len(list(iter(self)))

    def __bool__(self) -> bool:
        return self.exists()

    def __getitem__(self, item: int | slice) -> Any:
        if isinstance(item, slice):
            if item.step not in (None, 1):
                raise ValueError("Slices with a step are not supported")
            qs = self._clone()
            start = item.start or 0
            qs._offset = self._offset + start
            if item.stop is not None:
                qs._limit = max(item.stop - start, 0)
            return qs
        rows = list(self[item:item + 1])
        if not rows:
            raise IndexError(item)
        return rows[0]

    def __repr__(self) -> str:
        return f"<QuerySet {list(self)!r}>"

    def count(self) -> int:
        where, params = self._where_sql()
        return connection.execute(f'SELECT COUNT(*) FROM "{self.model._meta.table}"{where}', params).fetchone()[0]

    def exists(self) -> bool:
        where, params = self._where_sql()
        sql = f'SELECT 1 FROM "{self.model._meta.table}"{where} LIMIT 1'
        return connection.execute(sql, params).fetchone() is not None

    def first(self) -> Model | None:
        rows = list(self[:1])
        return rows[0] if rows else None

    def get(self, **kwargs: Any) -> Model:
        rows = list(self.filter(**kwargs)[:2])
        if not rows:
            raise self.model.DoesNotExist(f"{self.model.__name__} matching {kwargs} does not exist")
        if len(rows) > 1:
            raise self.model.MultipleObjectsReturned(f"More than one {self.model.__name__} matches {kwargs}")
        return rows[0]

    def create(self, **kwargs: Any) -> Model:
        obj = self.model(**kwargs)
        obj.save()
        return obj

    def get_or_create(self, defaults: dict[str, Any] | None = None, **kwargs: Any) -> tuple[Model, bool]:
        try:
            return self.get(**kwargs), False
        except self.model.DoesNotExist:
            return self.create(**{**kwargs, **(defaults or {})}), True

    def update(self, **kwargs: Any) -> int:
        sets, params = [], []
        for k, v in kwargs.items():
            f = self.model._meta.get_field(k)
            sets.append(f'"{f.column}" = ?')
            params.append(f.to_db(v))
        where, wparams = self._where_sql()
        cur = connection.execute(f'UPDATE "{self.model._meta.table}" SET {", ".join(sets)}{where}', params + wparams)
        return cur.rowcount

    def delete(self) -> int:
        where, params = self._where_sql()
        return connection.execute(f'DELETE FROM "{self.model._meta.table}"{where}', params).rowcount

    def values(self, *fields: str) -> list[dict[str, Any]]:
        return [o.to_dict(*fields) for o in self]

    def values_list(self, *fields: str, flat: bool = False) -> list[Any]:
        """Just the columns, without building model objects (fast)."""
        if flat and len(fields) != 1:
            raise ValueError("flat=True needs exactly one field")
        fs = [self.model._meta.get_field("id" if n == "pk" else n) for n in fields]
        sql, params = self._select_sql()
        cols = ", ".join(f'"{f.column}"' for f in fs)
        sql = sql.replace("SELECT *", f"SELECT {cols}", 1)
        rows = connection.execute(sql, params).fetchall()
        if flat:
            f = fs[0]
            return [f.from_db(r[0]) for r in rows]
        return [tuple(f.from_db(v) for f, v in zip(fs, r)) for r in rows]

    def bulk_create(self, objs: list[Model], batch_size: int = 500) -> list[Model]:
        """Insert many objects in one transaction (ids are filled in)."""
        if not objs:
            return objs
        model = self.model
        fields = [f for n, f in model._meta.fields.items() if n != "id"]
        now = _dt.datetime.now().replace(microsecond=0)
        cols = ", ".join(f'"{f.column}"' for f in fields)
        sql = f'INSERT INTO "{model._meta.table}" ({cols}) VALUES ({", ".join("?" * len(fields))})'
        with atomic():
            for start in range(0, len(objs), batch_size):
                chunk = objs[start:start + batch_size]
                rows = []
                for o in chunk:
                    for f in fields:
                        if isinstance(f, DateTimeField) and (f.auto_now or f.auto_now_add):
                            o.__dict__[f.name] = now
                    rows.append([f.to_db(o.__dict__.get(f.column)) for f in fields])
                connection.executemany(sql, rows)
                last = connection.execute("SELECT last_insert_rowid()").fetchone()[0]
                for i, o in enumerate(chunk):
                    o.__dict__["id"] = last - len(chunk) + 1 + i
        return objs


class Manager:
    def __get__(self, instance: Any, owner: type[Model]) -> QuerySet:
        if instance is not None:
            raise AttributeError("Manager is only accessible from the model class")
        return QuerySet(owner)


# --------------------------------------------------------------------------
# Models
# --------------------------------------------------------------------------

registry: dict[str, type[Model]] = {}


class Options:
    def __init__(self, model: type[Model], fields: dict[str, Field], meta: Any) -> None:
        self.model = model
        self.fields = fields
        module = model.__module__
        prefix = ""
        if module.endswith(".models") and not module.startswith("mobix"):
            prefix = module[: -len(".models")].replace(".", "_") + "_"  # app models: shop_product
        self.table = getattr(meta, "db_table", None) or prefix + model.__name__.lower()
        self.ordering = list(getattr(meta, "ordering", []) or [])
        self.indexes = [list(i) if isinstance(i, (list, tuple)) else [i] for i in getattr(meta, "indexes", [])]
        # Only these fields change a value on the way out of SQLite.
        self.converting = [f for f in fields.values() if type(f).from_db is not Field.from_db]
        self.verbose_name = getattr(meta, "verbose_name", model.__name__)

    def get_field(self, name: str) -> Field:
        try:
            return self.fields[name]
        except KeyError:
            for f in self.fields.values():
                if f.column == name:
                    return f
            raise ValueError(f"{self.model.__name__} has no field '{name}'") from None


class ModelBase(type):
    def __new__(mcs, name: str, bases: tuple, attrs: dict[str, Any]):
        cls = super().__new__(mcs, name, bases, attrs)
        if not any(isinstance(b, ModelBase) for b in bases):
            return cls  # the Model base class itself
        fields: dict[str, Field] = {"id": AutoField()}
        for base in reversed(cls.__mro__[1:]):
            if hasattr(base, "_meta"):
                fields.update(base._meta.fields)
        for key, value in list(attrs.items()):
            if isinstance(value, Field):
                fields[key] = value
                delattr(cls, key)
        for key, f in fields.items():
            f.name, f.model = key, cls
        cls._meta = Options(cls, fields, attrs.get("Meta"))
        cls.objects = Manager()
        cls.DoesNotExist = type("DoesNotExist", (DoesNotExist,), {})
        cls.MultipleObjectsReturned = type("MultipleObjectsReturned", (MultipleObjectsReturned,), {})
        registry[cls._meta.table] = cls
        return cls


class Model(metaclass=ModelBase):
    _meta: Options
    objects: QuerySet

    def __init__(self, **kwargs: Any) -> None:
        for name, f in self._meta.fields.items():
            if isinstance(f, ForeignKey):
                if name in kwargs:
                    value = kwargs.pop(name)
                    self.__dict__[f.column] = f.to_db(value)
                    if isinstance(value, Model):
                        self.__dict__[f"_{name}_cache"] = value
                else:
                    self.__dict__[f.column] = kwargs.pop(f.column, f.get_default())
                continue
            if name == "id" and "pk" in kwargs:
                kwargs["id"] = kwargs.pop("pk")
            self.__dict__[name] = kwargs.pop(name) if name in kwargs else f.get_default()
        if kwargs:
            raise TypeError(f"{type(self).__name__} got unexpected field(s): {', '.join(kwargs)}")

    def __getattr__(self, item: str) -> Any:
        # Only called when normal lookup fails: resolve foreign keys lazily.
        f = type(self)._meta.fields.get(item)
        if isinstance(f, ForeignKey):
            cache = f"_{item}_cache"
            if cache not in self.__dict__:
                fk = self.__dict__.get(f.column)
                self.__dict__[cache] = None if fk is None else f.to.objects.get(pk=fk)
            return self.__dict__[cache]
        raise AttributeError(item)

    def __setattr__(self, key: str, value: Any) -> None:
        f = type(self)._meta.fields.get(key)
        if isinstance(f, ForeignKey):
            self.__dict__[f.column] = f.to_db(value)
            self.__dict__.pop(f"_{key}_cache", None)
            if isinstance(value, Model):
                self.__dict__[f"_{key}_cache"] = value
            return
        super().__setattr__(key, value)

    @property
    def pk(self) -> int | None:
        return self.__dict__.get("id")

    @classmethod
    def _from_row(cls, row: sqlite3.Row) -> Model:
        obj = cls.__new__(cls)
        d = dict(zip(row.keys(), row))
        for f in cls._meta.converting:
            if f.column in d:
                d[f.column] = f.from_db(d[f.column])
        obj.__dict__.update(d)
        return obj

    def save(self) -> None:
        now = _dt.datetime.now().replace(microsecond=0)
        cols, params = [], []
        for name, f in self._meta.fields.items():
            if name == "id":
                continue
            if isinstance(f, DateTimeField) and (f.auto_now or (f.auto_now_add and self.pk is None)):
                self.__dict__[name] = now
            cols.append(f.column)
            params.append(f.to_db(self.__dict__.get(f.column)))
        table = self._meta.table
        if self.pk is None:
            sql = f'INSERT INTO "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)}) VALUES ({", ".join("?" * len(cols))})'
            cur = connection.execute(sql, params)
            self.__dict__["id"] = cur.lastrowid
        else:
            sets = ", ".join(f'"{c}" = ?' for c in cols)
            connection.execute(f'UPDATE "{table}" SET {sets} WHERE "id" = ?', params + [self.pk])

    def delete(self) -> None:
        if self.pk is not None:
            connection.execute(f'DELETE FROM "{self._meta.table}" WHERE "id" = ?', [self.pk])
            self.__dict__["id"] = None

    def refresh_from_db(self) -> None:
        fresh = type(self).objects.get(pk=self.pk)
        self.__dict__.update(fresh.__dict__)

    def to_dict(self, *fields: str) -> dict[str, Any]:
        names = fields or tuple(self._meta.fields)
        return {n: self.__dict__.get(self._meta.get_field(n).column) for n in names}

    def __eq__(self, other: object) -> bool:
        return type(other) is type(self) and self.pk is not None and other.pk == self.pk

    def __hash__(self) -> int:
        return hash((type(self), self.pk))

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.pk}: {self}>"

    def __str__(self) -> str:
        for f in self._meta.fields.values():
            if isinstance(f, CharField):
                return str(self.__dict__.get(f.name))
        return f"{type(self).__name__} object ({self.pk})"


# --------------------------------------------------------------------------
# Auto-migration
# --------------------------------------------------------------------------


def migrate(models: list[type[Model]] | None = None, verbose: bool = False) -> list[str]:
    """Create missing tables and add missing columns. Returns what changed."""
    changes: list[str] = []
    for model in models or list(registry.values()):
        table = model._meta.table
        existing = {r["name"] for r in connection.execute(f'PRAGMA table_info("{table}")').fetchall()}
        if not existing:
            cols = ", ".join(f.ddl() for f in model._meta.fields.values())
            connection.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({cols})')
            changes.append(f"Created table {table}")
            continue
        for f in model._meta.fields.values():
            if f.column not in existing:
                ddl = f.ddl().replace(" UNIQUE", "")
                if not f.null and f.get_default() is None and not isinstance(f, ForeignKey):
                    ddl = ddl.replace(" NOT NULL", "")  # SQLite needs a default for NOT NULL
                connection.execute(f'ALTER TABLE "{table}" ADD COLUMN {ddl}')
                changes.append(f"Added column {table}.{f.column}")
    for model in models or list(registry.values()):
        table = model._meta.table
        wanted = [[f.name] for f in model._meta.fields.values() if f.db_index and not f.unique] + model._meta.indexes
        for names in wanted:
            cols = [model._meta.get_field(n).column for n in names]
            index = f"idx_{table}_{'_'.join(cols)}"
            exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", [index]).fetchone()
            if not exists:
                connection.execute(f'CREATE INDEX "{index}" ON "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)})')
                changes.append(f"Added index {index}")
    if verbose:
        for c in changes or ["No changes"]:
            print(f"  {c}")
    return changes
