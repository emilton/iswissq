from __future__ import annotations

import argparse
import os
import shutil
import sys
import time

from PIL import Image

from . import db
from .config import DATA, EXPORTS, OPENAI_MODEL, PREVIEW_MODEL
from .costs import image_api_cost, no_api_cost
from .exporting import make_package, safe_name
from .imaging import SRGB, RendererError, ai_art, offline_art, write_masters
from .models import Settings


def save_package(render_dir, project, settings, ident, progress):
    stage = EXPORTS / (".staging-" + ident)
    final = EXPORTS / (safe_name(project["name"]) + "-" + ident[:8])
    db.patch("jobs", ident, {"export_folder": final.name})
    try:
        package = make_package(render_dir, stage, project, settings, progress)
        stage.rename(final)
        return {**package, "folder": final.name}
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def run(ident):
    job = db.get("jobs", ident)
    if not job:
        raise ValueError("Job no longer exists")
    project = {**db.get("projects", job["project_id"]), "settings": job["settings"], "prompt_review": job.get("prompt_review")}
    settings = Settings(**job["settings"])
    destination = DATA / "jobs" / ident
    destination.mkdir(parents=True, exist_ok=True)
    last_write = 0
    def progress(fraction, message):
        nonlocal last_write
        current = db.get("jobs", ident)
        if not current or current["status"] == "canceled":
            raise InterruptedError("Job canceled")
        if message != current.get("message") or time.monotonic() - last_write > .2 or fraction >= .99:
            db.patch("jobs", ident, {"progress": round(min(.99, fraction), 3), "message": message, "heartbeat": time.time()})
            last_write = time.monotonic()
    progress(.01, "Preparing the artwork")
    db.patch("jobs", ident, {"api_cost": no_api_cost()})
    has_edits = bool(settings.artwork_prompt) and job["kind"] != "preview"
    if job["kind"] in {"preview", "prepare", "render"}:
        source = DATA / "projects" / project["id"] / "source.png"
        draft = job["kind"] == "preview"
        reused = job.get("artwork_source_job_id")
        if reused:
            progress(.1, "Reusing the saved full-quality artwork")
            shutil.copyfile(DATA / "jobs" / reused / "artwork.png", destination / "artwork.png")
            artwork = Image.open(destination / "artwork.png").convert("RGB")
        elif settings.style == "original" and not has_edits:
            shutil.copyfile(source, destination / "artwork.png")
            artwork = Image.open(source).convert("RGB")
        else:
            art_progress = progress if draft else (lambda amount, message: progress(amount * .3, message))
            if settings.engine == "cloud":
                db.patch("jobs", ident, {"api_cost": {"usd": None, "status": "pending", "currency": "USD"}})
            def record_usage(model, usage):
                db.patch("jobs", ident, {"api_cost": image_api_cost(model, usage)})
            artwork = offline_art(Image.open(source), settings, art_progress, draft=draft) if settings.engine == "offline" else ai_art(source, settings, art_progress, draft=draft, usage_callback=record_usage, interpretation=(job.get("prompt_review") or {}).get("interpretation"))
            artwork.save(destination / "artwork.png", icc_profile=SRGB)
        preview_edge = max(artwork.size) if draft else 1200
        artwork.thumbnail((preview_edge, preview_edge))
        artwork.save(destination / "preview.jpg", quality=91, icc_profile=SRGB)
        result = {"files": ["preview.jpg", "artwork.png"], "artwork_quality": "draft" if draft else "high", "artwork_version": 2, "reused_artwork": bool(reused), "prompt_review": job.get("prompt_review") if has_edits else None, "engine": settings.engine if (settings.style != "original" or has_edits) else "original", "message": "Original artwork preserved" if settings.style == "original" and not has_edits else ("Draft · " if draft else "") + ("Offline painterly interpretation" if settings.engine == "offline" else "AI interpretation")}
        project_key = "preview_job_id"
        if settings.engine == "cloud" and (settings.style != "original" or has_edits):
            result["model"] = PREVIEW_MODEL if draft else OPENAI_MODEL
        if not draft:
            db.patch("jobs", ident, {"stage": "masters"})
            native_source = source.with_name("source-native.tif")
            master_source = native_source if settings.style == "original" and not has_edits and native_source.exists() else destination / "artwork.png"
            result = {**result, **write_masters(master_source, destination, settings, lambda amount, message: progress(.3 + amount * .5, message))}
            result["files"] += ["artwork.png", "preview.jpg"]
            project_key = "render_job_id"
            if job["kind"] == "prepare":
                db.patch("jobs", ident, {"stage": "package"})
                package = save_package(destination, project, settings, ident, lambda amount, message: progress(.8 + amount * .19, message))
                # Masters live with the render; the ZIP and ticket live in the shared folder.
                result["export_files"] = [f for f in package["files"] if f not in result["files"]]
                result["files"] += result["export_files"]
                result["export"] = package
    else:
        render_dir = DATA / "jobs" / job["source_job_id"]
        result = save_package(render_dir, project, settings, ident, progress)
        project_key = "export_job_id"
    completed = db.patch("jobs", ident, lambda current: {"status": "completed", "progress": 1, "message": "Ready", "result": result, "finished": time.time(), "heartbeat": time.time()} if current["status"] != "canceled" else {})
    if completed["status"] == "completed":
        db.patch("projects", project["id"], {project_key: ident})
        if job["kind"] == "prepare":
            db.patch("projects", project["id"], {"preview_job_id": ident, **({"export_job_id": ident} if result.get("export") else {})})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job")
    args = parser.parse_args()
    try:
        if hasattr(os, "nice"):
            try:
                os.nice(10)
            except PermissionError:
                pass  # Some desktop preview sandboxes deny priority changes.
        if sys.platform.startswith("linux"):
            import resource
            limit = int(os.environ.get("ISWISSQ_WORKER_MEMORY_MB", "3072")) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        run(args.job)
    except Exception as error:
        failure = {"status": "failed", "error": str(error) or type(error).__name__, "message": "Rendering stopped", "finished": time.time()}
        if isinstance(error, RendererError):
            failure["renderer_error"] = error.details
            if error.cloud:
                failure["api_cost"] = {"usd": None, "status": "unavailable", "currency": "USD", "reason": "Request rejected; no usage returned"}
        db.patch("jobs", args.job, failure)
        raise
