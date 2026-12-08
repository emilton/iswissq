from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from PIL import Image, UnidentifiedImageError

from . import auth, db, sharing
from .cleanup import RETENTION_SECONDS, remove_project
from .config import DATA, EXPORTS, MAX_PIXELS, MAX_UPLOAD, PREVIEW_MODEL, ROOT, STYLES, engines, initialize_dirs
from .costs import job_api_cost
from .exporting import safe_name
from .imaging import RELIEF_METHOD, cloud_draft_size, fingerprint, normalize_source, quality_check, write_surface_preview
from .models import JobRequest, ProjectUpdate, Settings, UploadEvent
from .prompts import interpret_prompt
from .queue import JobQueue

queue = JobQueue()
enqueue_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app):
    db.initialize()
    queue.start()
    yield
    queue.stop()


app = FastAPI(title="iSwissQ", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=os.environ.get("ISWISSQ_ALLOWED_HOSTS", "iswissq,localhost,127.0.0.1,[::1]").split(","))


@app.middleware("http")
async def private_browser_boundary(request: Request, call_next):
    path = request.url.path
    public = path in {"/login", "/login.js", "/app.css", "/favicon.svg", "/api/login", "/api/health", "/share.css"} or bool(sharing.PUBLIC_PATH.fullmatch(path))
    response = None
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if request.headers.get("sec-fetch-site") == "cross-site" or (origin and urlsplit(origin).netloc != request.headers.get("host")):
            response = JSONResponse({"detail": "Open iSwissQ directly to make changes."}, status_code=403)
    if response is None:
        if not public and not auth.authenticated(request):
            response = auth.unauthenticated(request)
        else:
            response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
    immutable_image = request.method == "GET" and path.startswith("/api/") and (path.endswith("/image") or "/files/" in path) and response.headers.get("content-type", "").startswith("image/")
    response.headers["Cache-Control"] = "private, max-age=86400, immutable" if immutable_image and response.status_code == 200 else "no-cache" if path in {"/app.css", "/app.js", "/login.js", "/favicon.svg", "/", "/index.html"} else "no-store"
    if sharing.PUBLIC_PATH.fullmatch(path) or path == "/share.css":
        sharing.secure_response(response)
    return response


@app.get("/login", response_class=HTMLResponse)
def login_page(next: str = "/"):
    return auth.login_page(next)


@app.post("/api/login")
async def login(request: Request):
    return await auth.login(request)


@app.post("/api/logout")
def logout(request: Request):
    return auth.logout(request)


def required(table, ident):
    value = db.get(table, ident)
    if not value or value.get("deleting"):
        raise HTTPException(404, "That item was not found.")
    return value


def public_job(job):
    result = {k: v for k, v in job.items() if k != "printer_snapshot"}
    result["api_cost"] = job_api_cost(job)
    result["settings"] = Settings(**job["settings"]).model_dump()
    if job["status"] == "queued":
        result["queue_position"] = 1 + sum(j["created"] < job["created"] and j["status"] == "queued" for j in db.all_rows("jobs"))
    if job.get("started"):
        result["elapsed_seconds"] = round((job.get("finished") or time.time()) - job["started"])
    return result


def public_project(project):
    project = {**project}
    stem = Path(project["source"].get("filename", "")).stem
    if re.fullmatch(r"\d{8,}", stem) and project["name"] == stem and not project.get("name_is_custom"):
        project = db.patch("projects", project["id"], {"name": "Untitled artwork"})
    project["settings"] = Settings(**project["settings"]).model_dump()
    project["expires"] = project["created"] + RETENTION_SECONDS
    project["quality"] = quality_check(project["source"], Settings(**project["settings"]))
    project["draft"] = {"mode": "minimum", "model": PREVIEW_MODEL, "quality": "low", "min_pixels": 655360, "request_pixels": list(cloud_draft_size((project["source"]["width"], project["source"]["height"])))}
    project["jobs"] = [public_job(j) for j in db.all_rows("jobs") if j["project_id"] == project["id"]][:30]
    return project


