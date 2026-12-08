# Special inks, viewing sides, and multilayer artwork

The physical stack and viewing direction define the job. The examples here are conceptual recipes to verify with the chosen machine/RIP; they are not fixed driver commands or opacity guarantees.

## Authoring white and varnish

For the documented Illustrator/Caldera route, create real Spot Color swatches such as `White` and `Varnish`, assign them to explicit vector masks, and preserve their separations during PDF export. The display color is only an editing aid. Use overprint where the mask must coexist with underlying color data; avoid accidental knockouts. A layer name is organizational and does not itself define an ink. [S25](sources.md#s25)

NIZE's installation-training example places special-ink objects above the artwork, sets their Overprint Fill, and saves a PDF without color conversion while including profiles. It demonstrates checking whether FileMan recognized both channels. Treat its stacking and ink-density examples as that training workflow, not physical deposition order or universal settings. [S33](sources.md#s33)

Caldera can derive special separations from a named spot, a raster extra channel, a contour, process data, or full-page coverage. Generated coverage may omit intentionally blank image areas; full-page coverage may fill areas intended to remain clear. Explicit artwork masks provide better intent for selective effects. [S27](sources.md#s27)

For an opaque white backing, include deliberate white-only image regions as well as colored regions. Ordinary process-white pixels usually mean no process ink; decide separately whether the substrate should remain visible or receive physical white.

Keep independently controlled masks for each ink. In the ticket, document the exact spot names, preview colors, mapping, intended density, and whether white comes from artwork or RIP generation. Inspect both white and color plates at edges. If a halo appears, distinguish mask geometry, registration, and ink spread before introducing a measured choke. Do not apply an arbitrary pixel reduction to every job.

## Conceptual layer plans

Write first-to-last deposited ink from the substrate outward, plus the viewer's location. Never use an unlabeled “top layer” diagram alone.

| Intended result | Substrate outward, first to last | Viewing notes |
| --- | --- | --- |
| Color on dark material | White backing → color | Viewed from printed side; use selective white if the material should show through |
| Reverse print on clear material | Mirrored color → white backing | Viewed through the unprinted face; mirror the registered artwork/masks together at one agreed stage |
| Day/night translucent graphic | Color → white → color | White and color density must be tuned for reflected and transmitted light |
| Different graphics on each face of clear material | Color A → white → blocker → white → color B | Validate orientation from each side and the blocker under real illumination |
| Selective surface gloss | Color/base as needed → varnish mask | Varnish finish also depends on the production mode and curing |

swissQprint's Karibu brochure documents color/white, white/color, color/white/color, and color/white/blocker/white/color structures. [S05](sources.md#s05) The substrate may supply an outer viewing surface, and the two graphics may need different mirror states. Use a simple asymmetric orientation marker in a waste area for a test, then remove it from final image areas.

Three-layer color/white/color does not establish full isolation of two unrelated graphics under all lighting. Use a validated blocker recipe where required. A named Blocker is a workflow instruction, not evidence of a dedicated black/opaque ink channel. Do not assume process black by itself provides adequate blockout.

## Caldera branch

G4's documented special tabs include primer, white underlay, white overlay, and varnish. Its standard driver offers different white configurations and matte, semi-gloss, gloss, and drop-gloss varnish choices. An apparent inconsistency in the article's White-O description is reason to inspect actual order rather than rely on the label. [S15](sources.md#s15)

For Kudu or Impala/Nyala 5, distinguish the main driver from a V19 ML-specific driver. Main-driver special-ink controls and the ML layer workflow use different settings. Caldera tells ML users to enable the separation corresponding to the chosen ink/resolution and leave obsolete Page Setup print-mode/resolution controls at defaults. The documented unlimited-layer capability is a software workflow claim, not a validated physical build height. [S19](sources.md#s19), [S20](sources.md#s20)

For newer compatible drivers, the Layers arrangement workflow is available from V19.2. Assign an image to every layer; different images must have equal dimensions. SwissQprint White-U/White-O becomes a single White behavior in supported workflows. The “Bottom layer first” display option changes list presentation, not physical printing order. Saved arrangements retain configurations but not assigned images. Standard multilayer-PDF import without embedded settings is separately documented from v20. [S21](sources.md#s21)

Do not transfer v20 import behavior to v19, or ML settings to a non-ML driver. Consult the installed revision before giving click-by-click instructions.

## PrintFactory branch

Use the actual exported SQPE and matching channel/profile configuration. Its Lory article documents advanced layering from PrintFactory 6.8.7, special-channel mapping, and an optional extra-white-channel merge for equipped G5 Impala/Nyala units. A recognized Varnish name can map automatically; other names need explicit mapping. Check the layer preview and physical order. [S34](sources.md#s34)

For relief, distinguish Amber-era RTLView merging from Lory output. PrintFactory explicitly says Lory units do not include RTLView and require prepared multipage-to-multilayer output for incremental carriage-height handling. Order pages deliberately, enable inline white/varnish if used in the build, and send a separate final color job when the top image needs another resolution. [S35](sources.md#s35)

## Effects and materials

| Effect | Practical consequence |
| --- | --- |
| Varnish | Supply a separate mask and intended appearance. A varnish separation alone does not determine gloss or tactile height; select and proof the finish. |
| Primer | Define only the desired adhesion area if selective application is intended. Confirm that the ink, substrate, and installed channel support it. |
| Orange/expanded gamut | Let the configured RIP/profile handle process separation unless a direct spot workflow is specifically requested and tested. |
| Light cyan/magenta/black | These help smooth light tones; do not invent corresponding artwork channels for ordinary photographs. |
| Neon | Preserve a deliberate mapped channel and proof the actual ink; a monitor RGB color cannot reproduce fluorescence. Manufacturer FS1 guidance is for indoor use. |
| Relief/texture | Separate height/build geometry from final color; verify registered page extents, pass order, and height handling. No universal page count or millimeters-per-layer is established. |
| droptix | Use the manufacturer's Kea pattern preparation and a configured varnish channel. Lens geometry, registration, and substrate thickness are optical inputs. This is different from relief printing or ordinary lenticular interlacing. |

Color/primer roles: [S31](sources.md#s31); neon: [S36](sources.md#s36); droptix: [S39](sources.md#s39). Manufacturer droptix examples include several acrylic thicknesses, but those examples do not replace an actual optical setup/proof.

For material-dependent properties, consult the exact ink data sheet. KX2 is described as a universal flexible/rigid ink; SQS G3, glass-specific, and extra-resistant inks have different intended uses. [S40](sources.md#s40) A legacy KX2 sheet recommends testing substrate and post-processing behavior and gives application limitations; it is not a current universal setting sheet. [S41](sources.md#s41)

## Diagnose by separation

| Symptom | First useful check |
| --- | --- |
| White absent | Installed channel, true spot status/name, FileMan recognition, separation enabled, correct mapping |
| Colored preview mask prints in process inks | Spot converted to process or wrong channel mapping |
| Color missing below white/varnish | Knockout/overprint and separation survival during export |
| White fills intended clear areas | Full-page/generated coverage versus explicit mask; page box/cropping |
| White edge halo | Mask alignment and geometry, physical registration, then measured choke |
| Reverse text wrong | Viewing side and double or missing mirroring |
| Two-sided graphic bleeds through | Blocker/white structure and actual opacity under intended light |
| Relief stack collides or loses definition | Stop assuming file layers equal a safe height; resolve controller/RIP height handling with the applicable manual |

A proof should test the physical property in question, not only the composite preview.
