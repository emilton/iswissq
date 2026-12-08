"""Shared-password access with server-side, revocable browser sessions."""
from __future__ import annotations

import hashlib
import hmac
import os
import json
import threading
import secrets
import time
from urllib.parse import quote, urlsplit

from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import db
from .config import ROOT

login_lock = threading.Lock()
COOKIE = "iswissq_session"
SESSION_SECONDS = 7 * 86400


def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=131072, r=8, p=1, maxmem=256 * 1024 * 1024).hex()
    return f"scrypt$131072$8$1${salt}${digest}"


def configured_hash():
    return os.environ.get("ISWISSQ_PASSWORD_HASH", "")


def verify_password(password):
    try:
        fields = configured_hash().split("$")
        if len(fields) == 6:
            method, n, r, p, salt, digest = fields
            n, r, p = int(n), int(r), int(p)
            if (n, r, p) not in {(131072, 8, 1), (65536, 8, 2), (32768, 8, 3), (16384, 8, 5)}:
                return False
        else:
            # Read the first password release during a rolling update; new hashes use the stronger format.
            method, salt, digest = fields
            n, r, p = 16384, 8, 1
        if method != "scrypt" or len(password) > 256:
            return False
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=n, r=r, p=p, maxmem=256 * 1024 * 1024).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False


def revision():
    return hashlib.sha256(configured_hash().encode()).hexdigest()


def token_id(token):
    return hashlib.sha256(token.encode()).hexdigest()


def authenticated(request):
    token = request.cookies.get(COOKIE, "")
    session = db.get("sessions", token_id(token)) if token else None
    return bool(configured_hash() and session and session["expires"] > time.time() and session["revision"] == revision())


def return_path(value):
    parsed = urlsplit(value)
    if not value.startswith("/") or value.startswith("//") or parsed.netloc or parsed.scheme or "\\" in value or any(ord(c) < 32 for c in value):
        return "/"
    return value


def login_page(next_path="/"):
    response = HTMLResponse((ROOT / "web" / "login.html").read_text())
    response.set_cookie("iswissq_return", return_path(next_path), httponly=True, samesite="strict", max_age=600)
    return response


async def login(request):
    if not configured_hash():
        return JSONResponse({"detail": "The site password has not been configured."}, status_code=503)
    payload = bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload) > 2048:
            return JSONResponse({"detail": "Check the password."}, status_code=413)
    try:
        body = json.loads(payload)
        password = body.get("password", "")
    except (ValueError, AttributeError):
        password = ""
    now = time.time()
    address = token_id(request.client.host if request.client else "local")
    with login_lock:
        recent = [a for a in db.all_rows("login_attempts") if a["address"] == address and a["created"] > now - 900]
        if len(recent) >= 10:
            return JSONResponse({"detail": "Too many attempts. Try again in 15 minutes."}, status_code=429, headers={"Retry-After": "900"})
        if not isinstance(password, str) or not verify_password(password):
            db.insert("login_attempts", {"id": secrets.token_hex(16), "address": address})
            return JSONResponse({"detail": "That password isn’t right. Try again."}, status_code=401)
    token = secrets.token_urlsafe(32)
    db.insert("sessions", {"id": token_id(token), "expires": now + SESSION_SECONDS, "revision": revision()})
    response = JSONResponse({"next": return_path(request.cookies.get("iswissq_return", "/"))})
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=SESSION_SECONDS, secure=request.url.scheme == "https")
    response.delete_cookie("iswissq_return")
    return response


def logout(request):
    token = request.cookies.get(COOKIE, "")
    if token:
        db.delete("sessions", token_id(token))
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE)
    return response


def unauthenticated(request):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Enter the site password to continue."}, status_code=401)
    next_path = request.url.path + ("?" + request.url.query if request.url.query else "")
    return RedirectResponse("/login?next=" + quote(next_path, safe=""), status_code=303)
