from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import math
import os
import re
import warnings
from pathlib import Path

import httpx
import numpy as np
import tifffile
from PIL import Image, ImageCms, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from pillow_heif import register_heif_opener

from .config import LOCAL_AI_URL, MAX_PIXELS, OPENAI_MODEL, PREVIEW_MODEL, STYLES
from .models import Settings

register_heif_opener(thumbnails=False, depth_images=False, aux_images=False)
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


class RendererError(ValueError):
    """A rejected request, with safe diagnostic identifiers rather than its body."""
    def __init__(self, response, *, cloud):
        details = {"http_status": response.status_code}
        try:
            error = response.json().get("error", {})
        except (ValueError, AttributeError):
            error = {}
        if isinstance(error, dict):
            for key in ("code", "type"):
                value = error.get(key)
                if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
                    details[key] = value
        request_id = response.headers.get("x-request-id", "")
        if re.fullmatch(r"[A-Za-z0-9_-]{1,160}", request_id):
            details["request_id"] = request_id
        self.details, self.cloud = details, cloud
        codes = {details.get("code"), details.get("type")}
        if cloud and codes & {"insufficient_quota", "billing_hard_limit_reached", "billing_not_active"}:
            message = "Cloud AI has reached its credit or spending limit. Check API billing before retrying."
        elif cloud and "rate_limit_exceeded" in codes:
            message = "Cloud AI is temporarily rate limited. Wait a minute before retrying."
        elif cloud and response.status_code == 401:
            message = "Cloud AI could not authenticate. Check the server's API credential."
        elif cloud and (response.status_code == 403 or "model_not_found" in codes):
            message = "Cloud AI does not have access to this model. Check its project and model permissions."
        else:
            message = f"The {'cloud' if cloud else 'local AI'} renderer returned HTTP {response.status_code}. Check its account, model access, and server settings."
        super().__init__(message + " Your image is retained. This request was not automatically retried.")


def normalize_source(path: Path, destination: Path):
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(path) as raw:
            source_format = raw.format
            frame_count = getattr(raw, "n_frames", 1)
            logging.getLogger("uvicorn.error").info("Photo container format=%s frames=%s pixels=%sx%s", source_format, frame_count, raw.width, raw.height)
            if source_format not in {"JPEG", "MPO", "PNG", "TIFF", "WEBP", "HEIF", "HEIC"}:
                raise ValueError("Use a HEIC, HEIF, JPEG, PNG, TIFF, or WebP image.")
            if source_format not in {"HEIF", "HEIC", "MPO"} and frame_count != 1:
                raise ValueError("Upload a single image, rather than a multipage or animated file.")
            # HEIF opens on its designated primary. MPO/JPEG opens on frame 0,
            # the primary still; additional images can be HDR gain maps or other auxiliary data.
            if source_format == "MPO":
                raw.seek(0)
            bits = getattr(raw, "tag_v2", {}).get(258, (8,))
            bits = bits if isinstance(bits, tuple) else (bits,)
            if raw.format == "TIFF" and len(raw.getbands()) >= 3 and max(bits) > 8:
                raise ValueError("This version prepares 8-bit color masters. Retain your 16-bit color original and upload an 8-bit tagged copy.")
            if raw.width * raw.height > MAX_PIXELS:
                raise ValueError(f"Source images are limited to {MAX_PIXELS / 1e6:g} megapixels.")
            raw.load()
            if raw.width < 2 or raw.height < 2:
                raise ValueError("Choose an image at least two pixels wide and high.")
            icc = raw.info.get("icc_profile")
            image = ImageOps.exif_transpose(raw)
            alpha = image.convert("RGBA").getchannel("A") if "A" in image.getbands() or "transparency" in raw.info else None
            native = image.copy() if image.mode in {"RGB", "CMYK"} else None if image.mode == "LAB" else image.convert("RGB")
            native_profile = icc or SRGB
            if icc:
                try:
                    image = ImageCms.profileToProfile(image.convert("RGB") if image.mode not in {"RGB", "CMYK", "LAB"} else image, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.ImageCmsProfile(io.BytesIO(SRGB)), outputMode="RGB")
                except Exception as error:
                    raise ValueError("The embedded color profile could not be converted. Export a tagged sRGB image and try again.") from error
                color_note = "Embedded source ICC preserved for original-artwork masters; previews and art conversion use sRGB."
            else:
                if image.mode in {"CMYK", "LAB"}:
                    raise ValueError("This image needs an embedded source ICC profile. Export a tagged RGB TIFF or JPEG.")
                image = image.convert("RGB")
                color_note = "Untagged RGB interpreted as sRGB. Confirm the source color space before production."
            if native is None:
                native = image.copy()
                native_profile = SRGB
                color_note = "Tagged Lab converted to sRGB for preparation; the original source file is retained."
            if alpha:
                backing = Image.new("RGB", image.size, "white")
                backing.paste(image, mask=alpha)
                image = backing
                native_backing = Image.new("RGB", native.size, "white")
                native_backing.paste(native.convert("RGB"), mask=alpha)
                native = native_backing
                color_note += " Transparency composited on a digital white canvas; this does not define white ink."
            # Do not distribute camera location or other source EXIF in prepared files.
            image.info.pop("exif", None)
            image.info.pop("xmp", None)
            native.info.pop("exif", None)
            native.info.pop("xmp", None)
            if raw.format == "HEIF" and raw.info.get("bit_depth", 8) > 8:
                color_note += " HEIC decoded to 8-bit color for these masters; retain the original for HDR/high-bit-depth work."
            if source_format == "MPO":
                color_note += " Multi-picture JPEG: primary still photo prepared. Additional frames, including any HDR gain map, are not applied; the original container is retained."
            image.save(destination, "PNG", icc_profile=SRGB)
            native.save(destination.with_name("source-native.tif"), "TIFF", icc_profile=native_profile)
            thumb = image.copy()
            thumb.thumbnail((1000, 1000))
            thumb.save(destination.with_name("original-preview.jpg"), quality=88, icc_profile=SRGB)
            with path.open("rb") as original:
                checksum = hashlib.file_digest(original, "sha256").hexdigest()
            return {"width": image.width, "height": image.height, "source_format": source_format, "frame_count": frame_count, "color_note": color_note, "native_mode": native.mode, "native_icc": ImageCms.getProfileName(ImageCms.ImageCmsProfile(io.BytesIO(native_profile))).strip(), "source_sha256": checksum}


