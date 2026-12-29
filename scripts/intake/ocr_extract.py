#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ocr_extract.py —— 抠字环节：PaddleOCR 全卷文字提取（零 AI、必须执行）

位图类输入（图片 / 扫描型 PDF 的页面图）进入 Word 流水线前，必须先跑本脚本
拿到"会错的原材料"：全卷文字行 + 像素坐标（JSON 落盘）。

产出:
  ocr_report.json  [{image, lines:[{text, box:[x1,y1,x2,y2], score}]}]
  ocr_text.txt     （--txt 时）按图分节的纯文本版，供 AI 标注直接引用

用途约定（架构共识）:
  - 本脚本的**像素坐标是唯一定位/裁切基准**（crop_zoom 切区、裁图核对都用它）
  - 视觉识别结果用于文字核对，精确裁切使用当前图像的像素坐标。
  - OCR 会错，文字正确性由 AI 标注回原卷核对兜底（本脚本只保证可复现）

用法:
    ./scripts/run.ps1 ocr_extract <图片路径或目录> [--out 输出目录] [--txt]

退出码:
    0 = 提取完成
"""
import argparse
import json
import os
import sys
from pathlib import Path

from shared.image_common import page_inputs

os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")


def load_ocr(prepared=False):
    """加载 PaddleOCR（ch 模型，关闭文本行方向识别）。"""
    from paddleocr import PaddleOCR
    options = {}
    if prepared:
        options.update(use_doc_orientation_classify=False, use_doc_unwarping=False)
    return PaddleOCR(lang="ch", use_textline_orientation=False, **options)


def boxes_to_rect(box):
    """单行框 -> 矩形 [x1, y1, x2, y2]：rec_boxes 已是该格式（4 数）；rec_polys 四点框（8 数）算外接。"""
    if box is None:
        return None
    arr = list(box)
    if len(arr) == 4:
        return [int(arr[0]), int(arr[1]), int(arr[2]), int(arr[3])]
    if len(arr) >= 8:
        xs = [arr[i] for i in range(0, len(arr), 2)]
        ys = [arr[i + 1] for i in range(0, len(arr), 2)]
        return [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]
    return None


def ocr_one(ocr, img_path: Path) -> list:
    """单图识别，返回文字行列表 [{text, box, score}]，跳过空行。"""
    res = ocr.predict(str(img_path))
    if not res:
        return []
    d = res[0]
    texts = d.get("rec_texts") or []
    boxes = d.get("rec_boxes")
    if boxes is None or (hasattr(boxes, "__len__") and len(boxes) == 0):
        boxes = d.get("rec_polys") or []
    scores = d.get("rec_scores")
    if scores is None or (hasattr(scores, "__len__") and len(scores) == 0):
        scores = []
    lines = []
    for i, t in enumerate(texts):
        t = (t or "").strip()
        if not t:
            continue
        box = boxes_to_rect(boxes[i]) if i < len(boxes) and boxes[i] is not None else None
        score = round(float(scores[i]), 4) if i < len(scores) and scores[i] is not None else None
        lines.append({"text": t, "box": box, "score": score})
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description="抠字环节：PaddleOCR 全卷文字提取")
    ap.add_argument("input", help="图片路径或目录")
    ap.add_argument("--out", default="./ocr", help="输出目录（默认 ./ocr）")
    ap.add_argument("--txt", action="store_true", help="同时输出纯文本版 ocr_text.txt")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    images, prepared = page_inputs(args.input)

    print("[初始化] 加载 PaddleOCR（首次运行会自动下载模型）...")
    ocr = load_ocr(prepared=prepared)

    report = []
    txt_parts = []
    for p in images:
        print(f"  识别 {p.name} ...")
        lines = ocr_one(ocr, p)
        report.append({"image": str(p), "lines": lines})
        txt_parts.append(f"=== {p.name} ===")
        txt_parts.extend(line["text"] for line in lines)
        print(f"     -> {len(lines)} 行文字")

    report_path = out_dir / "ocr_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n[完成] 共 {len(report)} 张图，报告: {report_path}")

    if args.txt:
        txt_path = out_dir / "ocr_text.txt"
        Path(txt_path).write_text("\n".join(txt_parts), encoding="utf-8")
        print(f"  纯文本版: {txt_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
