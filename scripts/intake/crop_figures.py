#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
crop_figures.py —— 基于 PaddleOCR/PaddleX 版面分析的试卷题图自动裁剪工具

用途：把手机拍摄 / 扫描的试卷照片，自动检测其中的题图（Figure/Image）区域，
      输出每个题图的裁剪图 + 坐标报告，供排版流程直接使用。

用法：
    ./scripts/run.ps1 crop_figures <图片路径或目录> [--out 输出目录] [--vis] [--save-corrected]

示例：
    ./scripts/run.ps1 crop_figures photos/page1.jpg --out figures --vis
    ./scripts/run.ps1 crop_figures photos/ --out figures --save-corrected

输出：
    <图名>_fig01.png ...        每个题图区域的裁剪图
    crop_report.json            坐标清单（题目对齐用）
    <图名>_vis.png              （仅 --vis）画框可视化预览
    <图名>_corrected.png        （仅 --save-corrected）矫正图（无歪斜原图，供手动裁图/核对）

技术说明：
    - 版面检测模型：PP-DocLayoutV2（把每道题的小图逐块框出，而非整页一个大框）
    - prepare_pages 工作页直接检测，其他图片沿用文档方向矫正和去歪斜。
    - 必须设置环境变量 PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT=False，
      否则 paddlepaddle 3.3 在 CPU 上会撞 oneDNN 兼容性 bug（PIR 模式）。
    - 裁剪源使用矫正后的图像，坐标与检测框天然对齐。
