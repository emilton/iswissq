# iSwissQ

A mobile-first artwork preparation prototype for discussion with swissQprint. It takes finished images through **Artwork → Surface → Review → Render → Output**, producing registered color and 16-bit grayscale relief TIFFs, a job ticket and a downloadable package.

This repository is a sanitized source snapshot for technical review. It includes the application, automated tests, synthetic sample artwork and the agent's research instructions. Private credentials, uploaded artwork, project databases, hosting-account metadata and installation-specific deployment records are excluded. See [SHARING.md](SHARING.md) for the scrub details and [DEVELOPMENT.md](DEVELOPMENT.md) for the development process and discussion points.

## Scope

The studio prepares portable artwork. It has no printer, ink, material, finish or RIP settings. No production printer/RIP combination or substrate has been selected, and no physical proofs have been performed. Packages explicitly record `rip_verified: false` and `physically_proofed: false`. This is an independent prototype; no swissQprint endorsement or production certification is claimed.

Relief is estimated from visible image marks. It does not measure paint height or establish physical build thickness, gloss, adhesion or color accuracy. Production mapping, calibrated profiles, layer order and proofing belong in the actual RIP and print workflow. Cutting is deferred.

## Workflow

| Stage | Behavior |
| --- | --- |
| Upload | Finished HEIC/HEIF, JPEG, PNG, WebP or supported TIFF; synthetic examples are bundled. |
| Artwork | Choose a style and final dimensions/PPI. Style previews use a small draft. |
| Surface | Inspect a local relief simulation and optionally enter an artwork prompt. |
| Review | Confirm settings, quality checks and the agent's interpretation of the prompt. |
| Render | Explicitly start full-quality artwork preparation. The durable server queue continues if the browser closes. |
| Output | Review registered masters and the file preflight; save the package or generate a token-scoped download link when configured. |

There are no painting tools or required manual image edits. A blue button advances the current stage; optional controls follow it. Size starts at 12 inches wide with the image's aspect ratio locked. Native AI detail and interpolated output pixels are distinguished. The [workflow storyboard](web/workflow.html) can be viewed through the running app at `/workflow.html`.

## Run locally

Use Python 3.12 or newer. The frontend has no build step or external font/CDN dependency.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
```

Create an authentication hash with a hidden password prompt. The file is private and ignored by Git:

```sh
.venv/bin/python - <<'PY'
from getpass import getpass
from pathlib import Path
import os
from iswissq.auth import password_hash
path = Path('.env')
if path.exists():
    raise SystemExit('.env already exists; preserve it and edit privately.')
password = getpass('Studio password (8–256 characters): ')
if not 8 <= len(password) <= 256:
    raise SystemExit('Use 8–256 characters.')
with open(path, 'x', opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
    f.write('ISWISSQ_PASSWORD_HASH=' + password_hash(password) + '\n')
PY
set -a
. ./.env
set +a
.venv/bin/python -m uvicorn iswissq.app:app --host 127.0.0.1 --port 8793
```

Open **http://127.0.0.1:8793/**. The app fails closed without a configured password. Data defaults to `data/`, and prepared packages to `data/print-folder/`. Keep one Uvicorn process because the app owns one persistent job scheduler. `.env` is loaded by the shell above; the application does not load it automatically.

Original artwork and offline rendering require no API key. Cloud styles and optional prompt interpretation require your own `OPENAI_API_KEY` in the server environment. Defaults are defined in `iswissq/config.py` and `iswissq/prompts.py`; model availability depends on the provider account. Do not add keys to source or browser code. The local AI connector targets an already-installed AUTOMATIC1111-compatible `/sdapi/v1/img2img` service. `.env.example` lists optional settings without credentials.

For a small end-to-end check, use the synthetic landscape example at 1 inch wide and 100 PPI with Keep original / Offline studio. The sample preview itself makes no cloud request.

## Files and checks

Color masters preserve supported source RGB/CMYK values and embedded ICC profiles for original artwork. Art-converted masters and previews use sRGB. Untagged RGB is explicitly recorded as assumed sRGB; untagged CMYK/Lab is rejected. Supported tagged Lab is converted and recorded. Color masters are 8-bit; relief masters are 16-bit grayscale. The pipeline checks pixel dimensions, physical geometry, aspect ratio/crop, effective PPI, color tagging, upload size and resource budgets. These checks do not certify perceived sharpness or physical color.

Color and relief use the same placement transform. White letterbox margins have zero relief. Drafts never become print masters. Full-quality artwork is reused when only final dimensions or surface settings change. Prompt interpretation is cached for the unchanged project prompt; the full render combines the prompt, reviewed interpretation and selected style.

## Access and retention

The studio uses a shared password rather than individual user accounts. Anyone with it shares project, settings and deletion permissions and any configured paid rendering connection. Sessions use opaque HttpOnly/SameSite=Strict cookies and expire after seven days. Password changes invalidate existing sessions.

The separate `iswissq.public_app` exposes token-scoped prepared previews and packages, with no studio login, upload or API surface. A download page shows the picture, Download and Back to project; returning to Artwork requires studio sign-in. Generated links require `ISWISSQ_PUBLIC_URL`. Set `ISWISSQ_STUDIO_URL` for the authenticated return/canonical origin; the scrubbed default is localhost. Configure actual trusted hosts explicitly before deploying.

Projects and download links expire 30 days after creation. Reopening does not reset retention. Deletion revokes links and removes owned files. Use the native installer's daily cleanup timer or schedule `python -m iswissq.cleanup` for other installations.

## Validation

```sh
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
node --test tests/test_upload_reader.cjs tests/test_surface_preview.cjs
node --test public-studio/scripts/test-proxy.mjs
bash public-studio/scripts/build.sh
node public-studio/scripts/validate-artifact.mjs
python3 scripts/check-sharing.py
```

The Python suite uses temporary project storage, removes the real cloud key from its environment and mocks cloud requests. The JavaScript suites cover photo reading, relief viewing and the forwarding proxy. No paid rendering or physical printing is required for these checks. [VALIDATION.md](VALIDATION.md) records the checks performed for this snapshot.

## Installation and code map

The generic Linux user-service installer is `python3 scripts/install.py --set-password`. It creates a private environment and data directories under the current user's home, listens on loopback and configures a daily 03:15 UTC cleanup timer. The optional nginx hostname helper needs an administrator and local DNS configuration; it keeps `http://iswissq/` in the address bar. Docker Compose also binds the studio to loopback; prepare `print-folder/` for container UID 1000 and supply your private `.env` before running it. Neither route configures a printer or RIP.

| Location | Responsibility |
| --- | --- |
| `iswissq/app.py`, `models.py`, `db.py` | Private API, validated artwork settings and persistent state |
| `iswissq/imaging.py`, `exporting.py` | Image normalization, relief, masters, preflight and packaging |
| `iswissq/prompts.py`, `costs.py` | Optional prompt interpretation and estimated cloud usage |
| `iswissq/queue.py`, `worker.py` | Durable background preparation, cancellation and recovery |
| `iswissq/auth.py`, `cleanup.py` | Authentication and retention |
| `iswissq/sharing.py`, `public_app.py` | Token-scoped download surface |
| `web/` | Mobile-first UI, local surface viewer and synthetic samples |
| `public-studio/` | Optional ESM forwarding proxy and security tests |
| `deploy/` | Generic nginx example and sandbox/relay reference helpers |
| `.agents/skills/swissqprint/` | Research notes, sources and agent instructions |

No license grant has been selected for this review snapshot. Sharing it for review does not by itself specify redistribution or reuse terms. Original source links are retained in the research bibliography.
