#!/usr/bin/env python3
"""Server-admin smoke check: disposable session/project, no password or AI call."""
import hashlib
import io
import json
import os
import secrets
import sys
import time
import uuid
import zipfile
from pathlib import Path

import httpx
from PIL import Image

prefix = Path.home() / ".local/share/iswissq"
settings = dict(line.split("=", 1) for line in (prefix / "settings.env").read_text().splitlines() if "=" in line and not line.startswith("#"))
os.environ["ISWISSQ_DATA"] = str(prefix / "data")
os.environ["ISWISSQ_EXPORTS"] = str(prefix / "print-folder")
sys.path.insert(0, str(prefix / "current"))
from iswissq import db

origin = os.environ["ISWISSQ_STUDIO_URL"].rstrip("/")
token = secrets.token_urlsafe(32)
session_id = hashlib.sha256(token.encode()).hexdigest()
db.insert("sessions", {"id": session_id, "expires": time.time()+300,
                      "revision": hashlib.sha256(settings["ISWISSQ_PASSWORD_HASH"].encode()).hexdigest()})
ident = None
report = {}
preferences_before = db.get("preferences", "defaults")
try:
    with httpx.Client(base_url=origin, timeout=30, trust_env=False, follow_redirects=False,
                      cookies={"iswissq_session": token}, headers={"Origin": origin}) as client:
        assert client.get("/api/projects").status_code == 200
        photo = io.BytesIO()
        Image.new("RGB", (240,180), (60,130,190)).save(photo,format="PNG")
        response = client.post("/api/projects", files={"file": ("Public access verification.png", photo.getvalue(), "image/png")})
        assert response.status_code == 201, (response.status_code,response.text[:300])
        project = response.json()
        ident = project["id"]
        # Exercise the real upload without changing the user's saved defaults.
        db.patch("projects", ident, {"example": True})
        metric = {**project["settings"], "unit":"mm", "width":406.4, "height":304.8, "ppi":200}
        response = client.put("/api/projects/"+ident, json={"name":"Public access verification", "settings":metric})
        assert response.status_code == 200, response.text[:300]
        assert response.json()["quality"]["target_pixels"] == [3200,2400]
        report["metric_print_size_preserved"] = True
        values = {**project["settings"], "engine":"offline", "style":"original", "width":1, "height":.75, "ppi":100, "unit":"in"}
        response = client.put("/api/projects/"+ident, json={"name":"Public access verification", "settings":values})
        assert response.status_code == 200, response.text[:300]
        response = client.post(f"/api/projects/{ident}/jobs",json={"kind":"prepare", "setup_confirmed":True, "cloud_consent":False, "request_id":uuid.uuid4().hex})
        assert response.status_code == 202,response.text[:300]
        job_id=response.json()["id"]
        for _ in range(80):
            job=client.get("/api/jobs/"+job_id).json()
            if job["status"] in {"completed","failed","interrupted","canceled"}:
                break
            time.sleep(.4)
        assert job["status"] == "completed", {k:job.get(k) for k in ["status","message","error"]}
        assert job.get("api_cost",{}).get("usd") == 0
        package=client.get(f"/api/jobs/{job_id}/files/print-package.zip")
        assert package.status_code == 200
        with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
            assert archive.testzip() is None
            report["zip_files"] = len(archive.namelist())
        share=client.post(f"/api/jobs/{job_id}/download-link").json()["url"]
        with httpx.Client(timeout=30,trust_env=False) as visitor:
            assert visitor.get(origin+"/api/projects").status_code == 401
            assert visitor.get(share).status_code == 200
            assert visitor.get(share+"/download").status_code == 200
        assert client.delete("/api/projects/"+ident).status_code == 200
        ident=None
        with httpx.Client(timeout=30,trust_env=False) as visitor:
            assert visitor.get(share).status_code == 410
        report.update(public_upload=True, offline_render=True, authenticated_zip=True,
                      public_share=True, deletion_revokes_link=True, paid_api_calls=0)
finally:
    if ident:
        with httpx.Client(base_url=origin,timeout=30,trust_env=False,cookies={"iswissq_session":token},headers={"Origin":origin}) as client:
            client.delete("/api/projects/"+ident)
    db.delete("sessions",session_id)
    assert db.get("preferences", "defaults") == preferences_before, "Studio defaults changed during verification"
print(json.dumps(report))
