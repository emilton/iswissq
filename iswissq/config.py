from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("ISWISSQ_DATA", ROOT / "data")).resolve()
EXPORTS = Path(os.environ.get("ISWISSQ_EXPORTS", DATA / "print-folder")).resolve()
MAX_PIXELS = int(os.environ.get("ISWISSQ_MAX_PIXELS", "80000000"))
MAX_UPLOAD = int(os.environ.get("ISWISSQ_MAX_UPLOAD_MB", "40")) * 1024 * 1024
OPENAI_MODEL = os.environ.get("ISWISSQ_OPENAI_MODEL", "gpt-image-2")
STUDIO_URL = "http://127.0.0.1:8793"
PREVIEW_MODEL = os.environ.get("ISWISSQ_PREVIEW_MODEL", "gpt-image-2.6-flare")
LOCAL_AI_URL = os.environ.get("ISWISSQ_LOCAL_AI_URL", "").rstrip("/")

STYLES = [
    {"id": "original", "name": "Keep original", "category": "Original", "description": "Preserve finished artwork", "prompt": "preserve the original artwork exactly"},
    {"id": "vangogh", "name": "Van Gogh", "category": "Artists", "description": "Expressive oil, flowing brushwork", "prompt": "Vincent van Gogh, expressive directional oil brushwork, rich complementary colors"},
    {"id": "monet", "name": "Monet", "category": "Artists", "description": "Soft light, broken color", "prompt": "Claude Monet, soft impressionist light and broken-color brushwork"},
    {"id": "hokusai", "name": "Hokusai", "category": "Artists", "description": "Woodblock lines and quiet color", "prompt": "Katsushika Hokusai, Japanese woodblock print, elegant contour lines and restrained colors"},
    {"id": "cezanne", "name": "Cézanne", "category": "Artists", "description": "Structured shapes, earthy color", "prompt": "Paul Cezanne, structured planes and constructive brushstrokes, earthy oil palette"},
    {"id": "oil", "name": "Classic oil", "category": "Styles", "description": "Rich color, traditional brushwork", "prompt": "traditional fine-art oil painting, rich natural color and visible brushwork"},
    {"id": "watercolor", "name": "Watercolor", "category": "Styles", "description": "Airy washes and paper grain", "prompt": "fine-art watercolor painting, translucent washes and delicate pigment on paper"},
    {"id": "knife", "name": "Palette knife", "category": "Styles", "description": "Broad marks and sculpted paint", "prompt": "impasto palette-knife painting, broad sculpted marks and tactile paint ridges"},
    {"id": "charcoal", "name": "Charcoal", "category": "Styles", "description": "Tonal drawing with soft edges", "prompt": "expressive charcoal drawing on fine paper, tonal modeling and soft edges"},
]
STYLE_IDS = {s["id"] for s in STYLES}



def initialize_dirs():
    for path in (DATA, DATA / "projects", DATA / "jobs", EXPORTS):
        path.mkdir(parents=True, exist_ok=True)


def engines():
    return [
        {"id": "offline", "name": "Offline studio", "available": True, "note": "Private painterly filters. No AI model or usage fee."},
        {"id": "cloud", "name": "Cloud AI", "available": bool(os.environ.get("OPENAI_API_KEY")), "note": "OpenAI image editing. Sends your photo to OpenAI; API usage is billed.", "model": OPENAI_MODEL},
        {"id": "local-ai", "name": "Local AI worker", "available": bool(LOCAL_AI_URL), "note": "Connect a local image-to-image AI worker, including a supported Mac Pro."},
    ]
