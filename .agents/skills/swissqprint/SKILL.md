---
name: swissqprint
description: Research swissQprint printers and prepare, inspect, or troubleshoot high-quality print artwork, including color management, image resolution, PDF export, white ink, varnish, multilayer, relief, droptix, and print-and-cut handoff. Use for swissQprint work in this project. App support targets machines built approximately 2021 onward; older references are historical research. Production settings require the actual printer and RIP configuration.
---

# swissQprint

Prepare artwork that preserves the intended detail, color, geometry, and special-ink separations through the actual production workflow. For the app, support machines built approximately 2021 onward (the user's roughly five-year window as of December 2026). Preserve historical knowledge without treating older-machine compatibility as an app requirement. Shared family names do not establish build year or identical capabilities.

## Start with the job

Read [project-profile.md](references/project-profile.md) for established project facts. The user narrowed app support from all models to recent builds, approximately 2021 onward, and has not selected a machine, RIP, or substrate. The app takes pre-finished artwork to print with minimal interaction; do not introduce painting tools or required manual image editing. Continue useful artwork work with clearly recorded assumptions; do not repeatedly ask for those already-unknown details.

For a particular job, establish final dimensions and units, viewing distance, substrate and thickness, viewing side, lighting, finishing, printer model/generation, installed inks, RIP/driver version, controller, and media profile. Ask only for missing information that affects the next decision. An unspecified machine permits a portable master, not a verified production recipe.

Read the relevant references:

| Task | Reference |
| --- | --- |
| Identify a model, generation, capacity, or latest lineup | [printers.md](references/printers.md) |
| Generate or review ordinary print files | [file-preparation.md](references/file-preparation.md) |
| Prepare matching cut files, registration, or cutter presets | [cutting.md](references/cutting.md) |
| White, varnish, primer, neon, backlit, multilayer, relief, droptix | [special-inks.md](references/special-inks.md) |
| Configure handoff or troubleshoot Caldera, PrintFactory, Amber, or Lory | [rip-workflows.md](references/rip-workflows.md) |
| Verify a claim, find a manual, or refresh changing information | [sources.md](references/sources.md) |

## Decision rules

- Distinguish image PPI at final size from printer addressable DPI and advertised visual resolution. Do not turn a printer's maximum DPI into an image-resolution requirement.
- Keep type, logos, paths, and special-ink masks as vectors where practical. Preserve an editable master and actual pixel detail; changing a resolution tag does not recover detail.
- Separate source ICC profiles, a PDF output intent, and the production media/output profile. Never silently assign an arbitrary offset profile, rich-black recipe, ink limit, bleed, choke, minimum type size, or curing value as a universal swissQprint specification.
- Cutting is deferred. Do not add cutters, cut exports, or cutter settings to the app. The cutting reference is retained as historical research only.
- Preserve named spot separations. A layer named White, RGB white, transparency, or a colored preview is not sufficient evidence of a printable white-ink channel.
- Treat document stacking, PDF layers/pages, RIP layer order, and physical ink deposition as different things. Specify the substrate, viewing direction, and first-to-last deposited layers explicitly. Mirror exactly once at the agreed stage.
- Use the actual configured RIP mapping and controller export for machine-specific output. Do not invent SQPE, ICC, RTL, or proprietary controller files, or assume that a default media preset is calibrated.
- Preserve transparency and spots through export. PDF/X-4 can preserve live transparency; legacy PDF/X-1a flattens it. Special-ink jobs still need verification in the selected RIP. See the documented vendor disagreement in file-preparation.md.
- Do not interpret a list of optional inks or driver tabs as proof those inks are installed. Speed variants have restrictions.

## Produce and verify

1. State the intended final geometry, profile strategy, special channels, and physical stack. For reusable handoff, copy [job-ticket.md](assets/job-ticket.md) beside the artwork and fill applicable fields.
2. Prepare the artwork using the appropriate reference. Use `scripts/print_dimensions.py` for pixel planning and scaled-document arithmetic; its width and height always describe the final printed size.
3. Inspect the exported artifact, not just its editable source: page boxes and scale, effective raster PPI, fonts, missing assets, separations, overprints, transparency, unintended marks, and orientation. Check RIP channel and layer previews when available.
4. For a new production combination, specify a representative physical proof on the actual material and settings. Include relevant detail, neutrals, gradients, brand colors, white edges/opacity, and finishing registration. A screen image does not establish adhesion, opacity, gloss, texture, or color accuracy.
5. Deliver the requested file, a short handoff, and any unresolved production dependencies. Use precise status: **artwork prepared**, **file preflighted**, **RIP verified**, or **physically proofed**. Claim only checks actually performed.

## Sources and maintenance

The research baseline is **2026-12-04**. References distinguish manufacturer documentation, RIP-vendor instructions, reseller training, legacy OEM material on another host, and project recommendations. Source IDs link to the local annotated bibliography and its original URLs.

For changing facts such as the latest model, driver compatibility, or ink availability, browse the official manufacturer or RIP-vendor material again and update the relevant reference with its date and source. Prefer the installed machine's current manual for exact operation. Public brochures and a 2013 manual do not replace a current operator/service manual. If that manual is unavailable, state the specific gap and continue the independent artwork work.
