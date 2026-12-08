# Snapshot validation

Checked December 7, 2026, on Python 3.12.16. This record applies to the sanitized review copy.

| Check | Result |
| --- | --- |
| Python application suite: `python -m pytest -q` | 67 passed |
| JavaScript photo reader, surface viewer and forwarding proxy: `node --test tests/test_upload_reader.cjs tests/test_surface_preview.cjs public-studio/scripts/test-proxy.mjs` | 22 passed |
| Portable proxy build: `bash public-studio/scripts/build.sh` | Passed |
| Exact generated ESM artifact: `node public-studio/scripts/validate-artifact.mjs` | Passed |
| Python source and documented setup snippet syntax | Passed |
| Generic sharing scan: `python3 scripts/check-sharing.py` | No configured credential/identity patterns found |
| Local comparison with known private credential values and project-specific personal identifiers | No matches in the shared files |
| Synthetic JPEG samples | Visually inspected; no EXIF/GPS fields |

The Python tests emitted two dependency deprecation warnings concerning OpenTelemetry logs and Starlette's HTTPX test client. They did not fail validation. Tests use temporary project storage and mocked cloud requests; no paid generation or physical printing was performed.

The original Git repository had no commits and no remote. The prepared repository starts with a neutral author/committer identity and contains only the reviewed snapshot. The source ZIP excludes Git metadata and all ignored runtime/build files.

Generic Linux/systemd deployment, Docker installation, a recipient's cloud account/model access, RIP imports, and physical printing were not exercised in this review. The private live installation was unchanged. No public hosting destination or reuse license has been selected.
