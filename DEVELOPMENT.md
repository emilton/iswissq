# Development process

This is a curated description of the design and verification approach represented in the source and tests. The original workspace had no Git commits, so this snapshot cannot provide a commit-by-commit development history. Private conversation transcripts and installation logs are not included.

## Product direction

The project explores whether a person can start with finished artwork on a phone and prepare color and estimated relief files with very little interaction. Work was guided by user requirements and an AI coding agent, with project instructions and source-linked swissQprint research retained in `.agents/skills/swissqprint/`.

The active scope is artwork preparation. Earlier research includes machine, special-ink and cutting workflows, but the product has no equipment/material/finish configuration, and cutting is deferred. The current project profile and AGENTS.md take precedence over historical examples.

## Design decisions visible in the implementation

1. **Separate drafts from full-quality preparation.** Small style previews, local surface simulation and an explicit Review action keep long cloud work out of casual navigation. Cached full artwork can be reused when geometry or surface settings change.
2. **Preserve color and geometry.** Retain supported source profiles, record assumptions, derive registered color/relief files from a shared transform and inspect the exported TIFFs. Effective PPI describes source detail at final size.
3. **Treat relief as an estimate.** Multiscale image marks drive the height field. Flat areas and letterbox margins remain flat. The viewer is illustrative; its controls do not set measured microns or a production build recipe.
4. **Review optional edits before rendering.** Surface accepts an optional prompt. Review shows the agent's interpretation. An unreviewed or failed interpretation cannot authorize the full image edit.
5. **Run work durably on the server.** Persist jobs, permit cancellation and restart recovery, bound resource use and avoid duplicate paid calls.
6. **Keep private editing separate from public delivery.** Authenticate the studio and expose only prepared previews/packages through random, expiring tokens. Returning from a public page requires studio authentication.
7. **Test regressions at their boundaries.** Exercise image normalization, actual exported files, API access and retention, mocked provider adapters, native photo reading, viewer state and proxy request/response handling.

## Review route

Start the app with the synthetic landscape example, Keep original and an offline renderer. Follow Artwork → Surface → Review → Render → Output at a small output size. Inspect the resulting TIFF metadata, relief values, JSON ticket and ZIP. Then inspect the automated prompt-review tests and cloud adapter mocks to understand the optional AI path without using a paid connection.

Read `web/workflow.html` for the storyboard, `tests/test_print_pipeline.py` for file behavior, `tests/test_artwork_prompts.py` for optional edits and `tests/test_access_and_retention.py` / `tests/test_public_sharing.py` for the access boundary.

## Discussion with swissQprint

- Is the registered color TIFF plus normalized grayscale relief TIFF and JSON ticket a useful portable handoff?
- What official import formats and channel mappings should an integration use for a specific current printer, controller and RIP?
- How should image-derived relative relief be calibrated into an operator-approved build strategy on real material?
- Which representative artwork and physical proofs would establish acceptable registration, surface appearance and color?
- Which parts should remain explicitly owned by the RIP/operator rather than by an artwork-preparation app?

These are open production questions. No machine-specific recipe, calibrated material profile, RIP verification or physical proof is represented as completed.