def lock_print_size(settings, source, previous=None):
    if not settings.aspect_locked:
        return settings
    ratio = source["width"] / source["height"]
    anchor = "width"
    if previous:
        factor = {"in": 1, "cm": 2.54, "mm": 25.4}
        conversion = factor[settings.unit] / factor[previous["unit"]]
        width_changed = abs(settings.width - previous["width"] * conversion) > .001
        height_changed = abs(settings.height - previous["height"] * conversion) > .001
        if height_changed and not width_changed:
            anchor = "height"
    width = settings.width if anchor == "width" else settings.height * ratio
    scale = {"in": 1, "cm": 2.54, "mm": 25.4}[settings.unit]
    minimum, maximum = .25 * scale, 300 * scale
    width = min(min(maximum, maximum * ratio), max(max(minimum, minimum * ratio), width))
    values = {**settings.model_dump(), "width": round(width, 3), "height": round(width / ratio, 3)}
    return Settings(**values)


def create_project(source_path, filename):
    ident = uuid.uuid4().hex
    path = DATA / "projects" / ident
    path.mkdir(parents=True)
    try:
        shutil.copyfile(source_path, path / "original-upload")
        info = normalize_source(path / "original-upload", path / "source.png")
        info["filename"] = Path(filename.replace("\\", "/")).name[:120]
        previous = db.get("preferences", "defaults")
        settings = Settings(**previous["settings"]) if previous else Settings()
        # A style belongs to one artwork, not the next upload's defaults.
        settings.style = "original"
        settings.artwork_prompt = ""
        settings.width, settings.height, settings.unit = 12, 12 * info["height"] / info["width"], "in"
        settings.aspect_locked = True
        settings = lock_print_size(settings, info)
        available = {engine["id"] for engine in engines() if engine["available"]}
        # New artwork starts in Cloud AI; a saved project's renderer stays unchanged.
        if "cloud" in available:
            settings.engine = "cloud"
        elif settings.engine not in available:
            settings.engine = "offline"
        name = Path(info["filename"]).stem
        if not name or re.fullmatch(r"\d{8,}", name):
            name = "Untitled artwork"
        return db.insert("projects", {"id": ident, "name": name, "source": info, "settings": settings.model_dump()})
    except BaseException:
        shutil.rmtree(path, ignore_errors=True)
        raise


@app.get("/api/health")
def health():
    ready = bool(queue.thread and queue.thread.is_alive())
    return JSONResponse({"ok": ready, "app": "iSwissQ", "version": "1.5.0", "renderer_ready": ready}, status_code=200 if ready else 503)


