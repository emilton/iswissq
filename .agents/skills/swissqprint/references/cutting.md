# Matching print and cut files

Approved by the user on 2026-12-04. The app should prepare matching cut files for recent cutter builds, approximately 2021 onward, alongside the print/relief package. Keep interaction minimal: saved cutter/material/finish presets, automatic preparation, and a read-only alignment preview. No required drawing or contour editing.

## Equipment scope

The user says recent equipment is available, but no cutter brand/model, control-software version, or configured tools have been confirmed. Do not infer a cutter brand from swissQprint. Recent manufacture is an eligibility criterion, not evidence of compatibility with one universal format. Progress with portable geometry while preserving these unknowns; do not repeatedly ask for details already known to be unavailable.

Caldera lists generic and branded workflows, including ZCC, Kongsberg PDF, and Summa GoProduce/GoSign, with format, version, and licensing differences. [S50](sources.md#s50) Treat these as integration candidates, not installed equipment or verified app support.

## Simple default behavior

For a finished rectangular image, derive a rectangular trim contour from the agreed final size. Retain a supplied production contour when its import and operation mapping are supported. Do not infer silhouette cuts from photographic edges or texture/brushstroke ridges. Complex shape extraction is outside the initial rectangular print-preparation scope unless requested.

When a configured preset includes cutting, create the matching file automatically; keep an explicit no-cut choice for jobs that do not require it. Do not require an extra editor or per-job technical setup. The default rectangle is a project implementation recommendation, not a cutter manufacturer's requirement.

## Shared geometry

Generate print, relief, and cut data from one authoritative layout. Record final trim dimensions, physical units, artwork scale, placement/origin, fit or crop, rotation, and mirror transforms. Bleed belongs outside the intended trim path; registration margins enlarge the production layout without silently changing the product size. Define wrap/hem/routing allowances through the saved finishing recipe.

Use the same transforms for print and cut. A move or rotation introduced by nesting must update both. Preserve job/revision and sheet IDs so the cut file identifies the exact printed sheet, including multi-panel or repeated-image layouts.

## Registration and machine handoff

One component owns registration: the app or the RIP. If the RIP supplies marks, reserve its required layout space and identify the corresponding cut workflow. Do not invent mark patterns, barcodes, or contour layers without documentation for the target system. Do not add a second set of marks to an already prepared layout.

Deliver vector geometry in the selected workflow's supported format. PDF and DXF can be exchange formats for compatible systems; a format name alone does not establish machine readiness. ZCC supports vector import and third-party job exchange, but a public feature page is not a complete proprietary schema. Use its documented integration or a supported intermediary rather than guessing a ZCC file. [S52](sources.md#s52)

Reuse operator-configured material and operation mappings. Caldera documents associations between printer media, cutter materials, contour names, and cutting methods; availability varies with the driver. [S51](sources.md#s51) Map trim, kiss cut, routing, or crease operations only when applicable to the configured job. Retain proven tool, depth, speed, force, and compensation settings in the appropriate RIP/cutter recipe. A generated outline must not invent these parameters.

For PrintFactory, verify the installed Layout/cutter-driver workflow. Its print-and-cut training establishes the workflow entry point, not universal output settings. [S53](sources.md#s53)

## Verification and package contents

Check actual exported geometry: physical size and units, vector paths, intended closed contours and holes, duplicate paths, shared origin/transforms, operation names, mark locations, and job IDs. Compare the rendered cut outline with the print trim in a read-only preview. Ensure trim strokes do not accidentally print in the artwork.

Package the print masters, relief data when used, cut file, and job ticket together. State the cutter profile, registration owner, exchange format, and any remaining RIP processing. Distinguish **geometry checked**, **RIP/cutter import verified**, and **physical print-and-cut alignment tested**. A new adapter or production recipe requires a representative physical alignment test before claiming that setup is verified.
