from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import MAX_PIXELS, STYLE_IDS


class UploadEvent(BaseModel):
    model_config = {"extra": "forbid"}
    request_id: str = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")
    stage: Literal["picker_open", "picker_cancel", "picker_waiting", "selected", "read_complete", "upload_started", "completed", "failed", "canceled"]
    size: int | None = Field(None, ge=0, le=2**53-1)
    mime: Literal["image/heic", "image/heif", "image/jpeg", "image/png", "image/tiff", "image/webp", "video/quicktime", "other", "unknown"] = "unknown"
    code: Literal["empty_photo", "read_timeout", "unreadable_photo", "incomplete_photo", "too_large", "video_selected", "network_or_server", "none"] = "none"


class Settings(BaseModel):
    style: str = "original"
    strength: float = Field(.65, ge=.1, le=1)
    engine: Literal["offline", "cloud", "local-ai"] = "offline"
    aspect_locked: bool = True
    width: float = Field(12, gt=0)
    height: float = Field(12, gt=0)
    unit: Literal["in", "cm", "mm"] = "in"
    ppi: int = Field(200, ge=72, le=600)
    fit: Literal["contain", "crop"] = "contain"
    relief: float = Field(.4, ge=0, le=1)
    brush: Literal["follow", "fine", "knife"] = "follow"
    artwork_prompt: str = Field(default="", max_length=2000)

    @field_validator("artwork_prompt")
    @classmethod
    def clean_prompt(cls, value):
        return value.strip()

    @field_validator("style")
    @classmethod
    def valid_style(cls, value):
        if value not in STYLE_IDS:
            raise ValueError("Choose an available style")
        return value

    @model_validator(mode="after")
    def pixel_limit(self):
        if not all(math.isfinite(v) for v in (self.width, self.height, self.strength, self.relief)):
            raise ValueError("Settings must be finite numbers")
        if any(v < .25 - 1e-8 or v > 300 + 1e-8 for v in self.inches()):
            raise ValueError("Print dimensions must be between 0.25 and 300 inches, or the equivalent in cm or mm.")
        w, h = self.pixels()
        if w * h > MAX_PIXELS:
            raise ValueError(f"This server is limited to {MAX_PIXELS / 1e6:g} megapixels per artwork. Reduce the size or PPI.")
        return self

    def inches(self):
        factor = {"in": 1, "cm": 2.54, "mm": 25.4}[self.unit]
        return self.width / factor, self.height / factor

    def pixels(self):
        w, h = self.inches()
        # Unit conversion can put an exact integer a few ulps above itself.
        return math.ceil(w * self.ppi - 1e-9), math.ceil(h * self.ppi - 1e-9)


class JobRequest(BaseModel):
    kind: Literal["preview", "surface", "prepare", "export"]
    cloud_consent: bool = False
    setup_confirmed: bool = False
    request_id: str = Field(min_length=8, max_length=100)


class ProjectUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    settings: Settings
    interpret_prompt: bool = False

