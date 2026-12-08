"""Daily removal of expired projects and their associated generated files."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from . import db
from .config import DATA, EXPORTS
from .exporting import safe_name

RETENTION_SECONDS = 30 * 86400


def remove_child(base, name):
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("Unsafe project file path")
    path = base / name
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def remove_project(project):
    """Caller holds operation_lock and has stopped, or ruled out, active work."""
    ident = project["id"]
    db.patch("projects", ident, {"deleting": True})
    jobs = [j for j in db.all_rows("jobs") if j["project_id"] == ident]
    for job in jobs:
        result = job.get("result") or {}
        folders = {job.get("export_folder"), result.get("folder"), (result.get("export") or {}).get("folder"), ".staging-" + job["id"]}
        # A canceled worker may have renamed its output before saving the result.
        stem = safe_name(project["name"]) + ("-test-" if job["kind"] == "test" else "-") + job["id"][:8]
        folders.add(stem)
        for folder in folders - {None}:
            remove_child(EXPORTS, folder)
        remove_child(DATA / "jobs", job["id"])
    remove_child(DATA / "projects", ident)
    with db.connection() as con:
        for table in ("jobs", "shares"):
            for row in con.execute(f"SELECT id,data FROM {table}").fetchall():
                if json.loads(row["data"]).get("project_id") == ident:
                    con.execute(f"DELETE FROM {table} WHERE id=?", (row["id"],))
        con.execute("DELETE FROM projects WHERE id=?", (ident,))


def cleanup_expired(now=None):
    now = time.time() if now is None else now
    removed, deferred = [], []
    with db.operation_lock():
        jobs = db.all_rows("jobs")
        for project in db.all_rows("projects"):
            if project["created"] + RETENTION_SECONDS > now and not project.get("deleting"):
                continue
            if any(j["project_id"] == project["id"] and j["status"] in {"queued", "running"} for j in jobs):
                deferred.append(project["id"])
                continue
            remove_project(project)
            removed.append(project["id"])
        for table in ("sessions", "shares", "login_attempts"):
            for row in db.all_rows(table):
                expires = row.get("expires", row["created"] + 900)
                if expires <= now:
                    db.delete(table, row["id"])
    return {"deleted": len(removed), "active_deferred": len(deferred)}


if __name__ == "__main__":
    db.initialize()
    print(json.dumps(cleanup_expired()))
