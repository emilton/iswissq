"""Read-only, token-scoped artwork preview and print-package downloads."""
from __future__ import annotations

import html
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from . import db
from .cleanup import RETENTION_SECONDS
from .config import DATA, EXPORTS, ROOT, STUDIO_URL
from .exporting import safe_name

PUBLIC_PATH = re.compile(r"/d/[A-Za-z0-9_-]{22}(?:/(?:preview|download))?")


def studio_origin():
    origin = os.environ.get("ISWISSQ_STUDIO_URL", STUDIO_URL).rstrip("/")
    parsed = urlsplit(origin)
    local = parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
    if not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment or (parsed.scheme != "https" and not local):
        return STUDIO_URL
    return origin


def share_records(token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{22}", token):
        raise HTTPException(410, "This download link has expired.")
    share = db.get("shares", token)
    if not share or not share.get("public") or share["expires"] <= time.time():
        raise HTTPException(410, "This download link has expired.")
    project = db.get("projects", share["project_id"])
    job = db.get("jobs", share["job_id"])
    if not project or project.get("deleting") or project["created"] + RETENTION_SECONDS <= time.time() or not job or job["status"] != "completed" or job["project_id"] != project["id"]:
        raise HTTPException(410, "This download link has expired.")
    return share, project, job


def owned_file(root: Path, *parts):
    path = root.joinpath(*parts)
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise HTTPException(410, "This file is no longer available.")
    return path


def package_file(job):
    result = job.get("result") or {}
    if "print-package.zip" not in result.get("files", []):
        raise HTTPException(404, "The print package is not ready.")
    folder = result.get("folder") if job["kind"] == "export" else (result.get("export") or {}).get("folder")
    if not folder or Path(folder).name != folder or folder in {".", ".."}:
        raise HTTPException(404, "The print package is not ready.")
    return owned_file(EXPORTS, folder, "print-package.zip")


def preview_file(project, job):
    source = job if job["kind"] in {"prepare", "render"} else db.get("jobs", job.get("source_job_id", ""))
    if source and source["status"] == "completed" and source["project_id"] == project["id"] and "color-preview.jpg" in (source.get("result") or {}).get("files", []):
        return owned_file(DATA, "jobs", source["id"], "color-preview.jpg")
    if job["settings"]["style"] == "original" and not job["settings"].get("artwork_prompt"):
        return owned_file(DATA, "projects", project["id"], "original-preview.jpg")
    raise HTTPException(404, "The prepared artwork preview is not available.")


def expired_page():
    return HTMLResponse('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Link expired · iSwissQ</title><link rel="stylesheet" href="/share.css"></head><body><main class="expired"><p>This download link has expired.</p></main></body></html>', status_code=410)


def share_page(token: str, request: Request):
    try:
        _, project, job = share_records(token)
        package_file(job)
        preview_file(project, job)
    except HTTPException:
        return expired_page()
    name = html.escape(project["name"], quote=True)
    origin = studio_origin()
    canonical = origin + "/d/" + token
    # Existing infrastructure links keep working and open the branded address.
    if (request.url.hostname or "").endswith(".ts.net"):
        return RedirectResponse(canonical, status_code=307)
    back = html.escape(origin + "/?project=" + project["id"] + "&step=artwork", quote=True)
    return HTMLResponse(f'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive,noimageindex"><meta name="color-scheme" content="light dark">
<title>{name} · iSwissQ</title><meta name="application-name" content="iSwissQ">
<meta property="og:site_name" content="iSwissQ"><meta property="og:title" content="{name} · iSwissQ">
<meta property="og:description" content="Preview and download your prepared artwork with iSwissQ.">
<meta property="og:type" content="website"><meta property="og:url" content="{html.escape(canonical, quote=True)}">
<meta property="og:image" content="{html.escape(canonical, quote=True)}/preview">
<link rel="canonical" href="{html.escape(canonical, quote=True)}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="/share.css">
</head><body><main class="shared-file">
<img src="/d/{token}/preview" alt="{name} artwork preview">
<div class="share-actions"><a class="download" href="/d/{token}/download" download>Download</a>
<a class="back-to-project" href="{back}">Back to project</a></div>
</main></body></html>''')


def share_preview(token: str):
    _, project, job = share_records(token)
    return FileResponse(preview_file(project, job), media_type="image/jpeg")


def share_download(token: str):
    _, project, job = share_records(token)
    return FileResponse(package_file(job), media_type="application/zip", filename=safe_name(project["name"]) + "-print-files.zip")


def share_css():
    return FileResponse(ROOT / "web" / "share.css", media_type="text/css")


def attach_routes(app, landing=True):
    if landing:
        app.add_api_route("/d/{token}", share_page, methods=["GET", "HEAD"])
    app.add_api_route("/d/{token}/preview", share_preview, methods=["GET", "HEAD"])
    app.add_api_route("/d/{token}/download", share_download, methods=["GET", "HEAD"])
    app.add_api_route("/share.css", share_css, methods=["GET", "HEAD"])


def secure_response(response):
    response.headers.update({"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive, noimageindex", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})
    return response
