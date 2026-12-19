"""Persistent key-value storage for small things: settings, flags, last opened tab.

    from mobix import storage

    storage.set("theme", "dark")
    storage.get("theme", "system")       # -> "dark", also after the app restarts
    storage.set("onboarding", {"done": True, "step": 3})
    storage.delete("theme")

Values can be anything JSON can hold. Data lives in the app's private SQLite
database, next to your models.
"""

from __future__ import annotations

import json
from typing import Any

from .db import connection

_TABLE = "mobix_kv"
_ready = False


def _ensure() -> None:
    global _ready
    if not _ready:
        connection.execute(f'CREATE TABLE IF NOT EXISTS "{_TABLE}" ("key" TEXT PRIMARY KEY, "value" TEXT NOT NULL)')
        _ready = True


def set(key: str, value: Any) -> None:  # noqa: A001  (mirrors dict-style naming)
    _ensure()
    connection.execute(f'INSERT INTO "{_TABLE}" ("key", "value") VALUES (?, ?) '
                       'ON CONFLICT("key") DO UPDATE SET "value" = excluded."value"',
                       [key, json.dumps(value, ensure_ascii=False)])


def get(key: str, default: Any = None) -> Any:
    _ensure()
    row = connection.execute(f'SELECT "value" FROM "{_TABLE}" WHERE "key" = ?', [key]).fetchone()
    return default if row is None else json.loads(row[0])


def delete(key: str) -> None:
    _ensure()
    connection.execute(f'DELETE FROM "{_TABLE}" WHERE "key" = ?', [key])


def all() -> dict[str, Any]:  # noqa: A001
    _ensure()
    return {k: json.loads(v) for k, v in connection.execute(f'SELECT "key", "value" FROM "{_TABLE}"')}


def _reset_cache() -> None:
    """For tests and database switches."""
    global _ready
    _ready = False