"""

import argparse
import json
import sys
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# 必须在导入 paddlex 之前设置，否则 oneDNN 默认开启会撞 bug
os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")

from shared.image_common import page_inputs

# PP-DocLayoutV2 中"图"区域的核心标签；figure_caption 默认并入空间上最近的主图。
# 含 chart（试卷函数图像 x-t/v-t 图都是 chart 标签！）、table、equation：
# 模型常把带公式的图、表格型图误标成这几类，漏检就漏在这；宁多勿漏，
# 多裁出的非题图靠 check_crops + 人工核对排除（比对报告 label 字段即可判断）。
# 历史事故：CORE_FIGURE_LABELS 曾漏 chart，模型明明检出的 x-t/v-t 图全被静默丢弃
# （复盘时误归因为"模型漏检 40%"），chart 必须保留。
CORE_FIGURE_LABELS = ("image", "figure", "table", "equation", "chart")
CAPTION_LABEL = "figure_caption"

# 图注默认并入空间上最近的主图，不再单独裁成一张“图注图片”。
CAPTION_MAX_GAP_PX = 60
CAPTION_MAX_GAP_RATIO = 0.45
DEDUP_IOU_THRESHOLD = 0.85
# 不同扫描分辨率使用不同外扩量；默认约为长边的 0.5%，且不低于 10px。
BOX_PAD_PX = 10
BOX_PAD_RATIO = 0.005
# 可视化标注文字相对框顶的上移像素数（防止文字压在图上）
LABEL_OFFSET_Y = 18
# 可视化框线宽（像素）与框线颜色（红）
BOX_LINE_WIDTH = 3
BOX_COLOR = (255, 0, 0)
# 坐标框最少需要的坐标分量个数
COORD_MIN_LEN = 4
# 报告中置信度保留位数、控制台展示位数
SCORE_ROUND = 4
SCORE_REPORT_FMT = ".3f"
SCORE_LABEL_FMT = ".2f"


def parse_args():
    parser = argparse.ArgumentParser(description="试卷题图自动裁剪工具")
    parser.add_argument("input", help="图片路径或目录")
    parser.add_argument("--out", default="./figures", help="输出目录（默认 ./figures）")
    parser.add_argument("--vis", action="store_true", help="生成画框可视化预览")
    parser.add_argument("--include-caption", dest="include_caption", action="store_true", default=True,
                        help="把邻近图注并入主图（默认开启，保留旧参数兼容）")
    parser.add_argument("--exclude-caption", dest="include_caption", action="store_false",
                        help="不把 figure_caption 并入主图")
    parser.add_argument("--min-score", type=float, default=0.3,
                        help="检测置信度阈值（默认 0.3，宁多勿漏；漏检再靠题干关键词核对补裁）")
    parser.add_argument("--pad-px", type=int, default=None,
                        help="检测框四边外扩像素；默认 max(10, 图像长边×0.5%%)")
    parser.add_argument("--device", default="cpu", help="推理设备 cpu/gpu（默认 cpu）")
    parser.add_argument("--save-corrected", action="store_true",
                        help="同时输出矫正图（<原名>_corrected.png），供手动裁图/边界核对使用")
    return parser.parse_args()


def get_layout_pipeline(device: str, prepared=False):
    """创建定制版面分析管线：文档矫正 + PP-DocLayoutV2 版面检测"""
    try:
        from paddlex.inference.pipelines import load_pipeline_config
        from paddlex import create_pipeline
    except ImportError:
        print("[错误] 未安装 paddlex/paddleocr，请先运行: "
              "python -m pip install paddlepaddle paddleocr", file=sys.stderr)
        sys.exit(1)

    cfg = load_pipeline_config("layout_parsing")
    if prepared:
        cfg["use_doc_preprocessor"] = False
    cfg["use_seal_recognition"] = False
    cfg["use_table_recognition"] = False
    cfg["use_formula_recognition"] = False
    cfg["SubModules"]["LayoutDetection"]["model_name"] = "PP-DocLayoutV2"
    pipeline = create_pipeline(config=cfg, device=device)
    return pipeline


def box_iou(first, second) -> float:
    """两个 xyxy 框的交并比，用于合并不同标签的同一检测区域。"""
    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])
    intersection = max(0, x2 - x1) * max(0, y2 - y1)
    first_area = max(0, first[2] - first[0]) * max(0, first[3] - first[1])
    second_area = max(0, second[2] - second[0]) * max(0, second[3] - second[1])
    union = first_area + second_area - intersection
    return intersection / union if union else 0.0


def deduplicate_boxes(figures: list) -> list:
    """高重叠框合并外接区域，避免不同标签各缺一部分时再次丢元素。"""
    unique = []
    for item in figures:
        duplicate_index = next(
            (idx for idx, old in enumerate(unique)
             if box_iou(item[:4], old[:4]) >= DEDUP_IOU_THRESHOLD),
            None,
        )
        if duplicate_index is None:
            unique.append(item)
            continue
        old = unique[duplicate_index]
        winner = item if item[4] > old[4] else old
        unique[duplicate_index] = (
            min(item[0], old[0]), min(item[1], old[1]),
            max(item[2], old[2]), max(item[3], old[3]),
            winner[4], winner[5],
        )
    return unique


def caption_gap(figure, caption) -> float:
    """返回主图与邻近图注的垂直间距；横向不相邻时返回无穷大。"""
    fx1, fy1, fx2, fy2 = figure[:4]
    cx1, cy1, cx2, cy2 = caption[:4]
    caption_center_x = (cx1 + cx2) / 2
    horizontal_overlap = min(fx2, cx2) > max(fx1, cx1)
    if not horizontal_overlap and not fx1 <= caption_center_x <= fx2:
        return float("inf")
    gap = max(fy1 - cy2, cy1 - fy2, 0)
    max_gap = max(CAPTION_MAX_GAP_PX, (fy2 - fy1) * CAPTION_MAX_GAP_RATIO)
    return float(gap) if 0 < gap <= max_gap else float("inf")


def merge_captions(figures: list, captions: list) -> list:
    """把图注并入最近主图；孤立图注不单独输出，避免图与图注变成两道题图。"""
    merged = []
    used_captions = set()
    for figure in figures:
        candidates = [(caption_gap(figure, caption), idx, caption)
                      for idx, caption in enumerate(captions) if idx not in used_captions]
        candidates = [item for item in candidates if item[0] != float("inf")]
        if candidates:
            _, caption_index, caption = min(candidates, key=lambda item: item[0])
            used_captions.add(caption_index)
            figure = (min(figure[0], caption[0]), min(figure[1], caption[1]),
                      max(figure[2], caption[2]), max(figure[3], caption[3]),
                      figure[4], figure[5])
        merged.append(figure)
    return merged


def extract_figures(layout_result, include_caption: bool, min_score: float):
    """提取主图，合并高重叠框，并把邻近 figure_caption 并入所属主图。"""
    figures = []
    captions = []
    boxes = layout_result.get("boxes") or []
    for box in boxes:
        if not isinstance(box, dict):
            continue
        label = box.get("label", "")
        score = float(box.get("score", 0.0))
        coord = box.get("coordinate")
        if score < min_score or not coord or len(coord) < COORD_MIN_LEN:
            continue
        item = (*map(int, coord[:4]), score, label)
        if label in CORE_FIGURE_LABELS:
            figures.append(item)
        elif include_caption and label == CAPTION_LABEL:
            captions.append(item)
    figures = deduplicate_boxes(figures)
    return merge_captions(figures, captions) if include_caption else figures


def _load_corrected_image(res):
    """取管线矫正后的图像（坐标与检测框天然对齐）；无输出返回 None。"""
    doc_res = res.get("doc_preprocessor_res") or {}
    canvas = doc_res.get("output_img")
    if canvas is None:
        return None
    img = Image.fromarray(np.asarray(canvas).astype("uint8"))
    return img.convert("RGB") if img.mode != "RGB" else img


def save_corrected(img, img_path, out_dir, enabled: bool) -> None:
    """按需把矫正图写盘（供手动裁图/边界核对）；与是否检测到题图无关。"""
    if not enabled:
        return
    img.save(out_dir / f"{img_path.stem}_corrected.png")
    print(f"  矫正图 -> {img_path.stem}_corrected.png")


def detect_layout(pipeline, img_path: str, prepared=False) -> dict:
    """只跑文档矫正 + 版面检测，绕开分型流水线默认附带的整页 OCR。

    裁图只消费矫正图与版面框，整页文字识别由独立的 ocr_extract.py 完成；
    版面流水线 predict 内部会再跑一遍整页 OCR，结果本脚本不消费，在 CPU 上
    却极慢，因此直连矫正子流水线与版面检测模型两段子模型取所需结果。
    """
    if prepared:
        # Keep the exact RGB canvas for cropping. Paddle's detector consumes BGR.
        with Image.open(img_path) as source:
            canvas = np.asarray(source.convert("RGB"))
        det = next(iter(pipeline.layout_det_model(canvas[:, :, ::-1].copy())))
        return {"doc_preprocessor_res": {"output_img": canvas}, "layout_det_res": det}
    image_array = pipeline.img_reader([img_path])[0]
    pre = list(pipeline.doc_preprocessor_pipeline(
        image_array,
        use_doc_orientation_classify=True,
        use_doc_unwarping=True,
    ))[0]
    det = list(pipeline.layout_det_model(pre["output_img"]))[0]
    return {"doc_preprocessor_res": pre, "layout_det_res": det}


def process_one_image(img_path, pipeline, out_dir, args, reports):
    """处理单张照片：检测题图、逐框裁剪、写报告与可视化，返回是否成功。"""
    print(f"[处理] {img_path.name} ...")
    try:
        res = detect_layout(pipeline, str(img_path), prepared=args.prepared)
    except Exception as e:
        print(f"[警告] {img_path.name} 处理失败: {e}", file=sys.stderr)
        return False

    img = _load_corrected_image(res)
    if img is None:
        print(f"[警告] {img_path.name} 无矫正图像输出，跳过", file=sys.stderr)
        return False

    save_corrected(img, img_path, out_dir, args.save_corrected)

    layout_res = res.get("layout_det_res") or {}
    figures = extract_figures(layout_res, args.include_caption, args.min_score)
    if not figures:
        print(f"[提示] {img_path.name} 未检测到题图区域（可用 --vis 查看检测情况）")
        return True

    vis_img = img.copy()
    draw = ImageDraw.Draw(vis_img) if args.vis else None
    w, h = img.size
    pad_px = args.pad_px if args.pad_px is not None else max(BOX_PAD_PX, round(max(w, h) * BOX_PAD_RATIO))

    for idx, (x1, y1, x2, y2, score, label) in enumerate(figures, start=1):
        x1, y1 = max(0, x1 - pad_px), max(0, y1 - pad_px)
        x2, y2 = min(w, x2 + pad_px), min(h, y2 + pad_px)
        if x2 <= x1 or y2 <= y1: continue
        crop = img.crop((x1, y1, x2, y2))
        out_name = f"{img_path.stem}_fig{idx:02d}.png"
        crop.save(out_dir / out_name)
        reports.append({
            "source": str(img_path),
            "output": str(out_dir / out_name),
            "label": label,
            "score": round(score, SCORE_ROUND),
            "box_xyxy": [x1, y1, x2, y2],
            "pad_px": pad_px,
            "corrected_source": (str(img_path) if args.prepared else
                                 str(out_dir / f"{img_path.stem}_corrected.png") if args.save_corrected else ""),
            "size": [x2 - x1, y2 - y1],
        })
        print(f"  裁剪 -> {out_name}  框={[x1, y1, x2, y2]}  置信度={score:{SCORE_REPORT_FMT}}")
        if draw is not None:
            draw.rectangle([x1, y1, x2, y2], outline=BOX_COLOR, width=BOX_LINE_WIDTH)
            draw.text((x1, max(0, y1 - LABEL_OFFSET_Y)),
                      f"fig{idx:02d} {label} {score:{SCORE_LABEL_FMT}}", fill=BOX_COLOR)

    if args.vis and draw is not None:
        vis_img.save(out_dir / f"{img_path.stem}_vis.png")
    return True


def main() -> int:
    args = parse_args()
    images, args.prepared = page_inputs(args.input)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[初始化] 加载版面分析模型（首次运行会自动下载模型）...")
    pipeline = get_layout_pipeline(args.device, prepared=args.prepared)

    reports = []
    if args.pad_px is not None and args.pad_px < 0:
        print("[错误] --pad-px 不能为负数", file=sys.stderr)
        return 1
    failed_pages = []
    for img_path in images:
        if not process_one_image(img_path, pipeline, out_dir, args, reports):
            failed_pages.append(img_path.name)

    report_path = out_dir / "crop_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(reports, f, ensure_ascii=False, indent=2)

    print(f"\n[完成] 共裁剪 {len(reports)} 个题图，报告: {report_path}")
    if not reports:
        print("[提示] 0 个输出 —— 请用 --vis 生成可视化检查模型是否生效，"
              "或调低 --min-score")
    if failed_pages:
        print(f"[错误] {len(failed_pages)} 页处理失败: {', '.join(failed_pages)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
