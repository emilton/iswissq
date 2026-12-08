from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path

from .imaging import RELIEF_METHOD, inspect_tiff
from .models import Settings


def safe_name(name):
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-")[:55] or "artwork"


def make_package(render_dir: Path, target: Path, project: dict, settings: Settings, progress):
    """Package registered portable masters; all production setup belongs in the RIP."""
    target.mkdir(parents=True, exist_ok=False)
    inches = settings.inches()
    for name in ("color.tif", "relief.tif"):
        progress(.1, "Copying aligned artwork masters")
        shutil.copyfile(render_dir / name, target / name)
    color = inspect_tiff(target / "color.tif")
    relief = inspect_tiff(target / "relief.tif")
    expected = settings.pixels()
    common_ok = all((item["width"], item["height"]) == expected and item["ppi"] == settings.ppi and item["y_ppi"] == settings.ppi and item["resolution_unit"] == 2 and item["orientation"] == 1 and item["planar_config"] == 1 and item["sample_format"] == 1 and item["page_count"] == 1 and item["data_complete"] for item in (color, relief))
    color_ok = color["bits"] == 8 and color["color_model"] in {"RGB", "CMYK"} and color["icc_space"] == color["color_model"] and color["photometric"] == {"RGB": "RGB", "CMYK": "SEPARATED"}.get(color["color_model"])
    relief_ok = relief["bits"] == 16 and relief["color_model"] == "grayscale" and relief["photometric"] == "MINISBLACK"
    if not (common_ok and color_ok and relief_ok):
        raise ValueError("Master geometry, profile, or bit-depth preflight failed")
    ticket = {
        "application": "iSwissQ", "schema": 2, "status": "file preflighted", "rip_verified": False, "physically_proofed": False,
        "project": {"id": project["id"], "name": project["name"]},
        "geometry": {"inches": inches, "pixel_width": color["width"], "pixel_height": color["height"], "ppi": settings.ppi, "fit": settings.fit, "mirror": False, "bleed": "not specified"},
        "source": project["source"], "settings": settings.model_dump(), "artwork_prompt": settings.artwork_prompt, "prompt_review": project.get("prompt_review") if settings.artwork_prompt else None,
        "color": {"master": "color.tif", "source_space": project["source"].get("native_icc", "embedded source profile") if settings.style == "original" and not settings.artwork_prompt else "sRGB", "color_model": color["color_model"], "conversion": "Original-artwork masters preserve source ICC/color values; converted artwork is sRGB. RIP operator to use the calibrated device/media profile."},
        "relief": {"master": "relief.tif", "bits": 16, "polarity": "0 = zero build; 65535 = maximum requested relative build", "height_units": "normalized; no physical millimeter claim", "method": RELIEF_METHOD, "description": "Estimated relief from visible ridge/valley marks in the final artwork; not measured physical height"},
        "checks": {"color_tiff": color, "relief_tiff": relief},
        "remaining": ["Configure color management and relief mapping in the RIP", "Confirm material, backing and finish in the shop workflow", "Inspect a representative physical color and texture test before the full print"],
    }
    (target / "job-ticket.json").write_text(json.dumps(ticket, indent=2, ensure_ascii=False))
    text = f"""{project['name']} - ARTWORK PACKAGE

Status: portable masters file-preflighted. RIP verification and physical proof remain outstanding.
Size: {inches[0]:.4f} x {inches[1]:.4f} inches at {settings.ppi} PPI.
Color: tagged {color['color_model']} TIFF; source profile is retained for original artwork. Convert with the actual calibrated printer/media profile in the RIP.
Relief: 16-bit grayscale, black=zero build and white=maximum relative build.
Relief is synthesized from the painted artwork. It does not measure the original surface.
Upsampling changes pixel count; it does not establish recovered source detail.

Map the relief master using the shop workflow in the RIP.
Do not use these files to infer head gap, curing, millimeters per pass, or installed ink channels.
Final color is separate so the RIP operator can select its correct quality and backing/finish.
Read job-ticket.json for the complete artwork settings and unverified dependencies.
No job is sent directly to a printer by iSwissQ.
"""
    (target / "READ-ME.txt").write_text(text)
    progress(.88, "Writing the print package")
    with zipfile.ZipFile(target / "print-package.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
        for file in sorted(target.iterdir()):
            if file.name != "print-package.zip":
                archive.write(file, file.name)
    return {"folder": target.name, "files": sorted(p.name for p in target.iterdir()), "checks": ticket["checks"], "status": "file preflighted"}
