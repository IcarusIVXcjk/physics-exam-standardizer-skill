#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
locate_figures.py —— 题图漏检补位辅助工具

用途：PP-DocLayoutV2 有时会漏掉"题干右侧/下方混排小图"。本脚本先用 OCR 找出
      题干中"如图所示 / 图像如图 / 如图"等关键词的坐标，按页面方向生成粗定位
      候选裁剪框（横版图在右侧、竖版图在下方），输出候选图供人工确认与微调。
      模型漏检的题先用本脚本把"图在哪个区域"定下来，不盲估坐标。

用法（输入必须是矫正图：先跑 crop_figures.py --save-corrected 拿到 <原名>_corrected.png，
      禁止用未矫正原图——候选框坐标必须与裁图坐标同基准，否则框歪）：
    ./scripts/run.ps1 locate_figures <矫正图路径或目录> --out <输出目录>
    ./scripts/run.ps1 locate_figures page_corrected.png --out figures --keywords "如图所示,图像如图"

输出：
    <图名>_cand01.png ...   候选题图（粗定位，边界需人工 Read 后微调）
    locate_report.json      关键词坐标 + 候选框

注意：候选区只保证"图在框内"，通常带上题干尾句、图的边界不准；
     确认是题图后必须微调框位、剔除混入文字，再插入文档。
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# 必须在导入 paddleocr 之前设置，否则 oneDNN 默认开启会撞 bug
os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")

from shared.image_common import collect_images

# 触发"题干配图"的关键词（命中即判定该题附近应有图）
DEFAULT_KEYWORDS = ["如图所示", "图像如图", "如图", "图所示", "x-t图像", "v-t图像"]

# 同一行关键词词块的 y 中心容差（像素），超过则视为不同行
LINE_Y_TOLERANCE = 15
# 横版双栏：候选框从题干行水平中点偏右 0.55 处开始（避开题干文字）
LANE_SPLIT_RATIO = 0.55
# 候选框向下覆盖的行数：横版右侧选项区约 4 行，竖版题干下方约 3 行
LANE_ROWS_HORIZONTAL = 4
LANE_ROWS_VERTICAL = 3
# 候选框行高下限（像素），防止题干行过矮导致框被压扁
MIN_ROW_HEIGHT = 20


def parse_args():
    ap = argparse.ArgumentParser(description="题干配图关键词定位与候选裁剪")
    ap.add_argument("input", help="图片路径或目录")
    ap.add_argument("--out", default="./figures", help="输出目录")
    ap.add_argument("--keywords", default=",".join(DEFAULT_KEYWORDS),
                    help="逗号分隔的触发关键词")
    ap.add_argument("--margin", type=int, default=12,
                    help="候选框在关键词行高上下扩展的像素数")
    return ap.parse_args()


def load_ocr():
    from paddleocr import PaddleOCR
    # paddleocr 3.x：show_log/use_angle_cls 已移除，方向分类用 use_textline_orientation
    return PaddleOCR(lang="ch", use_textline_orientation=False)


def read_words(ocr, arr):
    """paddleocr 3.x predict 结果 -> [{text, box(xyxy), score}]。"""
    res = ocr.predict(arr)
    words = []
    if not res:
        return words
    d = res[0]
    texts = d.get("rec_texts") or []
    scores = d.get("rec_scores") or []
    polys = d.get("rec_polys") or d.get("dt_polys") or []
    for i, text in enumerate(texts):
        if i >= len(polys):
            continue
        poly = polys[i]
        xs = [pt[0] for pt in poly]
        ys = [pt[1] for pt in poly]
        words.append({
            "text": text,
            "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
            "score": float(scores[i]) if i < len(scores) else 0.0,
        })
    return words


def merge_hit_lines(hits):
    """把同行（y 中心接近）的关键词词块合并成行块，返回 [{yc, box, text}]。"""
    merged = []
    for h in sorted(hits, key=lambda x: x["box"][1]):
        yc = (h["box"][1] + h["box"][3]) / 2
        if merged and abs(yc - merged[-1]["yc"]) < LINE_Y_TOLERANCE:
            m = merged[-1]
            m["box"] = [min(m["box"][0], h["box"][0]), min(m["box"][1], h["box"][1]),
                        max(m["box"][2], h["box"][2]), max(m["box"][3], h["box"][3])]
            m["text"] += " " + h["text"]
        else:
            merged.append({"yc": yc, "box": h["box"], "text": h["text"]})
    return merged


def candidate_box(m, W, H, margin, horizontal):
    """按页面方向生成粗定位候选框（xyxy）。"""
    x1, y1, x2, y2 = m["box"]
    row_h = max(MIN_ROW_HEIGHT, y2 - y1)
    if horizontal:
        row_mid = int(x1 + (x2 - x1) * LANE_SPLIT_RATIO)
        return [row_mid, max(0, y1 - margin), W,
                min(H, y2 + row_h * LANE_ROWS_HORIZONTAL)]
    return [max(0, x1 - margin), y2, min(W, x2 + margin),
            min(H, y2 + row_h * LANE_ROWS_VERTICAL)]


def process_one_image(img_path, ocr, keywords, out_dir, margin, reports):
    """识别单张照片中的关键词行，逐行裁出候选图并写报告。"""
    img = Image.open(img_path).convert("RGB")
    W, H = img.size
    words = read_words(ocr, np.asarray(img))
    hits = [w for w in words if any(k in w["text"] for k in keywords)]

    cand_idx = 0
    for m in merge_hit_lines(hits):
        x1, y1, x2, y2 = m["box"]
        horizontal = W >= H
        cand = candidate_box(m, W, H, margin, horizontal)
        cand_idx += 1
        crop = img.crop(tuple(cand))
        out_name = f"{img_path.stem}_cand{cand_idx:02d}.png"
        crop.save(out_dir / out_name)
        reports.append({
            "source": str(img_path),
            "keyword": m["text"],
            "keyword_box": [int(x1), int(y1), int(x2), int(y2)],
            "candidate_box": cand,
            "output": str(out_dir / out_name),
            "note": "粗定位候选区，人工 Read 确认是否题图、微调框位并剔除混入文字",
        })
        print(f"  候选 -> {out_name}  关键词={m['text'][:30]!r}  框={cand}")


def main() -> int:
    args = parse_args()
    keywords = [k for k in args.keywords.split(",") if k.strip()]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    ocr = load_ocr()
    reports = []
    for img_path in collect_images(args.input):
        process_one_image(img_path, ocr, keywords, out_dir, args.margin, reports)

    report_path = out_dir / "locate_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(reports, f, ensure_ascii=False, indent=2)
    print(f"\n[完成] 共 {len(reports)} 个候选题干位置，报告: {report_path}")
    print("[提示] 逐个打开候选图确认是否为题图；是题图则微调框位、剔除文字后替换进文档，不是则忽略。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