def fitted(image: Image.Image, size, fit="contain"):
    if fit == "crop":
        return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
    return ImageOps.pad(image, size, method=Image.Resampling.LANCZOS, color="white")


def offline_art(image: Image.Image, settings: Settings, progress, *, draft=False):
    image = image.convert("RGB")
    if settings.style == "original":
        return image
    limit = 400 if draft else 1800
    image.thumbnail((limit, limit))
    strength = settings.strength
    base = image.filter(ImageFilter.MedianFilter(3))
    style = settings.style
    if style == "charcoal":
        gray = ImageOps.grayscale(base)
        edge = gray.filter(ImageFilter.FIND_EDGES)
        a = np.array(gray, dtype=np.float32)
        e = np.array(edge, dtype=np.float32)
        art = np.clip(235 - (255 - a) * .7 - e * .6, 0, 255).astype("uint8")
        return Image.blend(image, Image.fromarray(art).convert("RGB"), strength)
    if style == "hokusai":
        base = ImageOps.posterize(base, 4)
        base = ImageEnhance.Color(base).enhance(.6)
        edge = np.array(base.convert("L").filter(ImageFilter.FIND_EDGES)) > 38
        arr = np.array(base).copy()
        arr[edge] = (38, 65, 70)
        return Image.blend(image, Image.fromarray(arr), strength)
    if style == "watercolor":
        base = ImageEnhance.Color(base.filter(ImageFilter.GaussianBlur(1.1))).enhance(.8)
        base = Image.blend(base, Image.new("RGB", base.size, "#fbf8ec"), .18)
    elif style == "monet":
        base = ImageEnhance.Color(base).enhance(1.12)
        base = Image.blend(base, Image.new("RGB", base.size, "#f0e5eb"), .07)
    elif style == "cezanne":
        base = ImageOps.posterize(base, 5)
        base = ImageEnhance.Color(base).enhance(.9)
    else:
        base = ImageEnhance.Color(base).enhance(1.2 if style == "vangogh" else 1.08)
        base = ImageEnhance.Contrast(base).enhance(1.04)
    field = np.array(base.convert("L").filter(ImageFilter.GaussianBlur(4)), dtype=np.float32)
    gy, gx = np.gradient(field)
    angles = np.arctan2(gy, gx) + np.pi / 2
    pixels = np.array(base)
    paint = base.copy()
    draw = ImageDraw.Draw(paint)
    rng = np.random.default_rng(47)
    spacing = {"monet": 6, "watercolor": 9, "knife": 14}.get(style, 8)
    total = max(1, math.ceil(base.height / spacing))
    for row, y in enumerate(range(0, base.height, spacing)):
        if row % 16 == 0:
            progress(.12 + row / total * .68, "Painting directional brush marks")
        for x in range(0, base.width, spacing):
            px = min(base.width - 1, max(0, x + int(rng.integers(-spacing, spacing + 1))))
            py = min(base.height - 1, max(0, y + int(rng.integers(-spacing, spacing + 1))))
            angle = float(angles[py, px])
            if style == "monet":
                angle += float(rng.uniform(-1, 1))
            length = spacing * (2.6 if style == "knife" else 1.8)
            color = tuple(np.clip(pixels[py, px].astype(float) + rng.uniform(-8, 8), 0, 255).astype(int))
            draw.line((px, py, px + math.cos(angle) * length, py + math.sin(angle) * length), fill=color, width=max(2, int(spacing * .55)))
    return Image.blend(image, paint, strength)


