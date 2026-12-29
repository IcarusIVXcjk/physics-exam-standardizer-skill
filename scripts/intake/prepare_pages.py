"""为 OCR 和裁图生成共用的工作页。手机照片默认增强，扫描页按需处理。"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from shared.image_common import PAGE_MANIFEST, collect_images, file_sha256
from intake import scan_v2


def image_pages(inputs):
    for path in inputs:
        for image in collect_images(path):
            if (image.parent / PAGE_MANIFEST).exists():
                raise ValueError(f"已制备过的图片请直接交给 OCR 和裁图：{image}")
            digest = file_sha256(image)
            with Image.open(image) as doc:
                for frame in range(getattr(doc, "n_frames", 1)):
                    doc.seek(frame)
                    page = ImageOps.exif_transpose(doc)
                    if "A" in page.getbands() or "transparency" in page.info:
                        white = Image.new("RGB", page.size, "white")
                        rgba = page.convert("RGBA")
                        white.paste(rgba, mask=rgba.getchannel("A"))
                        page = white
                    yield page.convert("RGB"), dict(
                        source=str(image.resolve()), source_sha256=digest, frame=frame + 1)


def pdf_bitmap(page, stats):
    """单张正向满版图按原像素解码。带图层、旋转或裁切的页保留可见合成效果。"""
    from intake.pdf_type_probe import fitz
    if (stats["image_count"] == 1 and not stats["char_count"] and not stats["vector_count"]
            and not page.rotation and page.first_annot is None and page.first_widget is None):
        info = page.get_image_info(xrefs=True)[0]
        w, h = page.rect.width, page.rect.height
        matrix = info["transform"]
        if (info["xref"] and not info.get("has-mask", False)
                and np.allclose(matrix, (w, 0, 0, h, 0, 0), atol=.01)
                and abs(info["width"] * h / (info["height"] * w) - 1) < .01):
            pix = fitz.Pixmap(page.parent, info["xref"])
            if not pix.alpha and pix.colorspace and pix.colorspace.n in (1, 3):
                mode = "RGB" if pix.colorspace.n == 3 else "L"
                return Image.frombytes(mode, (pix.width, pix.height), pix.samples).convert("RGB"), "embedded"
    pix = page.get_pixmap(dpi=300, colorspace=fitz.csRGB, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples), "render-300dpi"


def pdf_pages(path, skipped, selected):
    from intake.pdf_type_probe import (fitz, page_stats, classify_page,
                                DEFAULT_CHAR_THRESHOLD, DEFAULT_IMAGE_COVERAGE)
    digest = file_sha256(path)
    with fitz.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF 需要密码")
        for num, page in enumerate(doc, 1):
            stats = page_stats(page)
            kind = classify_page(stats, DEFAULT_CHAR_THRESHOLD, DEFAULT_IMAGE_COVERAGE)
            if not any(stats.values()):
                kind = "空白页"
            # Explicit selection also covers scans with a searchable OCR layer.
            include = num in selected if selected else kind == "扫描型"
            if not include:
                skipped.append({"page": num, "kind": kind})
                continue
            image, method = pdf_bitmap(page, stats)
            yield image, dict(source=str(path.resolve()), source_sha256=digest,
                              pdf_page=num, method=method, kind=kind)


def prepare(inputs, out, *, scans=False, enhance_pages=(), scan_pages=()):
    if out.exists():
        raise FileExistsError(f"请使用新的工作页目录：{out}")
    pdf = any(p.suffix.lower() == ".pdf" for p in inputs)
    if pdf and len(inputs) != 1:
        raise ValueError("每次只处理一份 PDF，图片可按页序传入多张")
    if scan_pages and not pdf:
        raise ValueError("--scan-pages 只适用于 PDF")
    if enhance_pages and not (scans or pdf):
        raise ValueError("指定增强页时，扫描图请加 --scans，手机照片默认全部增强")
    selected, enhance = set(scan_pages), set(enhance_pages)
    skipped, records = [], []
    pages = pdf_pages(inputs[0], skipped, selected) if pdf else image_pages(inputs)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv.setNumThreads(4)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "pages"
        stage.mkdir()
        for index, (image, rec) in enumerate(pages, 1):
            number = rec.get("pdf_page", index)
            use_v2 = not (pdf or scans) or number in enhance
            path = stage / f"page{number:04d}.png"
            if use_v2:
                pixels, meta = scan_v2.scan(np.asarray(image))[:2]
                result = Image.fromarray(pixels)
                rec.update(meta)
            else:
                result = image
                rec.update(source_size=image.size, size=image.size, matrix=np.eye(3).tolist())
            result.save(path, compress_level=4)
            rec.update(page=number, file=path.name, sha256=file_sha256(path),
                       mode="v2" if use_v2 else "preserve")
            records.append(rec)
            print(path.name, rec["mode"], result.size)
        missing = (selected | enhance) - {r["page"] for r in records}
        if missing:
            raise ValueError(f"以下页不存在或未选为扫描页：{sorted(missing)}")
        if not records:
            raise ValueError("没有可处理的扫描页。原生 PDF 请走 pdf_extract.py")
        manifest = dict(format="exam-pages-v1", pages=records, skipped=skipped)
        (stage / PAGE_MANIFEST).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        stage.rename(out)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="有序照片、图片目录或单份 PDF")
    parser.add_argument("--out", type=Path, required=True, help="尚不存在的工作页目录")
    parser.add_argument("--scans", action="store_true", help="输入为扫描图，默认保留彩色与原尺寸")
    parser.add_argument("--scan-pages", type=int, nargs="+", default=[],
                        help="人工确认的 PDF 扫描页，覆盖自动判型，按原页码列出")
    parser.add_argument("--enhance-pages", type=int, nargs="+", default=[],
                        help="只增强指定扫描页，从 1 开始，PDF 使用原页码")
    args = parser.parse_args()
    try:
        result = prepare(args.inputs, args.out, scans=args.scans,
                         enhance_pages=args.enhance_pages, scan_pages=args.scan_pages)
    except (OSError, ValueError, RuntimeError, cv.error) as exc:
        parser.exit(1, f"[错误] {exc}\n")
    print(f"工作页 {len(result['pages'])} 张，跳过 {len(result['skipped'])} 页，详见 {PAGE_MANIFEST}")


if __name__ == "__main__":
    main()
