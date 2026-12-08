# Preparing high-quality print files

Read with [special-inks.md](special-inks.md) for any white, varnish, primer, neon, reverse print, or multilayer work. The recommendations below are a project workflow unless explicitly attributed; they are not a universal manufacturer specification.

## Geometry and image detail

Use final physical dimensions and explicit units. Record any reduced artwork scale, enlargement factor, trim, bleed, safe area, and panel overlap separately. Full-bleed printer capacity does not establish a job's cutting bleed.

Caldera's general raster guidance varies with viewing distance: [S22](sources.md#s22)

| Viewing distance | Suggested effective image PPI at final size |
| --- | --- |
| 5 feet or less | 150-200 |
| More than 5 feet | 100-150 |
| Very distant | About 72 |

Treat this as a starting range. For demanding close-view photography or fine art, preserve the available source detail and compare a representative crop at the intended size; the table is not a ceiling or a guarantee. Keep text and line art vector where possible. Device DPI and advertised visual resolution describe different properties from image PPI.

Calculate rather than changing metadata:

```text
final inches = final millimeters / 25.4
required pixels = ceil(final inches × target final PPI)
effective final PPI = available pixels / printed inches
at artwork scale 1:N, artwork PPI = target final PPI × N
at artwork scale 1:N, artwork bleed = final bleed / N
```

A 48 × 36 inch image at 200 PPI needs 9600 × 7200 pixels. At 1:10 the document is 4.8 × 3.6 inches, and those same pixels measure 2000 PPI in the artwork. A 200 PPI raster in that small document would yield only 20 PPI at full size. Check export downsampling: a preset capped at 300 artwork PPI can destroy a reduced-scale file's final detail.

Run the bundled arithmetic helper from the skill directory:

```bash
python3 scripts/print_dimensions.py --width 48 --height 36 --unit in --ppi 200 --artwork-scale 10
python3 scripts/print_dimensions.py --width 48 --height 36 --unit in --ppi 200 --pixel-width 9600 --pixel-height 7200 --json
```

Both commands use **final printed dimensions**, even when artwork-scale is set. For an image cropped inside a layout, calculate from the pixels actually used by the crop. Upsampling can interpolate pixels; it cannot establish real detail. Inspect sharpening at output size and watch edges, halos, noise, and gradients.

## Color decisions

Keep the distinction clear:

| Item | Meaning |
| --- | --- |
| Source ICC profile | Describes how an image/object's color numbers should be interpreted |
| PDF output intent | Describes the intended printing condition for that PDF; not a substitute for source tagging or a shop's media profile |
| RIP output/media profile | Converts color for the actual printer, ink, material, and calibrated print condition |
| Simulation profile | Requests a separate reference condition to be simulated; it is an intentional workflow choice |

