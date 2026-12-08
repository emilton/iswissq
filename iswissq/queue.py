from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time

from . import db
from .config import DATA, EXPORTS, ROOT


class JobQueue:
    """A persistent queue with one isolated, low-priority rendering process."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.process = None
        self.active = None
        self.thread = None

    def start(self):
        self.stop_event.clear()
        self.process = None
        self.active = None
        for job in db.all_rows("jobs"):
            if job["status"] == "running":
                db.patch("jobs", job["id"], {"status": "interrupted", "message": "Server restarted. Retry when ready; cloud requests are never automatically repeated."})
        self.thread = threading.Thread(target=self.loop, daemon=True, name="iswissq-queue")
        self.thread.start()

    def loop(self):
        while not self.stop_event.wait(.4):
            with db.operation_lock():
                self.tick()

    def tick(self):
        if self.process:
            current = db.get("jobs", self.active)
            if (not current or current["status"] == "canceled") and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            if self.process.poll() is None:
                return
            current = db.get("jobs", self.active)
            if current and current["status"] == "running":
                db.patch("jobs", self.active, {"status": "failed", "message": "Render worker stopped", "error": "The worker exited unexpectedly. Reduce the image size or check server memory."})
            shutil.rmtree(EXPORTS / (".staging-" + self.active), ignore_errors=True)
            self.process = None
            self.active = None
        queued = [j for j in db.all_rows("jobs") if j["status"] == "queued"]
        if not queued:
            return
        job = min(queued, key=lambda j: j["created"])
        self.active = job["id"]
        destination = DATA / "jobs" / self.active
        destination.mkdir(parents=True, exist_ok=True)
        claimed = db.patch("jobs", self.active, lambda current: {"status": "running", "started": time.time(), "heartbeat": time.time(), "message": "Starting renderer"} if current["status"] == "queued" else {})
        if claimed["status"] != "running":
            self.active = None
            return
        env = {**os.environ, "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "1", "PYTHONUNBUFFERED": "1"}
        with (destination / "worker.log").open("ab") as log:
            self.process = subprocess.Popen([sys.executable, "-m", "iswissq.worker", self.active], cwd=ROOT, env=env, stdout=log, stderr=log)

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=3)
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
            job = db.get("jobs", self.active)
            if job and job["status"] == "running":
                db.patch("jobs", self.active, {"status": "interrupted", "message": "Server stopped. You can retry this job."})

    def cancel_project(self, project_id):
        """Called under operation_lock, before removing any files."""
        for job in db.all_rows("jobs"):
            if job["project_id"] == project_id and job["status"] in {"queued", "running"}:
                db.patch("jobs", job["id"], {"status": "canceled", "finished": time.time(), "message": "Project deleted"})
        active = db.get("jobs", self.active) if self.active else None
        if active and active["project_id"] == project_id and self.process:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.process = None
            self.active = None
