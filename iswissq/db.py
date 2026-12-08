from __future__ import annotations

import fcntl
import threading
import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Callable

from .config import DATA, initialize_dirs


@contextmanager
def connection():
    initialize_dirs()
    con = sqlite3.connect(DATA / "studio.sqlite3", timeout=20)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def initialize():
    with connection() as con:
        con.execute("PRAGMA journal_mode=WAL")
        for table in ("projects", "jobs", "preferences", "sessions", "shares", "login_attempts"):
            con.execute(f"CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, created REAL NOT NULL, updated REAL NOT NULL, data TEXT NOT NULL)")


def get(table, ident):
    with connection() as con:
        row = con.execute(f"SELECT data FROM {table} WHERE id=?", (ident,)).fetchone()
        return json.loads(row["data"]) if row else None


def all_rows(table):
    with connection() as con:
        return [json.loads(row["data"]) for row in con.execute(f"SELECT data FROM {table} ORDER BY created DESC")]


def insert(table, data):
    now = time.time()
    data = {"created": now, "updated": now, **data}
    with connection() as con:
        con.execute(f"INSERT INTO {table} VALUES (?,?,?,?)", (data["id"], data["created"], data["updated"], json.dumps(data)))
    return data


def patch(table, ident, changes: dict | Callable):
    with connection() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(f"SELECT data FROM {table} WHERE id=?", (ident,)).fetchone()
        if not row:
            return None
        data = json.loads(row["data"])
        data.update(changes(data) if callable(changes) else changes)
        data["updated"] = time.time()
        con.execute(f"UPDATE {table} SET updated=?,data=? WHERE id=?", (data["updated"], json.dumps(data), ident))
        return data


_operations = threading.RLock()


@contextmanager
def operation_lock():
    """Serialize project removal with enqueue/worker claims, including the daily CLI."""
    initialize_dirs()
    with _operations, (DATA / ".operations.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def delete(table, ident):
    with connection() as con:
        con.execute(f"DELETE FROM {table} WHERE id=?", (ident,))
