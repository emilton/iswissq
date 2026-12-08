"""Separate internet-facing application: preview and ZIP links only, no studio."""
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse, PlainTextResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import ROOT
from .sharing import attach_routes, secure_response

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", *[h for h in os.environ.get("ISWISSQ_PUBLIC_HOST", "").split(",") if h]])


@app.middleware("http")
async def public_boundary(request, call_next):
    response = secure_response(await call_next(request))
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/favicon.svg")
def favicon():
    return FileResponse(ROOT / "web" / "favicon.svg", media_type="image/svg+xml")


@app.get("/robots.txt")
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /\n")


attach_routes(app)