Caldera accepts RGB and CMYK, recommends tagging source color and honoring embedded profiles, and warns about transparency-blending differences during RGB-to-device-CMYK conversion. Its suggested simulation workflow requires matching the CMYK input profile and rendering intent. [S22](sources.md#s22) Avoid repeated conversions or unrecorded reassignment of profiles. If a file is untagged, identify its intended source space instead of guessing silently.

swissQprint says consistent color requires media-specific ICC profiles and ongoing process control. Media white, illumination, ink, material batches, environment, and flatbed/roll conditions can change results; factory readiness does not establish an individual shop's conformance. [S23](sources.md#s23)

Project recommendations:

- Use a wide-gamut tagged master when it helps preserve source color; honor the shop's proven CMYK workflow when one exists.
- Check important brand colors against a measured target or approved physical sample. Named brand spots may be simulated by process inks; special-ink plates have a different purpose.
- Let a calibrated RIP/profile control ink limits and expanded-gamut separation. Do not force every file to an offset CMYK gamut or a fixed total-ink percentage.
- For small black type/lines, evaluate single-channel black to reduce registration sensitivity. For large rich blacks, use the shop's validated method; no universal CMYK formula is established here.
- Use a calibrated display for useful soft proofing, then assess the actual substrate under intended illumination, including backlighting when applicable.

## PDF and raster export

Prefer a vector-preserving PDF for mixed artwork, type, paths, and spot inks. Adobe documents PDF/X-4 as preserving live transparency and PDF/X-1a as flattening it. Its Smallest File Size preset aggressively reduces data. [S24](sources.md#s24)

For ordinary artwork, a shop-approved PDF/X-4 workflow is a useful starting choice. It still requires a suitable output intent and preflight; do not claim conformance merely from a filename or preset label. If no printing condition is agreed, retain the tagged master and identify the missing output-intent decision rather than inventing one.

**Vendor disagreement:** Caldera's spot tutorial favors PDF 1.7 and broadly cautions against PDF/X; Adobe confirms PDF/X-4 retains transparency. Use the shop's tested modern PDF preset, preserve spots, and verify the exported separations in the target RIP. Test spot gradients and transparency intersections; consult version-specific guidance if they fail. Do not flatten automatically or reject every PDF/X file. [S25](sources.md#s25), [S24](sources.md#s24)

In the export dialog, preserve intended spots and overprints, embed fonts as allowed, and avoid unnecessary resampling or repeated JPEG compression. Retain editable source files with their links. A self-contained final PDF and a native-source package are different deliverables; missing links in the source must be resolved before export. Adobe's print-export guide calls for resolving links, fonts, bleed, and preflight issues. [S26](sources.md#s26)

For purely photographic work, a tagged TIFF with lossless compression can be appropriate if the RIP accepts it. A TIFF alpha channel may describe transparency or be mapped to a special ink; confirm that behavior. JPEG cannot carry arbitrary named spot plates, while ordinary RGB/RGBA PNG artwork does not establish physical white or varnish separations. Preserve those channels in a format and workflow proven by the target RIP. [S27](sources.md#s27)

Do not use a browser's Print-to-PDF route as evidence that spot inks, production page boxes, profiles, or separations survived.

## Bleed, panels, and finishing

Matching cut files are an approved app feature. Read [cutting.md](cutting.md) for shared geometry, preset-driven paths, registration, recent-cutter scope, and verification.

Obtain actual bleed, hem, pocket, stretch, wrap, seam, routing allowance, and safe-area requirements from the finishing workflow. A 3 mm bleed or CutContour label is a convention only when the shop confirms it.

Project recommendations: keep cutting paths vector and separate from image pixels; verify closed paths, intended holes, duplicates, and tool assignment. Name and map each operation to the cutter workflow. Place marks once in the responsible application and reserve enough waste area. On dark or clear media, establish a detectable mark/background combination. Caldera documents white marks and configurable backgrounds for non-white media. [S29](sources.md#s29), [S30](sources.md#s30)

**Do not confuse contour roles:** Caldera's documented WhiteContour method uses a named outline to generate a filled special-ink area. That is distinct from a CutContour intended for a finishing cutter. Its tutorial tells users to suppress the contour's printing. Neither method is created merely by drawing a magenta line. [S28](sources.md#s28)

For tiled output, record panel IDs, assembly orientation, seam overlap, and whether nesting rotation is permitted. Keep scale, profile, print direction, and other appearance-sensitive settings consistent across adjacent panels, then compare them physically.

## Inspect the exported file

Use Acrobat Output Preview or equivalent prepress tools to inspect individual plates, overprint behavior, color spaces, and page boxes. Object Inspector can reveal image resolution and transparency. A normal document viewer is insufficient for judging overprint. Screen separations do not verify every device-level setting. [S32](sources.md#s32)

Check these parallel areas:

| Area | Evidence to collect |
| --- | --- |
| Size | Page count, final dimensions, scale, page boxes, bleed, panel/side identifiers |
| Detail | Effective PPI after crop/enlargement; vector type/linework; no accidental downsampling |
| Color | Intended tagging/conversion; brand-spot handling; expected process channels |
| Special inks | Actual named separations; no accidental conversion to process; correct masks and overlaps |
| Content | Font embedding/substitution, links, transparency edges, hidden objects, unintended marks |
| RIP | Real device configuration, calibrated media/mode, channel mapping, layer order, mirror state, nesting |
| Physical proof | Color, white opacity, fine detail, gradients, gloss/texture, registration, adhesion and finishing |

A useful job proof contains small positive/reversed type, thin lines, neutral and color ramps, saturated patches, important brand colors, and relevant special-ink edges. Record the file revision, settings, material batch, and proof result. This is a project recommendation, not a factory certification procedure.