def cloud_draft_size(size):
    """The provider requires >=655,360 pixels, 16-pixel edges and <=3:1 aspect."""
    ratio = min(3, max(1 / 3, size[0] / size[1]))
    return (math.ceil(math.sqrt(655360 * ratio) / 16) * 16,
            math.ceil(math.sqrt(655360 / ratio) / 16) * 16)


def artwork_instruction(settings, *, draft=False, interpretation=None):
    style = next(s for s in STYLES if s["id"] == settings.style)
    if settings.style == "original":
        prompt = "Edit the supplied image while retaining its original visual style and photographic or artistic character."
    else:
        prompt = (f"Transform this supplied image into a fine-art work inspired by {style['prompt']}. "
                  f"Artistic interpretation strength: {settings.strength:.0%}. Show intentional, coherent brushwork.")
    prompt += " Keep the original aspect ratio. Preserve the subject, identity, pose, composition and recognizable landmarks except where an explicit edit below requires a change. Do not add a frame, mat, watermark, signature or new text unless explicitly requested. Return the finished artwork alone."
    if not draft and settings.artwork_prompt:
        prompt += ("\nApply these user-requested edits in the SAME finished image as the artwork conversion. "
                   "These explicit edits take priority over the default preservation instructions. "
                   "Preserve all other content. Reconstruct removed areas naturally in the chosen style."
                   "\nUser's original artwork request:\n" + settings.artwork_prompt)
        if interpretation:
            prompt += "\nReviewed interpretation (the original request remains authoritative):\n" + interpretation
    return prompt


