# Annotated source library

Reviewed **2026-12-04**. This is a curated index with original summaries, not a reproduction of manuals. Public availability, firmware, drivers, and product specifications can change. Prefer a current document matching the installed equipment over a historical source.

Authority: **OEM** = swissQprint publication; **RIP** = software vendor's own documentation; **Adobe** = authoring/prepress vendor; **training** = NIZE's authored installation workflow. An OEM document on a reseller or archive host is labeled as such and is not evidence that the host maintains its revision.

## Manufacturer and model references

### S01

[OEM: Current flatbed product portfolio, English UK, 2025](https://assets.swissqprint.com/f/99971/x/f3f16310ef/product_portfolio_g5-kudu_2025_enuk.pdf). Technical table on printed page 19; Kudu and G5 dimensions/options. Footnote limits full-bleed area to most modes. Use current machine records for its configuration.

### S02

[OEM: Flatbed printer range](https://www.swissqprint.com/ch/en/flatbed-printer/). Current model roster and maximum advertised speeds; useful for distinguishing throughput tiers.

### S03

[OEM: Two new flatbed printers](https://www.swissqprint.com/ch/en/news/press/announcements/pr-launch-oryx-5-topi-5/). Topi 5/Oryx 5 additions and relationship to the January 2025 platform launch.

### S04

[OEM: Press-release archive](https://www.swissqprint.com/ch/en/news/press/announcements/). Lists the Topi/Oryx announcement under September 2, 2025; use the archive date when the article itself omits it.

### S05

[OEM: Karibu 2/Karibu S portfolio, English UK, May 2024](https://assets.swissqprint.com/f/99971/x/2b0de31cae/karibu_2_product_brochure_en_uk.pdf). Multilayer examples on printed pages 18-19; controller features on 22-23; specifications on 30-31. Distinguishes the two models' resolution and ink options.

### S06

[OEM: Generation 3 flatbed portfolio, English, legacy](https://a.storyblok.com/f/99971/x/9c7fbc6930/product_portfolio_flatbed_g3_en.pdf). Historical options, inks, dimensions, and speed variants. Do not treat its specifications as current G5 limits.

### S07

[OEM: Generation 4 flatbed portfolio, German, 2024 edition](https://assets.swissqprint.com/f/99971/x/eef87973a1/produkt_portfolio_g4_de.pdf). Historical technical table on printed page 31 and option footnotes. Extracted tables can misalign checkmarks: inspect the original when an individual model's option matters.

### S08

[OEM, reseller-hosted: Generation 2 portfolio, May 2016](https://www.sseworldwide.co.uk/wp-content/uploads/2019/02/Impala2-brochure.pdf). Legacy Oryx 2, Impala 2, Nyala 2 technical specifications and modular configuration. Historical, not a current setup guide.

### S09

[RIP: Caldera Generation 1 overview](https://helpdesk.caldera.com/hc/en-us/articles/4411880933137-swissQprint-generation-1-Overview). Original models, i variants, driver names, nominal table dimensions, and channel counts.

### S10

[RIP: Caldera Generation 2 overview](https://helpdesk.caldera.com/hc/en-us/articles/4411888460177-swissQprint-generation-2-Overview). Model/driver identification and generation-specific dimensions.

### S11

[RIP: Caldera Generation 3 overview](https://helpdesk.caldera.com/hc/en-us/articles/4411873059345-swissQprint-generation-3-Overview). Enumerates standard, i, and S variants; important for matching the installed driver.

## Caldera setup and special inks

### S12

[RIP: Topi 5/Oryx 5 print module interface](https://helpdesk.caldera.com/hc/en-us/articles/40859049617809-swissQprint-Topi-5-and-Oryx-5-Print-Module-Interface). September 2026 revision: SQPE import, uncalibrated default media, non-ML versus ML ink modes, controller actions.

### S13

[RIP: Generation 3 print module interface](https://helpdesk.caldera.com/hc/en-us/articles/4411889011857-swissQprint-generation-3-Print-module-interface). Process-mode restrictions for S variants; quality/resolution tables and Print/Nest actions.

### S14

[RIP: Generation 4 print module interface](https://helpdesk.caldera.com/hc/en-us/articles/4411896697873-swissQprint-generation-4-Print-module-interface). G4 modes, S restrictions, special tabs, and controller-oriented output.

### S15

[RIP: Generation 4 spot inks](https://helpdesk.caldera.com/hc/en-us/articles/4411889627793-swissQprint-generation-4-Spot-Inks). White and varnish quality/configuration choices. White-O text appears inconsistent with its label; verify the actual stack in the RIP/controller.

### S16

[RIP: Import an SQPE file](https://helpdesk.caldera.com/hc/en-us/articles/25443236972049-How-to-import-an-SQPE-file-to-CalderaRIP). Lory export and ServerAdmin import procedure; missing configuration failure modes.

### S17

[RIP: Karibu overview](https://helpdesk.caldera.com/hc/en-us/articles/360018770758-swissQprint-Karibu-Overview). Driver family, SQPE/version history, and generation-dependent compatibility.

### S18

[RIP: Kudu print module interface](https://helpdesk.caldera.com/hc/en-us/articles/8494064544785-swissQprint-Kudu-Print-module-interface). V17 Rev. A configuration change; uncalibrated default media; current versus older quality controls.

### S19

[RIP: Kudu spot inks and multilayer](https://helpdesk.caldera.com/hc/en-us/articles/8494510540561-swissQprint-Kudu-Spot-Inks-and-Multilayer). Main-driver versus V19 ML-driver behavior and enabled-separation requirements.

### S20

[RIP: Impala/Nyala 5 spot inks and multilayer](https://helpdesk.caldera.com/hc/en-us/articles/32386452323985-swissQprint-Impala-and-Nyala-5-Spot-Inks-and-Multilayer). G5-specific controls, automatic resolutions, and ML configuration differences.

### S21

[RIP: Multilayer Layers arrangement](https://helpdesk.caldera.com/hc/en-us/articles/50735256844177-Multilayer-in-CalderaRIP-Layers-Arrangement). November 2026 article: V19.2-compatible workflow, equal-sized layer images, SwissQprint White behavior, display order, and separate v20 PDF-import capability.

## Artwork, color, and PDF

### S22

[RIP: Basic PDF file preparation](https://helpdesk.caldera.com/hc/en-us/articles/360004827518-PDF-Basic-file-preparation-guidelines-for-CalderaRIP). January 2024 guidance for proportional sizing, viewing-distance PPI, tagged RGB/CMYK, embedded profiles, and transparency simulation. Native support-file packaging guidance should not be confused with final PDF self-containment.

### S23

[OEM: Constant print quality](https://www.swissqprint.com/ch/en/flatbed-printer/basics-neutral/constant-print-quality/). Media-specific profiling, process stability, and factors requiring revalidation. Its historical Fogra mode/results examples are not current universal target settings.

### S24

[Adobe: Illustrator PDF presets](https://helpx.adobe.com/illustrator/desktop/save-and-export/export-files-to-different-formats/adobe-pdf-presets.html). Explicit distinction between PDF/X-4 live transparency and flattened older PDF/X presets; warns through preset choices of data reduction intended for web use.

### S25

[RIP: Illustrator spot colors and overprint](https://helpdesk.caldera.com/hc/en-us/articles/360021075253-How-to-create-a-spot-color-with-or-without-overprint-in-Adobe-Illustrator). True spot swatches, density/transparency, knockout avoidance, and export recommendations. Its broad PDF/X caution conflicts with Adobe's specific PDF/X-4 description; resolve through the tested target workflow.

### S26

[Adobe: Export PDFs for printing in InDesign](https://helpx.adobe.com/indesign/desktop/save-export-and-publish/save-and-export/export-pdfs-for-printing.html). Source preparation, font/link checks, and print export. Use as authoring guidance, not a swissQprint preset.

### S27

[RIP: Print spot inks with CalderaRIP](https://helpdesk.caldera.com/hc/en-us/articles/360010552978-How-to-print-Spot-Inks-with-CalderaRIP). Spot, extra-channel, contour, generated, and flood methods; choosing the data that controls physical ink.

### S28

[RIP: Illustrator contour preparation](https://helpdesk.caldera.com/hc/en-us/articles/35304355589393-How-to-create-a-Cut-Contour-in-Adobe-Illustrator). Despite the title, much of the article concerns WhiteContour-style filling for special inks. Distinguish that from cutter paths; includes named-outline recognition and suppressing printed contour strokes.

### S29

[RIP: White registration marks on dark media](https://helpdesk.caldera.com/hc/en-us/articles/360019714853-How-to-print-white-registration-marks-on-dark-media). Optical contrast and white-mark workflow when supported.

### S30

[RIP: Cut marks on non-white media](https://helpdesk.caldera.com/hc/en-us/articles/6265116563345-How-to-manage-cut-marks-on-non-white-media). PrimeCenter mark/background coverage and overprint choices; organization varies with version.

### S31

[OEM: Flatbed color options](https://www.swissqprint.com/de/en/flatbed-printer/options/colours-kudu/). Light/expanded colors, white, varnish, primer, and neon roles. Listed options are not evidence of installation on a specific unit.

### S32

[Adobe: Acrobat Output Preview](https://helpx.adobe.com/acrobat/using/previewing-output-acrobat-pro.html). Separation toggling, overprint simulation, page-box inspection, and Object Inspector. Screen previews have limits and cannot establish physical output quality.

### S33

[Training: NIZE basic installation training, English](https://shop.nizeequipment.com/wp-content/uploads/documents/swissQprint/How%20to/English/Basic_training_new_machine_installation_EN.pdf). Illustrated Illustrator-to-Caldera workflow; spots/stacking on pages 3-5, export on 6, import/profile/channel checks on 8-11, white controls on 13. Examples include Nyala 4; not universal settings.

## Other workflows and applications

### S34

[RIP: PrintFactory with swissQprint Lory](https://support.printfactory.cloud/portal/en/kb/articles/using-swissqprint-lory-printers-with-printfactory). SQPE/shared-folder connection, channel mapping, extra-white option, and advanced layering version requirement.

### S35

[RIP: PrintFactory relief and textured printing](https://support.printfactory.cloud/portal/en/kb/articles/swissqprint-relief-textured-printing). Separate Amber RTLView and Lory multipage-to-multilayer paths; page order, inline special inks, and separate top-color output.

### S36

[OEM: FS1 Neon](https://www.swissqprint.com/us/en/ink/products/fs1/). Indoor fluorescent pink/yellow use. Check current compatibility before planning a special-channel job.

### S37

[OEM: Company history](https://www.swissqprint.com/us/en/company/). Distinguishes original models, LED introduction, generations, Kudu, and Karibu. Useful for identifying legacy sales terminology.

### S38

[OEM, reseller-hosted: LED printer portfolio, April 2017](https://api-shop.spandex.com/medias/swissQprintPrinterBrochure.pdf?attachment=true&context=bWFzdGVyfHMzZG9jdW1lbnRzfDEyNzk5Mjl8YXBwbGljYXRpb24vcGRmfGgzMy9oNDUvOTA2MDM0NzY3NDY1NC9zd2lzc1FwcmludFByaW50ZXJCcm9jaHVyZS5wZGZ8MjNjNjczZjQzOGQ4Njk2Yjk3NzkyOWExMDgzYTM0ODhiZjkyMWU0ZWRkMGE4YjA1MGNkNzU1NmE1MDZlYjBhYQ). Historical Oryx/Impala/Nyala LED labels. Long asset URL may be less durable than the OEM history page.

### S39

[OEM: droptix and Kea](https://www.swissqprint.com/de/en/flatbed-printer/basics/droptix/). Optical lens/pattern workflow, acrylic examples, configured varnish, and thickness compensation. Do not replace Kea with an arbitrary decorative pattern.

### S40

[OEM: Flatbed ink families](https://www.swissqprint.com/ch/en/ink/inks-for-flatbed-printers/). KX2/SQS G3 universal inks and GX1/RX1 special application families. Confirm actual ink series and current data sheets.

### S41

[OEM, reseller-hosted: KX2 product data sheet, July 2023](https://shop.nizeequipment.com/wp-content/uploads/documents/swissQprint/Product%20data/KX2/Product-data-sheet_KX2_EN.pdf). Material/finish validation, coating advice, and application exclusions. Historical property/shelf-life values must not override current stock documentation.

### S42

[RIP: EasyMedia overview](https://helpdesk.caldera.com/hc/en-us/articles/4406062467857-EasyMedia-Overview). Production-condition setup, calibration, and profiling workflow.

### S43

[RIP: CalderaRIP V19 changelog](https://helpdesk.caldera.com/hc/en-us/articles/38260212577041-CalderaRIP-V19-Changelog). Relevant 2026 fixes to SQPE modes and special-ink assignment; check the installed release rather than assuming a file error.

### S44

[RIP: Generation 2 print module interface](https://helpdesk.caldera.com/hc/en-us/articles/4411888808465-swissQprint-generation-2-Print-module-interface). Distinguishes Amber qualities/pass settings from profiled materials; older resolution nomenclature.

### S45

[RIP: Generation 3 printer settings](https://helpdesk.caldera.com/hc/en-us/articles/4411873726225-swissQprint-generation-3-Printer-Settings). Material linkage to Amber, ink reordering, and compensation context. Not permission to alter a live printer.

### S46

[OEM, archive-hosted: Nyala UV Inkjet System operating manual, 2013](https://manualzz.com/doc/6408060/swissqprint-nyala-uv-inkjet-system-operating-manual). Historical Amber/AMC/RTLView concepts and flatbed/roll layering. Archive transcription is not a current authenticated manual; original pagination and diagrams should be checked before exact legacy operation.

### S47

[RIP: Ergosoft error in printing swissQprint](https://ergosoftripsolutions.zohodesk.eu/portal/en/kb/articles/error-in-printing-swissqprint). Lory print environments require importing/synchronizing the device SQPE with printer-specific settings.

### S48

[OEM: Support](https://www.swissqprint.com/ch/en/company/support/). Entry point for manufacturer/service-partner assistance and the appropriate current manuals.

### S49

[OEM: Press/download corner](https://www.swissqprint.com/ch/en/news/press/). Current brochure links and official extranet entry. Public research did not obtain a complete current operator/service-manual set.

## Cutter workflows

### S50

[RIP: Caldera supported devices and PrimeCenter cut drivers](https://www.caldera.com/resources/supported-devices/). Reviewed 2026-12-04. Distinguishes generic exchange formats from branded integrations, with version/license-specific support for ZCC, Kongsberg, Summa, and others.

### S51

[RIP: Automatic material and cutting-method associations](https://helpdesk.caldera.com/hc/en-us/articles/10202928368657-How-to-automatically-associate-materials-and-methods-in-Cutter-Tools-Configuration). August 2026 revision. Defines printer-media, cutter-material, contour, and method mapping; driver capability determines available controls.

### S52

[Cutter OEM: Zünd Cut Center](https://www.zund.com/en/software/zuend-cut-center). Reviewed 2026-12-04. Vector import, reusable material/import parameters, Cut Server, and third-party ZCC integration. Public feature descriptions do not establish a complete proprietary file schema.

### S53

[RIP: PrintFactory Cutting](https://support.printfactory.cloud/portal/en/kb/articles/cutting). Reviewed 2026-12-04. Vendor training for preparing print-and-cut jobs in Layout; actual cutter/driver support must be checked for the installed version.

## Refresh and provenance rules

When updating a reference, record the review date, document date/revision when shown, model/driver scope, original URL, and any unresolved contradiction. Do not invent a document revision from a search engine's crawl date. Prefer OEM-hosted originals; preserve a clear historical label for reseller-hosted OEM files. Never treat a search snippet, nominal product name, or optional-ink catalog as a verified shop configuration.
