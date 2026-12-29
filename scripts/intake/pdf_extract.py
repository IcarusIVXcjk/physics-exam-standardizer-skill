#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""提取 PDF 原生文字及位图、矢量候选图。候选框为显示坐标，需要逐图复核。"""
import argparse
import json
import sys
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        print("[错误] 未安装 PyMuPDF，请先运行: python -m pip install pymupdf", file=sys.stderr)
        sys.exit(1)

DEFAULT_DPI = 200


def extract_text(doc) -> str:
    """逐页提取文本层，页间加分隔标记。"""
    parts = []
    for i, page in enumerate(doc):
        text = (page.get_text("text") or "").strip()
        parts.append(f"\n===== 第{i + 1}页 =====\n{text}")
    return "".join(parts)


def candidates(page):
    for image in page.get_image_info():
        yield "raster", fitz.Rect(image["bbox"])
    paths = page.get_drawings()
    if not paths:
        return
    # 保留单根水平、竖直线。外围留出轴标、箭头和刻度文字的空间。
    groups = page.cluster_drawings(drawings=paths, x_tolerance=10, y_tolerance=10,
                                   final_filter=False)
    for box in groups or [page.rect * page.derotation_matrix]:
        yield "vector", box + (-14, -14, 14, 14)


def extract_figures(doc, out_dir, stem, dpi) -> list:
    """按显示位置(bbox)逐页渲染题图，返回报告行列表。"""
    report = []
    seq = 0
    for i, page in enumerate(doc):
        for kind, rect in candidates(page):
            bbox = (rect * page.rotation_matrix) & page.rect
            if bbox.is_empty:
                continue
            seq += 1
            name = f"{stem}_p{i + 1}_fig{seq:02d}.png"
            pix = page.get_pixmap(clip=fitz.Rect(bbox), dpi=dpi)
            pix.save(out_dir / name)
            report.append({"kind": kind, "page": i + 1, "bbox": [round(v, 1) for v in bbox],
                           "output": str(out_dir / name)})
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="数字型 PDF 候选提取：文字 + 题图（按显示位置渲染）")
    ap.add_argument("pdf", help="待提取的 PDF 路径（须为数字型）")
    ap.add_argument("--out", default="./extract", help="输出目录（默认 ./extract）")
    ap.add_argument("--dpi", type=int, default=DEFAULT_DPI, help=f"题图渲染分辨率（默认 {DEFAULT_DPI}）")
    args = ap.parse_args()

    try:
        doc = fitz.open(args.pdf)
    except Exception as e:
        print(f"[错误] 无法打开 PDF: {args.pdf} ({e})", file=sys.stderr)
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(args.pdf).stem

    text = extract_text(doc)
    text_path = out_dir / f"{stem}_text.txt"
    text_path.write_text(text, encoding="utf-8")

    figures = extract_figures(doc, out_dir, stem, args.dpi)
    fig_report = {"pdf": args.pdf, "text": str(text_path), "figures": figures}
    report_path = out_dir / f"{stem}_figures.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(fig_report, f, ensure_ascii=False, indent=2)

    print(f"文字提取: {len(text)} 字符 -> {text_path}")
    print(f"题图提取: {len(figures)} 张 -> {out_dir}")
    for r in figures:
        print(f"  第{r['page']}页 bbox={r['bbox']} -> {Path(r['output']).name}")
    print(f"报告: {report_path}")
    print("提示: 题图为按显示位置渲染，插入 Word 前先 Read 核对是否含混入文字/图注，再按题插入。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
