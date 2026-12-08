# Models and production implications

Research baseline: 2026-12-04. Names identify families; the actual controller export, installed inks, and machine manual determine a particular unit's capabilities. Width/depth below are millimeters unless stated otherwise.

## App support scope

The user narrowed app support on 2026-12-04 to machines built within roughly the last five years, interpreted as approximately 2021 onward. Generation 4 (2021), Kudu/Karibu 2 (2022), and Generation 5 (2025) are practical targets. [S37](sources.md#s37) Include qualifying recent Karibu S units. Build year and model-launch year differ: verify the actual unit when an older family was still manufactured during the window.

Older-machine compatibility is not required for the app. The historical sections below remain useful for identification and research, not additional UI/export/test requirements. Recent manufacture does not prove a particular controller or relief workflow; verify the actual configuration.

## Current range

| Model | Flatbed full-bleed area | Advertised maximum throughput, m²/h |
| --- | --- | --- |
| Kudu | 3240 × 2030 | 341 |
| Nyala 5 | 3240 × 2030 | 253 |
| Topi 5 | 3240 × 2030 | 126 |
| Impala 5 | 2540 × 2030 | 227 |
| Oryx 5 | 2540 × 2030 | 114 |

Area: [S01](sources.md#s01); throughput: [S02](sources.md#s02). These are maximum specifications, not fine-art speeds. Full-bleed area is available in most print modes, per the brochure footnote; confirm usable area for the selected mode and finishing.

The brochure lists UV LED curing, up to ten configurable channels, up to 1350 addressable DPI, 50 mm maximum clearance, and 30 kg/m² maximum substrate weight for this range. Optional rolls are up to 3200 mm wide on the three wider models and 2500 mm on the smaller pair; dual-roll widths are 1550 mm and 1200 mm respectively. Maximum roll-material thickness is 3 mm. [S01](sources.md#s01)

**Latest versus fastest:** the newest model additions found are Topi 5 and Oryx 5, announced September 2, 2025. The fifth-generation platform launched in January 2025. Kudu is the current highest-throughput model; its name alone does not identify a production configuration. [S03](sources.md#s03), [S04](sources.md#s04), [S02](sources.md#s02)

## Dedicated roll printers

| Family | Role and documented differences |
| --- | --- |
| Karibu 2 | Versatile roll printing; brochure maximum addressable resolution 1350 DPI |
| Karibu S | Speed model; brochure maximum addressable resolution 1080 DPI; restricted ink configuration |
| Original Karibu | Earlier roll generation; use its own driver, controller configuration, and manual |

The current roll brochure specifies a 3400 mm print width, up to nine channels, 3 mm maximum media thickness, optional dual rolls of 2 × 1626 mm, and optional camera-based double-sided printing. Its ink table distinguishes Karibu 2's wider ink choice from Karibu S's CMYK/white configuration. Camera alignment uses printed QR information. Do not substitute manual mirroring for that workflow. [S05](sources.md#s05)

Caldera groups Karibu and Karibu S under its Karibu driver. Confirm generation and exported capabilities rather than assuming a shared driver means identical head technology or modes. [S17](sources.md#s17)

## Legacy coverage and identification

| Family/labels to recognize | Guidance |
| --- | --- |
| Original Oryx; Impala, Impala-i; Nyala, Nyala-i | Generation 1. Original bed depths differ from later machines. Caldera lists nominal beds of 2500 × 1500 for Oryx, 2500 × 1600 for Impala, 3200 × 1600 for Nyala. [S09](sources.md#s09) |
| Oryx 2; Impala 2/2-i; Nyala 2/2-i | Generation 2. Nominal bed depths increase to 2030; widths 2500 or 3200. The suffix i denotes faster heads in Caldera's nomenclature. [S10](sources.md#s10) |
| Oryx LED, Impala LED, Nyala LED | LED-era labels. Identify the exact unit and generation; LED is a curing description, not sufficient driver identification. Manufacturer history places LED models in 2017, ahead of Generation 3 in 2018. [S37](sources.md#s37), [S38](sources.md#s38) |
| Oryx 3; Impala 3/3-i/3S-i; Nyala 3/3-i/3S-i | Generation 3. Caldera lists these individual variants; S denotes a speed configuration. [S11](sources.md#s11) |
| Oryx 4; Impala 4/4-i/4S-i; Nyala 4/4-i/4S-i | Generation 4; verify the exact commercial name against the installed driver and machine. Use G4 instructions, not G5 menus. [S07](sources.md#s07), [S14](sources.md#s14) |
| Nyala 2/Impala 2 “4×4,” double-CMYK, or other channel/head configurations | Configuration labels must be resolved from the unit's records; do not infer special-ink availability or an i/S equivalence from a sales label. |
| Kudu from an earlier installation | Record controller and driver revisions; do not apply current brochure performance or newer multilayer menus retroactively. [S18](sources.md#s18) |

Legacy G2 and G3 brochures document 2500 × 2030 or 3200 × 2030 mm beds and up to nine channels, subject to variants and options. [S06](sources.md#s06), [S08](sources.md#s08) Exact capacities should come from that machine's manual. In particular, do not transfer older 100 kg/m² substrate specifications to the current range's 30 kg/m² limit.

## What changes the file workflow

- **Installed channels:** expanded gamut, light inks, white, varnish, primer, and neon are configuration choices. [S31](sources.md#s31) Light/dark ink transitions belong to profiling; do not manually paint light-ink artwork plates for ordinary images. [S42](sources.md#s42)
- **Speed variants:** Caldera G3/G4 S drivers restrict process modes to CMYK; the OEM portfolio footnotes further limit optional colors. Inspect available special channels independently. [S13](sources.md#s13), [S14](sources.md#s14)
- **Flatbed, tandem, oversize, roll, and dual-roll modes:** confirm the usable area and registration strategy for the chosen mode. They affect nesting and finishing space.
- **Amber versus Lory:** identify the controller directly. Old flatbed documentation describes Amber; Kudu, G5, and Karibu vendor workflows describe Lory. Menu paths and relief assembly differ. See [rip-workflows.md](rip-workflows.md).
- **Curing and ink series:** a universal-looking artwork file cannot establish adhesion, flexibility, abrasion resistance, or suitability for a finish. Confirm ink and material with a physical test.
