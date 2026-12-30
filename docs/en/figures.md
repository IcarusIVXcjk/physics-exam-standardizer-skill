[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../references/原卷识别和裁图.md)

# Reading source pages and cropping diagrams

Start from the physical page order. Use names like `page01`, `page02` and `page10`. Inventory every question and illustration, including option images, experiments and diagrams without a “see figure” cue. Record the question number, location and source page.

## Prepare working pages

Check page order and orientation. Photos use EXIF orientation and small-angle deskew. Rotate a working copy first if text remains sideways. Directory inputs sort naturally by number. Pass files individually when names do not reflect page order.

Run one of the following patterns from the skill root in PowerShell 7. Replace **all** example input and output names with paths in your separate working area. Use a new output folder each time. Preparation uses Pillow, NumPy and OpenCV, plus PyMuPDF for PDFs.

| Input | Command pattern |
| --- | --- |
| Phone photos | `./scripts/run.ps1 prepare_pages photos --out pages` |
| Explicit order | `./scripts/run.ps1 prepare_pages b.jpg a.jpg --out pages` |
| Clean scan images | `./scripts/run.ps1 prepare_pages scans --scans --out pages` |
| PDF with scanned pages | `./scripts/run.ps1 prepare_pages source.pdf --out pages` |

Photos use V2 correction, shadow removal and bleed-through reduction to produce grayscale PNGs targeting 3000 pixels in height. Clean scans retain color and skip enhancement. Use `--enhance-pages 2 4` only for affected scan pages.

For PDFs, the tool prefers original pixels for a single upright full-page scan. It renders rotated or composite pages at 300 DPI. Digital and blank pages are skipped and recorded. A hidden OCR layer can mislead detection. To override it, give the **complete** list of scanned pages with `--scan-pages 2 4`. Both switches use one-based page numbers, using original numbering for PDFs. Use [native extraction](workflow.md) for digital pages and DOCX.

Compare each page to the source, checking edges, digits, indices, dashed lines and arrows. V2 leaves handwriting in place and can turn red notes gray or black. Check possible student marks against the color original. If color matters or fine lines suffer, rerun from original images with `--scans` and recheck coordinates.

## Recognize and locate

~~~text
./scripts/run.ps1 ocr_extract pages --out recognition --txt
./scripts/run.ps1 crop_figures pages --out candidates --vis
~~~

Keep `scan_manifest.json` next to the working pages. OCR and cropping verify the manifest and hashes and use the working pixel coordinates without a second rotation or stretch. The matrix maps upright source images or decoded PDF pages to working pages. Compare recognized text with the original. Keep candidates, final figures and working pages separate. Legacy inputs without prepared pages use the older correction path. Save the corrected image and check its coordinates.

For uncertain text, substitute actual pixel coordinates in `crop_zoom pages/page0001.png --box x1,y1,x2,y2 --scale 6 --out zoom`. Locate and refine crops on the same working page. Adjustments are left, top, right and bottom. Positive values expand the box. Negative values shrink it. These numbers illustrate syntax only.

~~~text
./scripts/run.ps1 locate_figures pages/page0001.png --out located
./scripts/run.ps1 crop_zoom pages/page0001.png --from-cand page0001_cand01.png --report located/locate_report.json --adjust=-20,0,0,50 --out review
~~~

## Review each crop

1. Match the box to the question using the objects, caption and coordinates. Verify the order of 甲, 乙, 丙, 丁 and option labels. Cross-check the inventory for omissions.
2. Zoom out beyond the edges even for high-confidence crops. Preserve direction labels, units, captions, scales, axis ends, arrows, dashes, junctions, wires, instrument readings and hands demonstrating an action. Exclude adjacent questions and preserve aspect ratio.
3. Remove only confirmed marks or dirt. Inspect mask edges. Where handwriting overlaps print ambiguously, keep the original and flag it. Identical hashes establish byte equality only.
4. Compare circuits segment by segment across the source, working page and exported figure. Trace the branch in question so a parallel route cannot hide a break. Check fine wires, switch gaps and terminal labels. Resolve differences against the original before drawing any line.

## Record the review

Run `./scripts/run.ps1 review_crop --help`. Record the question number, source, box and final file for each image. Generate overlays and comparisons first. After checking boundaries and print against the original, repeat with `--approve`. Review again after image changes. Validate with `./scripts/run.ps1 check_crop_manifest figures figures_manifest.json`. Inspect the rendered proof to confirm the figure still belongs to the correct question.

[Annotate the paper](annotation.md) · [Build both editions](workflow.md)