@app.get("/api/meta")
def meta():
    return {"styles": STYLES, "engines": engines(), "relief_method": RELIEF_METHOD, "max_pixels": MAX_PIXELS, "max_upload_mb": MAX_UPLOAD // 1024 // 1024, "hostname": "iswissq", "free_disk_bytes": shutil.disk_usage(DATA).free, "worker_concurrency": 1}


@app.get("/api/projects")
def projects():
    return [public_project(p) for p in db.all_rows("projects")[:100] if not p.get("deleting")]


@app.post("/api/upload-events")
def upload_event(body: UploadEvent):
    # Authenticated, bounded diagnostics only: no filename, artwork, EXIF or raw errors.
    logging.getLogger("uvicorn.error").info("Photo upload handoff %s", json.dumps(body.model_dump(exclude_none=True)))
    return {"ok": True}


@app.post("/api/projects", status_code=201)
def upload(file: UploadFile = File(...)):
    initialize_dirs()
    staging = DATA / (".upload-" + uuid.uuid4().hex)
    try:
        length = 0
        with staging.open("wb") as target:
            while chunk := file.file.read(1024 * 1024):
                length += len(chunk)
                if length > MAX_UPLOAD:
                    raise HTTPException(413, f"Choose an image smaller than {MAX_UPLOAD // 1024 // 1024} MB.")
                target.write(chunk)
        if length == 0:
            raise HTTPException(400, "That image is empty.")
        return public_project(create_project(staging, file.filename or "Artwork"))
    except UnidentifiedImageError as error:
        raise HTTPException(422, "That photo could not be opened. Choose a still photo in HEIC, HEIF, JPEG, PNG, TIFF, or WebP format.") from error
    except (ValueError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise HTTPException(422, str(error) or "The image could not be opened.") from error
    finally:
        staging.unlink(missing_ok=True)
        file.file.close()


@app.post("/api/examples/{name}", status_code=201)
def example_fixture(name: str):
    if name not in {"landscape", "portrait", "square", "styled"}:
        raise HTTPException(404, "Choose an available example.")
    source = ROOT / "web" / "fixtures" / ("landscape.jpg" if name == "styled" else name + ".jpg")
    project = create_project(source, "Example " + name + ".jpg")
    settings = lock_print_size(Settings(engine=project["settings"]["engine"], style="original"), project["source"]).model_dump()
    project = db.patch("projects", project["id"], {"settings": settings, "example": True})
    if name == "styled":
        ident = uuid.uuid4().hex
        folder = DATA / "jobs" / ident
        folder.mkdir(parents=True)
        image = Image.open(ROOT / "web" / "fixtures" / "styled.jpg").convert("RGB")
        image.save(folder / "artwork.png")
        image.save(folder / "preview.jpg", quality=88)
        cached_settings = {**settings, "style": "monet"}
        db.insert("jobs", {"id": ident, "project_id": project["id"], "kind": "preview", "settings": cached_settings, "status": "completed", "progress": 1, "message": "Preloaded example", "finished": time.time(), "fingerprint": fingerprint(cached_settings), "request_id": ident, "result": {"files": ["preview.jpg", "artwork.png"], "artwork_quality": "draft", "engine": "example", "message": "Preloaded style example"}})
    return public_project(project)


@app.get("/api/projects/{ident}")
def project(ident: str):
    return public_project(required("projects", ident))


@app.delete("/api/projects/{ident}")
def delete_project(ident: str):
    with enqueue_lock, db.operation_lock():
        project = required("projects", ident)
        queue.cancel_project(ident)
        remove_project(project)
    return {"deleted": True}


@app.put("/api/projects/{ident}")
def update_project(ident: str, body: ProjectUpdate):
    project = required("projects", ident)
    settings = lock_print_size(body.settings, project["source"], project["settings"]).model_dump()
    prompt = settings["artwork_prompt"]
    review = project.get("prompt_review")
    if not prompt or (review and review["prompt"] != prompt):
        review = None
    if body.interpret_prompt:
        if project["settings"].get("artwork_prompt", "") != prompt:
            raise HTTPException(409, "Your prompt changed. Save it before reviewing.")
        if prompt and not review:
            try:
                review = interpret_prompt(prompt)
            except (ValueError, RuntimeError) as error:
                raise HTTPException(422, str(error)) from error
            except Exception as error:
                raise HTTPException(502, "The prompt could not be interpreted. Try again.") from error
        updated = db.patch("projects", ident, lambda current: {"prompt_review": review}
                           if current["settings"].get("artwork_prompt", "") == prompt else {})
        if not updated or updated.get("deleting"):
            raise HTTPException(404, "That item was not found.")
        return public_project(updated)
    if not project.get("example"):
        if db.get("preferences", "defaults"):
            db.patch("preferences", "defaults", {"settings": settings})
        else:
            db.insert("preferences", {"id": "defaults", "settings": settings})
    name = body.name.strip() or "Untitled artwork"
    return public_project(db.patch("projects", ident, {"name": name, "name_is_custom": project.get("name_is_custom", False) or name != project["name"], "settings": settings, "prompt_review": review}))


@app.get("/api/projects/{ident}/image")
def source_preview(ident: str):
    required("projects", ident)
    return FileResponse(DATA / "projects" / ident / "original-preview.jpg", media_type="image/jpeg")


@app.post("/api/projects/{ident}/jobs", status_code=202)
def enqueue(ident: str, body: JobRequest):
    with enqueue_lock, db.operation_lock():
        project = required("projects", ident)
        settings = Settings(**project["settings"])
        if body.kind == "surface":
            return local_surface(project, settings, body)
        if body.kind == "prepare" and not body.setup_confirmed:
            raise HTTPException(422, "Review the artwork, surface, size, and any prompt before starting the full render.")
        prompt_review = project.get("prompt_review")
        if body.kind == "prepare" and settings.artwork_prompt:
            if not prompt_review or prompt_review["prompt"] != settings.artwork_prompt:
                raise HTTPException(422, "Review the agent's interpretation of your prompt before rendering.")
            if settings.engine == "offline":
                raise HTTPException(422, "Artwork prompts need Cloud AI or a connected local AI worker. Choose one on Artwork.")
        key = fingerprint(project["settings"], "preview" if body.kind == "preview" else "render")
        if body.kind in {"export", "prepare"}:
            key += "null"  # Retain compatible package cache keys from existing releases.
        all_jobs = db.all_rows("jobs")
        for existing in all_jobs:
            if existing["project_id"] != ident:
                continue
            if existing["request_id"] == body.request_id:
                if existing["kind"] != body.kind or existing["fingerprint"] != key:
                    raise HTTPException(409, "That request identifier was already used for different settings.")
                return public_job(existing)
            if existing["kind"] == body.kind and existing["fingerprint"] == key and existing["status"] in {"queued", "running", "completed"}:
                return public_job(existing)
        artwork_key = fingerprint(project["settings"], "preview" if body.kind == "preview" else "artwork")
        reusable = next((j for j in all_jobs if j["project_id"] == ident and j["status"] == "completed" and j.get("result", {}).get("artwork_quality") == "high" and j["result"].get("artwork_version") == 2 and (body.kind != "preview" or not j["settings"].get("artwork_prompt")) and fingerprint(j["settings"], "preview" if body.kind == "preview" else "artwork") == artwork_key and (DATA / "jobs" / j["id"] / "artwork.png").is_file()), None)
        if body.kind == "preview" and reusable:
            return public_job(reusable)
        if body.kind in {"preview", "prepare"} and (settings.style != "original" or (body.kind != "preview" and settings.artwork_prompt)) and not reusable:
            engine = next(e for e in engines() if e["id"] == settings.engine)
            if not engine["available"]:
                raise HTTPException(409, "That renderer has not been connected. Choose Offline studio or configure the server.")
            if settings.engine == "cloud" and not body.cloud_consent:
                raise HTTPException(422, "Confirm the cloud upload and API charge before starting.")
        dependency = None
        if body.kind == "export":
            required_key = fingerprint(project["settings"], "render")
            dependency = next((j for j in all_jobs if j["project_id"] == ident and j["kind"] in {"prepare", "render"}
                               and j.get("render_fingerprint", j["fingerprint"]) == required_key and j["status"] == "completed"), None)
            if not dependency:
                raise HTTPException(409, "Prepare full resolution with these settings first.")
        width, height = settings.pixels()
        estimated = width * height * 12 + 100 * 1024 * 1024
        if shutil.disk_usage(DATA).free < estimated or shutil.disk_usage(EXPORTS).free < estimated:
            raise HTTPException(507, "The server needs more free disk space for this job. Reduce the size or free space before retrying.")
        if sum(j["status"] in {"queued", "running"} for j in all_jobs) >= 12:
            raise HTTPException(429, "The render queue is full. Wait for a job to finish.")
        if body.kind == "preview":
            for old in all_jobs:
                if old["project_id"] == ident and old["kind"] == "preview" and old["status"] == "queued":
                    db.patch("jobs", old["id"], lambda current: {"status": "canceled", "message": "Replaced by the latest style selection", "finished": time.time()} if current["status"] == "queued" else {})
        return public_job(db.insert("jobs", {"id": uuid.uuid4().hex, "project_id": ident, "kind": body.kind, "settings": project["settings"], "prompt_review": prompt_review, "source_job_id": dependency["id"] if dependency else None, "artwork_source_job_id": reusable["id"] if reusable else None, "fingerprint": key, "render_fingerprint": fingerprint(project["settings"], "render"), "request_id": body.request_id, "status": "queued", "progress": 0, "message": "Waiting for the renderer", "result": None, "cloud_consent": body.cloud_consent}))


def local_surface(project, settings, body):
    jobs = [j for j in db.all_rows("jobs") if j["project_id"] == project["id"]]
    source_job = None
    if settings.style != "original":
        candidates = [j for j in jobs if j["kind"] in {"preview", "prepare", "render"} and j["status"] == "completed" and fingerprint(j["settings"], "preview" if j["kind"] == "preview" else "artwork") == fingerprint(project["settings"], "preview" if j["kind"] == "preview" else "artwork") and "artwork.png" in (j.get("result") or {}).get("files", [])]
        source_job = next((j for j in candidates if j["result"].get("artwork_quality") == "high"), candidates[0] if candidates else None)
        if not source_job:
            raise HTTPException(409, "The style preview is still needed. Return to Artwork to finish or retry it.")
    key = RELIEF_METHOD + fingerprint(project["settings"], "surface") + (source_job["id"] if source_job else "original")
    cached = next((j for j in jobs if j["kind"] == "surface" and j["fingerprint"] == key and j["status"] == "completed"), None)
    if cached:
        return public_job(cached)
    ident = uuid.uuid4().hex
    folder = DATA / "jobs" / ident
    folder.mkdir(parents=True)
    db.insert("jobs", {"id": ident, "project_id": project["id"], "kind": "surface", "settings": project["settings"], "fingerprint": key, "request_id": body.request_id, "source_job_id": source_job["id"] if source_job else None, "status": "running", "started": time.time(), "progress": 0, "message": "Preparing the surface preview", "result": None})
    try:
        source = DATA / "jobs" / source_job["id"] / "artwork.png" if source_job else DATA / "projects" / project["id"] / "original-preview.jpg"
        result = write_surface_preview(source, folder, settings)
        result["source_has_edits"] = bool(source_job and source_job["kind"] != "preview" and source_job["settings"].get("artwork_prompt"))
        result["source_kind"] = source_job["result"].get("artwork_quality", "draft") if source_job else "original"
        job = db.patch("jobs", ident, {"status": "completed", "progress": 1, "message": "Surface preview ready", "finished": time.time(), "result": result})
        db.patch("projects", project["id"], {"surface_preview_job_id": ident})
        return public_job(job)
    except Exception as error:
        db.patch("jobs", ident, {"status": "failed", "finished": time.time(), "message": "Surface preview stopped", "error": str(error)})
        raise HTTPException(422, "The surface preview could not be prepared. Try again or return to Artwork.") from error


@app.get("/api/jobs/{ident}")
def get_job(ident: str):
    return public_job(required("jobs", ident))


@app.post("/api/jobs/{ident}/cancel")
def cancel_job(ident: str):
    job = required("jobs", ident)
    if job["status"] not in {"running", "queued"}:
        raise HTTPException(409, "That job has already stopped.")
    settings = job.get("settings", {})
    cloud = job["kind"] in {"preview", "prepare", "render"} and settings.get("engine") == "cloud" and (settings.get("style") != "original" or settings.get("artwork_prompt")) and not job.get("artwork_source_job_id")
    message = "Canceled." + (" A submitted cloud request may still be billed." if cloud else "")
    return public_job(db.patch("jobs", ident, {"status": "canceled", "message": message, "finished": time.time()}))


@app.get("/api/jobs/{ident}/files/{filename}")
def job_file(ident: str, filename: str, download: bool = False):
    job = required("jobs", ident)
    if job["status"] != "completed" or filename not in (job.get("result") or {}).get("files", []):
        raise HTTPException(404, "That file is not ready.")
    if job["kind"] in {"export", "test"}:
        base = EXPORTS / job["result"]["folder"]
    elif filename in job["result"].get("export_files", []):
        base = EXPORTS / job["result"]["export"]["folder"]
    else:
        base = DATA / "jobs" / ident
    path = base / filename
    if not path.is_file() or path.parent.resolve() != base.resolve():
        raise HTTPException(404, "That file is unavailable.")
    download_name = filename
    if filename == "print-package.zip":
        project = required("projects", job["project_id"])
        download_name = safe_name(project["name"]) + ("-test-patch.zip" if job["kind"] == "test" else "-print-files.zip")
    return FileResponse(path, filename=download_name if download or path.suffix not in {".jpg", ".png"} else None)


@app.post("/api/jobs/{ident}/download-link")
def create_download_link(ident: str):
    with db.operation_lock():
        job = required("jobs", ident)
        project = required("projects", job["project_id"])
        job_file(ident, "print-package.zip", download=True)
        if job["kind"] not in {"prepare", "render", "export"}:
            raise HTTPException(422, "Create a link for the complete artwork package.")
        sharing.preview_file(project, job)
        public_url = os.environ.get("ISWISSQ_PUBLIC_URL", "").rstrip("/")
        parts = urlsplit(public_url)
        if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path not in {"", "/"} or (parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"})):
            raise HTTPException(503, "Public download links have not been connected yet.")
        expires = project["created"] + RETENTION_SECONDS
        if expires <= time.time():
            raise HTTPException(410, "This project has expired. Upload the artwork again to create a new link.")
        for share in db.all_rows("shares"):
            if share["job_id"] == ident and share["expires"] > time.time() and share.get("public"):
                return {"path": "/d/" + share["id"], "url": public_url + "/d/" + share["id"], "expires": share["expires"]}
        token = secrets.token_urlsafe(16)
        db.insert("shares", {"id": token, "job_id": ident, "project_id": project["id"], "expires": expires, "public": True})
    return {"path": "/d/" + token, "url": public_url + "/d/" + token, "expires": expires}


@app.get("/d/{token}")
def short_download(token: str, request: Request):
    if sharing.PUBLIC_PATH.fullmatch("/d/" + token):
        return sharing.share_page(token, request)
    share = db.get("shares", token)
    if not share or share["expires"] <= time.time():
        return HTMLResponse('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Link expired · iSwissQ</title><link rel="stylesheet" href="/app.css"></head><body class="login-page"><main class="login-card"><h1>This link has expired.</h1><p>The project was deleted or reached its 30-day limit.</p><a class="primary full" href="/">Open studio</a></main></body></html>', status_code=410)
    required("projects", share["project_id"])
    return job_file(share["job_id"], "print-package.zip", download=True)


sharing.attach_routes(app, landing=False)


@app.get("/", response_class=HTMLResponse)
@app.get("/index.html", response_class=HTMLResponse)
def studio_page():
    web = ROOT / "web"
    html = (web / "index.html").read_text()
    for asset in ("app.css", "upload.js", "app.js"):
        if '"' + asset + '"' not in html:
            continue
        version = hashlib.sha256((web / asset).read_bytes()).hexdigest()[:16]
        html = html.replace('"' + asset + '"', '"' + asset + '?v=' + version + '"')
    return HTMLResponse(html)


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