def ai_art(source: Path, settings: Settings, progress, *, draft=False, usage_callback=None, interpretation=None):
    image = Image.open(source).convert("RGB")
    draft_size = cloud_draft_size(image.size)
    input_bounds = draft_size if draft and settings.engine == "cloud" else (400, 400) if draft else (2048, 2048)
    image.thumbnail(input_bounds)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    prompt = artwork_instruction(settings, draft=draft, interpretation=interpretation)
    progress(.12, "Creating a quick AI draft" if draft else "AI is interpreting your image; waiting for the renderer")
    with httpx.Client(timeout=httpx.Timeout(600, connect=20), follow_redirects=False, trust_env=False) as client:
        if settings.engine == "cloud":
            key = os.environ.get("OPENAI_API_KEY")
            if not key:
                raise ValueError("Cloud AI is not configured on this server.")
            scale = min(3072 / max(image.size), 2160 / min(image.size))
            print_size = tuple(max(16, round(v * scale / 16) * 16) for v in image.size)
            if image.width / image.height > 3:
                print_size = (3072, 1024)
            elif image.width / image.height < 1 / 3:
                print_size = (1024, 3072)
            size = draft_size if draft else print_size
            options = {"output_format": "jpeg", "output_compression": 75} if draft else {"output_format": "png"}
            model = PREVIEW_MODEL if draft else OPENAI_MODEL
            if draft and model.startswith(("gpt-image-2.6-", "gpt-image-2.5-")):
                options["complexity"] = "low"
            response = client.post("https://api.openai.com/v1/images/edits", headers={"Authorization": "Bearer " + key}, json={"model": model, "images": [{"image_url": "data:image/png;base64," + encoded}], "prompt": prompt, "size": f"{size[0]}x{size[1]}", "quality": "low" if draft else "high", "n": 1, **options})
        else:
            if not LOCAL_AI_URL:
                raise ValueError("Connect a local AI worker first.")
            headers = {"Authorization": "Bearer " + os.environ["ISWISSQ_LOCAL_AI_TOKEN"]} if os.environ.get("ISWISSQ_LOCAL_AI_TOKEN") else {}
            scale = min(1, (400 if draft else 1024) / max(image.size))
            size = [max(64, int(v * scale) // 8 * 8) for v in image.size]
            response = client.post(LOCAL_AI_URL + "/sdapi/v1/img2img", headers=headers, json={"init_images": [encoded], "prompt": prompt, "negative_prompt": "frame, watermark, signature, text", "steps": 10 if draft else 24, "denoising_strength": settings.strength * .7, "width": size[0], "height": size[1], "resize_mode": 0, "batch_size": 1, "n_iter": 1})
        if response.status_code >= 400:
            raise RendererError(response, cloud=settings.engine == "cloud")
        payload = response.json()
        if settings.engine == "cloud" and usage_callback:
            usage_callback(model, payload.get("usage"))
    data = payload.get("data", [{}])[0].get("b64_json") if settings.engine == "cloud" else (payload.get("images") or [None])[0]
    if not data:
        raise ValueError("The AI renderer did not return an image.")
    decoded = base64.b64decode(data.split(",", 1)[-1], validate=True)
    if len(decoded) > 80 * 1024 * 1024:
        raise ValueError("The renderer returned an unexpectedly large image.")
    image = Image.open(io.BytesIO(decoded)).convert("RGB")
    output_limit = max(draft_size) if draft and settings.engine == "cloud" else 400 if draft else 3072
    image.thumbnail((output_limit, output_limit))
    return image


RELIEF_METHOD = "visible-mark-ridges-v1"


def _shift_edge(array, dx, dy):
    radius = max(abs(dx), abs(dy))
    padded = np.pad(array, radius, mode="edge")
    return padded[radius + dy:radius + dy + array.shape[0], radius + dx:radius + dx + array.shape[1]]


def relief_fields(image, brush="follow"):
    """Estimate relief at visible mark pixels, without coordinate-generated texture.

    Multi-scale Hessian curvature locates narrow ridges/valleys. Two-sided
    prominence rejects monotone edges and broad scene gradients. Both contrast
    polarities are allowed: pigment color alone does not establish paint height.
    This is image-derived estimated relief, not measured physical topography.
    """
    source_size = image.size
    small = image.convert("RGB")
    small.thumbnail((2400, 2400))
    gray = small.convert("L")
    original = np.asarray(gray, dtype="float32") / 255
    # A robust local baseline separates a narrow painted mark from a flat gap
    # between marks. Bound this relatively expensive filter for large originals.
    baseline = gray.copy()
    baseline.thumbnail((1200, 1200))
    baseline = baseline.filter(ImageFilter.MedianFilter(27)).resize(gray.size, Image.Resampling.BILINEAR)
    detail = original - np.asarray(baseline, dtype="float32") / 255
    response = np.zeros((small.height, small.width), dtype="float32")
    scales = {"fine": (.7, 1.3, 2.2), "knife": (1.6, 3.2, 6.4)}.get(brush, (.8, 1.6, 3.2, 6.4))
    floor = 2.5 / 255
    for sigma in scales:
        smooth = np.asarray(gray.filter(ImageFilter.GaussianBlur(sigma)), dtype="float32") / 255
        gy, gx = np.gradient(smooth)
        dyy, dyx = np.gradient(gy)
        dxy, dxx = np.gradient(gx)
        cross = (dxy + dyx) * .5
        trace = dxx + dyy
        discriminant = np.sqrt(np.maximum(0, (dxx - dyy) ** 2 + 4 * cross ** 2))
        first, second = (trace + discriminant) * .5, (trace - discriminant) * .5
        first_is_normal = np.abs(first) >= np.abs(second)
        normal = np.where(first_is_normal, first, second)
        tangent = np.where(first_is_normal, second, first)
        # Eigenvector direction of the curvature across each mark.
        angle = .5 * np.arctan2(2 * cross, dxx - dyy) + np.where(first_is_normal, 0, np.pi / 2)
        direction = np.rint(angle * 4 / np.pi).astype("int8") % 4
        radius = max(1, math.ceil(sigma * 2))
        prominence = np.zeros_like(response)
        for index, (dx, dy) in enumerate(((radius, 0), (radius, radius), (0, radius), (-radius, radius))):
            plus, minus = _shift_edge(smooth, dx, dy), _shift_edge(smooth, -dx, -dy)
            raw_plus, raw_minus = _shift_edge(original, dx, dy), _shift_edge(original, -dx, -dy)
            bright = np.minimum(np.minimum(smooth - plus, smooth - minus), np.minimum(original - raw_plus, original - raw_minus))
            dark = np.minimum(np.minimum(plus - smooth, minus - smooth), np.minimum(raw_plus - original, raw_minus - original))
            bright = np.minimum(bright, detail)
            dark = np.minimum(dark, -detail)
            prominence = np.where(direction == index, np.maximum(bright, dark), prominence)
        linearity = np.clip(1 - np.abs(tangent) / (np.abs(normal) + 1e-6), 0, 1)
        curvature = np.maximum(0, np.abs(normal) * sigma * sigma - floor * .25)
        detected = np.sqrt(np.maximum(0, prominence - floor) * curvature) * (.25 + .75 * linearity)
        response = np.maximum(response, detected)
    # Absolute contrast floor prevents faint noise being expanded to full build.
    selected = response[response > 0]
    reference = max(.04, float(np.percentile(selected, 99.5))) if selected.size else .04
    height = np.clip(response / reference, 0, 1) ** .85
    # Smooth in float precision; retain continuous levels for the 16-bit master.
    height = height * .8 + (_shift_edge(height, 1, 0) + _shift_edge(height, -1, 0)) * .1
    height = height * .8 + (_shift_edge(height, 0, 1) + _shift_edge(height, 0, -1)) * .1
    return {"height": Image.fromarray(height), "source_size": source_size, "method": RELIEF_METHOD,
            "coverage": round(float(np.mean(height > .05)), 4)}


def placed_strip(image, size, y, rows, fit, fill=0, source_size=None, resample=Image.Resampling.LANCZOS):
    """One shared placement transform for color and source-derived relief."""
    w, h = size
    sw, sh = source_size or image.size
    mx, my = image.width / sw, image.height / sh
    if fit == "crop":
        ratio = w / h
        crop_w, crop_h = min(sw, sh * ratio), min(sh, sw / ratio)
        left, top = (sw - crop_w) / 2, (sh - crop_h) / 2
        return image.resize((w, rows), resample, box=(left * mx, (top + y * crop_h / h) * my, (left + crop_w) * mx, (top + (y + rows) * crop_h / h) * my))
    scale = min(w / sw, h / sh)
    draw_w, draw_h = max(1, round(sw * scale)), max(1, round(sh * scale))
    left, top = (w - draw_w) // 2, (h - draw_h) // 2
    start, end = max(y, top), min(y + rows, top + draw_h)
    row = Image.new(image.mode, (w, rows), fill)
    if end > start:
        piece = image.resize((draw_w, end - start), resample, box=(0, (start - top) * sh / draw_h * my, sw * mx, (end - top) * sh / draw_h * my))
        row.paste(piece, (left, start - y))
    return row


def height_strip(fields, size, y, rows, settings, content_box=None):
    height = np.array(placed_strip(fields["height"], size, y, rows, settings.fit, source_size=fields["source_size"], resample=Image.Resampling.BILINEAR), dtype="float32")
    height *= settings.relief
    if content_box:
        left, top, right, bottom = content_box
        xx, yy = np.arange(size[0])[None, :], np.arange(y, y + rows)[:, None]
        height *= (xx >= left) & (xx < right) & (yy >= top) & (yy < bottom)
    return np.clip(height, 0, 1)


def surface_preview(color, heights, light=35):
    color = np.asarray(color.convert("RGB"), dtype=np.float32) / 255
    z = np.asarray(heights, dtype=np.float32)
    if z.max() > 1:
        z = z / 65535
    gy, gx = np.gradient(z)
    a = math.radians(light)
    shade = np.clip(1 + (gx * math.cos(a) + gy * math.sin(a)) * 2.5, .35, 1.6)
    return Image.fromarray(np.clip(color * shade[..., None] * 255, 0, 255).astype("uint8"))


def write_surface_preview(artwork: Path, output: Path, settings: Settings):
    """A bounded local simulation: no AI or full-size artwork files."""
    image = Image.open(artwork).convert("RGB")
    image.thumbnail((960, 960))
    edge = min(960, max(image.size))
    ratio = settings.width / settings.height
    size = (edge, max(2, round(edge / ratio))) if ratio >= 1 else (max(2, round(edge * ratio)), edge)
    color = fitted(image, size, settings.fit)
    fields = relief_fields(image, settings.brush)
    scale = min(size[0] / image.width, size[1] / image.height)
    dw, dh = round(image.width * scale), round(image.height * scale)
    left, top = (size[0] - dw) // 2, (size[1] - dh) // 2
    box = (left, top, left + dw, top + dh) if settings.fit == "contain" else None
    heights = np.rint(height_strip(fields, size, 0, size[1], settings, box) * 65535).astype("uint16")
    Image.fromarray(heights).save(output / "height.png")
    color.save(output / "color-preview.jpg", quality=85, icc_profile=SRGB)
    surface_preview(color, heights).save(output / "surface.jpg", quality=85, icc_profile=SRGB)
    return {"files": ["surface.jpg", "height.png", "color-preview.jpg"], "pixels": list(size), "approximate": True, "message": "Image-derived surface estimate", "relief_method": RELIEF_METHOD, "relief_coverage": fields["coverage"]}


def write_masters(artwork: Path, output: Path, settings: Settings, progress):
    native = Image.open(artwork)
    profile = native.info.get("icc_profile") or SRGB
    color = native.copy() if native.mode in {"RGB", "CMYK"} else native.convert("RGB")
    display = ImageCms.profileToProfile(color, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.ImageCmsProfile(io.BytesIO(SRGB)), outputMode="RGB")
    size = settings.pixels()
    ratio = size[0] / size[1]
    progress(.03, "Detecting visible paint marks")
    fields = relief_fields(display, settings.brush)
    w, h = size
    scale = min(w / color.width, h / color.height)
    dw, dh = max(1, round(color.width * scale)), max(1, round(color.height * scale))
    content_box = ((w - dw) // 2, (h - dh) // 2, (w - dw) // 2 + dw, (h - dh) // 2 + dh) if settings.fit == "contain" else None
    strip = min(128, h)
    def colors():
        for y in range(0, h, strip):
            count = min(strip, h - y)
            progress(.08 + .43 * y / h, f"Preparing color · row {min(y + count, h):,} of {h:,}")
            yield np.asarray(placed_strip(color, size, y, count, settings.fit, fill=(0, 0, 0, 0) if color.mode == "CMYK" else "white"))
    channels = 4 if color.mode == "CMYK" else 3
    tifffile.imwrite(output / "color.tif", colors(), shape=(h, w, channels), dtype="uint8", photometric="separated" if color.mode == "CMYK" else "rgb", rowsperstrip=strip, resolution=(settings.ppi, settings.ppi), resolutionunit="INCH", metadata=None, extratags=[(34675, "B", len(profile), profile, False)])
    def heights():
        for y in range(0, h, strip):
            count = min(strip, h - y)
            progress(.52 + .38 * y / h, f"Building relief · row {min(y + count, h):,} of {h:,}")
            yield np.rint(height_strip(fields, size, y, count, settings, content_box) * 65535).astype("uint16")
    tifffile.imwrite(output / "relief.tif", heights(), shape=(h, w), dtype="uint16", photometric="minisblack", rowsperstrip=strip, resolution=(settings.ppi, settings.ppi), resolutionunit="INCH", metadata=None, description="Normalized image-derived estimated brush relief: 0=no build; 65535=maximum requested relative build. Not a measured physical height.")
    preview = fitted(display, (max(2, round(1100 * ratio)), 1100) if ratio < 1 else (1100, max(2, round(1100 / ratio))), settings.fit)
    # Sample the actual output map, rather than generating a separate preview texture.
    data = tifffile.memmap(output / "relief.tif")
    stride = max(1, math.ceil(max(data.shape) / 1600))
    height = Image.fromarray(np.array(data[::stride, ::stride])).resize(preview.size, Image.Resampling.BILINEAR)
    del data
    height.save(output / "height.png")
    preview.save(output / "color-preview.jpg", quality=90, icc_profile=SRGB)
    surface_preview(preview, np.asarray(height)).save(output / "surface.jpg", quality=90, icc_profile=SRGB)
    return {"relief_method": RELIEF_METHOD, "relief_coverage": fields["coverage"], "pixels": list(size), "ppi": settings.ppi, "inches": list(settings.inches()), "artwork_pixels": list(Image.open(artwork).size), "relief_polarity": "black=zero; white=maximum relative build", "detail_note": "Print pixels include interpolation; enlargement does not establish new source detail.", "files": ["color.tif", "relief.tif", "color-preview.jpg", "height.png", "surface.jpg"]}


def inspect_tiff(path: Path):
    with tifffile.TiffFile(path) as file:
        page = file.pages[0]
        x = page.tags["XResolution"].value
        y = page.tags["YResolution"].value
        icc = page.tags.get(34675)
        icc_space = None
        if icc:
            try:
                icc_space = ImageCms.ImageCmsProfile(io.BytesIO(icc.value)).profile.xcolor_space.strip()
            except (OSError, ValueError, ImageCms.PyCMSError):
                pass
        regions = sorted(zip(page.dataoffsets, page.databytecounts))
        complete = bool(regions) and all(start > 0 and count > 0 and start + count <= path.stat().st_size for start, count in regions)
        complete = complete and all(regions[i][0] >= regions[i - 1][0] + regions[i - 1][1] for i in range(1, len(regions)))
        if int(page.compression) == 1 and isinstance(page.bitspersample, int):
            complete = complete and sum(page.databytecounts) == page.imagewidth * page.imagelength * page.samplesperpixel * page.bitspersample // 8
        return {"width": page.imagewidth, "height": page.imagelength, "bits": page.bitspersample, "ppi": x[0] / x[1], "y_ppi": y[0] / y[1], "resolution_unit": int(page.tags["ResolutionUnit"].value), "icc": bool(icc), "icc_space": icc_space, "color_model": "RGB" if page.samplesperpixel == 3 else "CMYK" if page.samplesperpixel == 4 else "grayscale", "photometric": page.photometric.name, "orientation": page.tags["Orientation"].value if "Orientation" in page.tags else 1, "planar_config": int(page.planarconfig), "sample_format": int(page.sampleformat), "page_count": len(file.pages), "data_complete": complete}


def fingerprint(settings: dict, kind="preview"):
    keys = ["style", "strength", "engine"]
    values = {k: settings[k] for k in keys}
    # Drafts and local surface simulations intentionally precede optional edits.
    if kind not in {"preview", "surface"} and settings.get("artwork_prompt", "").strip():
        values["artwork_prompt"] = settings["artwork_prompt"].strip()
    if kind not in {"preview", "artwork"}:
        values.update({k: settings[k] for k in ["width", "height", "unit", "ppi", "fit", "relief", "brush"]})
    # Separate quick drafts from artifacts created before draft rendering existed.
    renderer = {"draft_model": PREVIEW_MODEL} if kind in {"preview", "artwork"} and settings["engine"] == "cloud" else {}
    return hashlib.sha256(json.dumps({"pipeline": 6 if kind in {"preview", "artwork"} else 4, **renderer, **values}, sort_keys=True).encode()).hexdigest()


def quality_check(source: dict, settings: Settings):
    width, height = settings.inches()
    sw, sh = source["width"], source["height"]
    ratio = sw / sh
    target_ratio = width / height
    if settings.fit == "crop":
        used_w, used_h = (sh * target_ratio, sh) if ratio > target_ratio else (sw, sw / target_ratio)
        effective = min(used_w / width, used_h / height)
        crop_percent = round((1 - used_w * used_h / (sw * sh)) * 100)
        fit_note = f"Center crop removes about {crop_percent}% of the source area." if crop_percent else "Source and print have matching proportions."
    else:
        actual_w = min(width, height * ratio)
        actual_h = actual_w / ratio
        effective = sw / actual_w
        fit_note = "Fits the complete artwork with white canvas margins." if abs(ratio / target_ratio - 1) > .01 else "Source and print have matching proportions."
    level = "good" if effective >= settings.ppi else "enlargement"
    w, h = settings.pixels()
    return {"level": level, "title": "Enough source pixels" if level == "good" else "Enlargement needed", "effective_ppi": round(effective, 1), "target_ppi": settings.ppi, "target_pixels": [w, h], "megapixels": round(w * h / 1e6, 1), "fit_note": fit_note, "detail_note": "Pixel count is checked against your chosen PPI. This does not certify sharpness, color, or physical print quality.", "color_note": source["color_note"], "estimated_master_bytes": w * h * 5}
