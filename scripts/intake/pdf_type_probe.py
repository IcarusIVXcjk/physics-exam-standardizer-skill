#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""按页识别扫描、数字和空白页，矢量绘制也算页面内容。"""
import argparse
import json
import sys

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        print("[错误] 未安装 PyMuPDF，请先运行: python -m pip install pymupdf", file=sys.stderr)
        sys.exit(1)

DEFAULT_CHAR_THRESHOLD = 50
DEFAULT_IMAGE_COVERAGE = 0.5


def page_stats(page) -> dict:
    """单页统计：文本字符数、图对象数、图像覆盖页面积比。"""
    text = page.get_text("text") or ""
    char_count = len(text.strip())
    images = page.get_image_info()
    total_area = 0.0
    for img in images:
        bbox = img.get("bbox")
        if bbox:
            total_area += (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
    page_area = float(page.rect.width * page.rect.height)
    coverage = total_area / page_area if page_area else 0.0
    return {"vector_count": len(page.get_drawings()), "char_count": char_count, "image_count": len(images),
            "image_coverage": round(coverage, 4)}


def classify_page(stats: dict, char_threshold: int, coverage_threshold: float) -> str:
    """单页类型：整页位图特征（低文本 + 高图像覆盖）→ 扫描型；否则数字型。"""
    if (stats["char_count"] < char_threshold and stats["image_count"] >= 1
            and stats["image_coverage"] > coverage_threshold):
        return "扫描型"
    return "数字型"


def main() -> int:
    ap = argparse.ArgumentParser(description="PDF 类型探测：扫描型（整页位图）vs 数字型（原生文本层）")
    ap.add_argument("pdf", help="待探测的 PDF 路径")
    ap.add_argument("--char-threshold", type=int, default=DEFAULT_CHAR_THRESHOLD,
                    help=f"数字型页面的最少文本字符数（默认 {DEFAULT_CHAR_THRESHOLD}）")
    ap.add_argument("--image-coverage", type=float, default=DEFAULT_IMAGE_COVERAGE,
                    help=f"扫描型页面的图像覆盖页面积比下限（默认 {DEFAULT_IMAGE_COVERAGE}）")
    ap.add_argument("--out", default=None, help="JSON 报告输出路径（可选）")
    args = ap.parse_args()

    try:
        doc = fitz.open(args.pdf)
    except Exception as e:
        print(f"[错误] 无法打开 PDF: {args.pdf} ({e})", file=sys.stderr)
        return 1
    if doc.page_count == 0:
        print("[错误] PDF 无有效页面", file=sys.stderr)
        return 1

    pages, votes = [], {"数字型": 0, "扫描型": 0}
    for i, page in enumerate(doc):
        stats = page_stats(page)
        if stats["char_count"] == 0 and stats["image_count"] == 0 and not stats["vector_count"]:
            pages.append({"page": i + 1, **stats, "kind": "空白页"})
            print(f"  第{i + 1}页: 空白页（不计票）")
            continue
        kind = classify_page(stats, args.char_threshold, args.image_coverage)
        votes[kind] += 1
        pages.append({"page": i + 1, **stats, "kind": kind})
        print(f"  第{i + 1}页: 文本{stats['char_count']}字符 图{stats['image_count']}个 矢量路径{stats['vector_count']}条 "
              f"覆盖{stats['image_coverage']:.1%} -> {kind}")

    kinds = [kind for kind, count in votes.items() if count]
    final_kind = "混合型" if len(kinds) > 1 else (kinds[0] if kinds else "空白页")
    print(f"逐页汇总 {votes} -> {final_kind}。扫描页走 OCR，数字页提取后核对矢量候选图。")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"pdf": args.pdf, "type": final_kind, "pages": pages},
                      f, ensure_ascii=False, indent=2)
        print(f"报告已写入: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
