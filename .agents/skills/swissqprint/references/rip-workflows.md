# RIP and controller handoff

Consult the installed driver/version before applying these instructions. Artwork, the RIP, and the printer controller are separate stages. A PDF is not an RTL printer file, and an SQPE configuration export is not an ICC profile.

## Identify the production tuple

Record printer model/generation, serial or local machine ID if available, head/channel configuration, ink series, controller/version, RIP/version, driver/revision, calibrated media preset, quality/resolution, and layer method. Retain the specific controller export and profile names in the job record.

## Caldera with Lory

For documented Kudu/Karibu workflows, export the machine configuration through **Lory → Extras → Export RIP configuration**. Import the resulting `.sqpe` using Caldera **ServerAdmin → printer → Configure → Connection → Get Device Infos → Load**, choosing the file connection as instructed by the driver. The imported configuration provides the available resolutions. A missing export can leave Nest jobs on hold or produce a driver error. [S16](sources.md#s16)

Topi/Oryx 5 have corresponding SQPE import instructions. Their driver ships with an uncalibrated default medium. Non-ML drivers handle special inks through spot controls; ML drivers use Layers arrangement. Printer custom qualities can be defined in Lory. [S12](sources.md#s12)

Kudu's current driver documentation also describes an uncalibrated default medium and changed SQPE behavior beginning with V17 Rev. A. Old fixed-resolution examples must not override a current export. [S18](sources.md#s18)

Use EasyMedia for the relevant production condition. Its workflow includes selecting the printer/media/resolution/mode, ink control, linearization, and profiling. A vendor-supplied or similarly named profile is not evidence of a successful calibration on this material. [S42](sources.md#s42)

Caldera G2/G3/G4 controller-based drivers document **Print** and **Nest** actions rather than the generic RIP/RIP-then-Print/Keep-Ripped-File actions. Kudu and Topi/Oryx documentation describes the same distinction. Interpret “Print” in context: the RIP can hand a processed file to the controller for subsequent management. [S13](sources.md#s13), [S14](sources.md#s14), [S18](sources.md#s18), [S12](sources.md#s12)

Before sending a special-ink job, check channel detection on import, enabled separations, source masks, and physical order in the correct main/ML workflow. See [special-inks.md](special-inks.md).

### Version-sensitive troubleshooting

Caldera's V19 changelog records swissQprint fixes involving varnish, SQPE-derived mode lists, and white/varnish assignment in G5/Kudu ML drivers. It also documents warnings for outdated SQPE files and migration considerations when switching to ML drivers. When behavior is inexplicable, establish the exact release/revision and export date before rebuilding the artwork. Refresh the vendor changelog for the installed version; do not prescribe a blanket software upgrade. [S43](sources.md#s43)

## Legacy Amber

Caldera G2 documentation distinguishes controller qualities (pass settings) from profiled materials. G3 printer settings link the material name to Amber and describe explicit ink reordering. [S44](sources.md#s44), [S45](sources.md#s45)

The publicly mirrored Nyala operating manual is OEM-authored and dated 2013. Its useful historical concepts include `.AMC` job lists, RIP-generated print files, RTLView preview, sequential flatbed layers versus combined roll layers, and mirroring prepared data only when necessary. It gives a roll/fixed-beam varnish restriction for that old system. Do not transfer that restriction, its menu paths, or its stated RIP layer counts to current Karibu/Lory workflows. [S46](sources.md#s46)

Use this manual to understand legacy files, not to set a newer machine's parameters. Obtain the matching current operating manual from the operator, manufacturer, or service partner when exact operation is required.

## PrintFactory with Lory

Its documented connection uses a shared folder with read/write access, plus a printer-generated SQPE selected while adding the output device. Without the correct export, fallback channel assignments and available modes may be wrong. Do not substitute PrintAgent for the documented Lory connection. [S34](sources.md#s34)

Its current relief workflow separates Lory's ready-to-print multilayer delivery from Amber's RTLView assembly. Treat controller identification as a prerequisite to relief instructions. [S35](sources.md#s35)

## Other RIPs

Do not translate Caldera tab names into ONYX, Ergosoft, or another RIP by analogy. Verify current model support and the vendor's input format, special-channel mapping, layer/height handling, color management, and controller handoff. Ergosoft's Lory troubleshooting also requires importing and synchronizing a device SQPE containing printer-specific parameters. [S47](sources.md#s47)

## What public research did not establish

No complete current official operator/service-manual set for every model was obtained. The manufacturer publishes technical brochures, application guidance, support contacts, and an extranet; the source library preserves those entry points. [S48](sources.md#s48), [S49](sources.md#s49)

This skill does not establish machine-specific UV power, pass count, head gap, temperature, safe relief height, white-density percentage, minimum printable feature, media preset, ICC profile, or finishing tolerance. Continue artwork preparation while those remain explicit production dependencies. Do not generate proprietary production files by guessing their internals.
