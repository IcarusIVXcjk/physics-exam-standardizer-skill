#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_crops.py —— 裁剪题图几何风险扫描（原图对照验收的辅助工具）

对裁出的每张题图做确定性几何检查：
  1) 坐标轴角度：仅在 --figure-type axis 时有判定意义；auto 只给风险提示
  2) 边缘切字：边缘带暗像素密度超阈值 → 风险提示，不直接断言内容被切
  3) 内容截断启发式：某边“内容顶到边界终止” → 提示对照原卷核边界
  4) OCR 文字清单（参考，不硬拦）：供核对标签完整性

原则：几何计算是确定性的，但“贴边=切坏”“横竖线=坐标轴”都不是确定事实。
      默认只输出风险，退出码不被高误报启发式绑架；--strict + --figure-type axis
      才把角度/边缘风险升级为硬失败。完整性由 review_crop + manifest 原图对照闭环负责。

用法:
    ./scripts/run.ps1 check_crops <图片路径或目录> [--figure-type auto] [--angle-threshold 1.5] [--edge-band 8] [--edge-density 0.005] [--no-ocr]

退出码:
    0 = 无硬失败（风险提示照常输出，仍需原图对照验收）
    1 = 严格坐标图模式存在硬失败，或图片无法读取
"""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
import sys
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:
    print("[错误] 未安装 opencv-python（paddleocr 通常自带），请先运行: "
          "python -m pip install opencv-python", file=sys.stderr)
    sys.exit(1)

from shared.image_common import collect_images, file_sha256
from checks.check_crop_manifest import REVIEW_SUFFIXES

# 坐标轴偏离水平/垂直的最大角度（度），超过即判定"歪"
DEFAULT_ANGLE_THRESHOLD = 1.5
# 边缘切字检测：检查的边界带宽（像素）
EDGE_BAND_PX = 8
# 边界带内暗像素占比阈值，超过即判定"切到字"（正常图边缘应为白边，接近 0）
DEFAULT_EDGE_DENSITY = 0.005
# 暗像素判定阈值（灰度值低于此值算"有墨"）
DARK_PIXEL = 100
# 内容截断启发式：边界带内最低墨量（低于此值说明该边是干净白边，不疑）
CUT_EDGE_DENSITY = 0.02
# 内容截断启发式：边界带墨量 ≥ 内侧带墨量×此系数 才疑"内容顶边被切断"
CUT_RATIO_OVER_INNER = 0.5
# 内容截断启发式：内侧带取样宽度（像素，从边界带内缘再往里）
CUT_INNER_BAND = 16
# Canny 边缘检测参数
CANNY_LOW = 50
CANNY_HIGH = 150
# Hough 直线检测参数
HOUGH_RHO = 1
HOUGH_THETA_DEG = 1
HOUGH_THRESHOLD = 60
HOUGH_MIN_LINE_LEN = 40
HOUGH_MAX_GAP = 8
# 接近水平的线取偏差的容差：偏差 < 45° 视为"接近水平或垂直"
NEAR_AXIS_DEV = 45
# 轴线候选的"边缘贴合度"最低值：真坐标轴是长直实线，线上每个采样点都在边缘上（≈1）；
# 曲线（抛物线弧等）被 Hough 用 maxLineGap 间隙拼接出的"假直线"中间偏离真实边缘，
# 贴合度低——低于阈值排除该候选。历史事故：乙抛物线弧被 Hough 当"近水平轴线"，
# 报 1.99° 幽灵歪斜（坐标轴实测 0.0°），同一误报在验收重复出现四次。
AXIS_FIT_MIN_RATIO = 0.5


def edge_fit_ratio(edges: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> float:
    """线段"边缘贴合度"：沿线采样，落点周围 3×3 内含边缘像素的比例。

    真坐标轴 ≈ 1；曲线拟合段（弧被 Hough 拼接成弦）中间偏离真实边缘 → 低。
    """
    length = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5))
    steps = max(4, length // 4)  # 每 4px 采样一点，至少 4 点
    hits = 0
    h, w = edges.shape
    for i in range(steps + 1):
        t = i / steps
        x = int(round(x1 + (x2 - x1) * t))
        y = int(round(y1 + (y2 - y1) * t))
        x = min(max(x, 0), w - 1)
        y = min(max(y, 0), h - 1)
        if edges[max(0, y - 1):y + 2, max(0, x - 1):x + 2].any():
            hits += 1
    return hits / (steps + 1)


def gray_img(path: Path) -> np.ndarray:
    """读取图片并转灰度（uint8 二维数组），失败则退出。"""
    buf = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE) if buf.size else None
    if img is not None:
        return img
    from PIL import Image
    try:
        pil = Image.open(str(path)).convert("L")
    except Exception as exc:
        print(f"[错误] 无法读取图片: {path}（{exc}）", file=sys.stderr)
        sys.exit(1)
    return np.asarray(pil, dtype=np.uint8)


def detect_axes(gray: np.ndarray) -> tuple:
    """检测坐标轴系：返回 (has_axis, max_dev, excluded)。

    has_axis=True 表示图中同时存在近水平与近垂直直线（仅说明存在轴系候选），
    max_dev 为两条候选轴偏离水平/垂直角度的较大值——任意一条候选轴歪都不能被另一条抵消。
    excluded = 被边缘贴合度排除的曲线拟合候选线段数（Hough 误判防御，非错误）。
    仅检测到单方向直线（如一条孤立斜线）不构成轴系，返回 (False, None)—— 
    避免把图内本身存在的斜线（斜边、地面线）误判为"坐标轴歪了"。
    """
    edges = cv2.Canny(gray, CANNY_LOW, CANNY_HIGH)
    lines = cv2.HoughLinesP(edges, HOUGH_RHO, np.pi / (180 / HOUGH_THETA_DEG),
                            HOUGH_THRESHOLD, minLineLength=HOUGH_MIN_LINE_LEN,
                            maxLineGap=HOUGH_MAX_GAP)
    if lines is None:
        return False, None, 0
    best_h, best_v = None, None
    excluded = 0
    for line in lines[:, 0]:
        x1, y1, x2, y2 = line
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        if length < HOUGH_MIN_LINE_LEN:
            continue
        angle = abs(np.degrees(np.arctan2(dy, dx)))
        dev_h = min(angle, abs(180 - angle))   # 偏离水平的夹角
        dev_v = abs(90 - angle)                # 偏离垂直的夹角
        if dev_h <= NEAR_AXIS_DEV or dev_v <= NEAR_AXIS_DEV:
            # 曲线拟合段防御：贴合度过低的不当轴线候选（抛物线弧被 Hough 拼接成假直线）
            if edge_fit_ratio(edges, x1, y1, x2, y2) < AXIS_FIT_MIN_RATIO:
                excluded += 1
                continue
        if dev_h <= NEAR_AXIS_DEV:
            if best_h is None or length > best_h[0]:
                best_h = (length, float(dev_h))
        if dev_v <= NEAR_AXIS_DEV:
            if best_v is None or length > best_v[0]:
                best_v = (length, float(dev_v))
    if best_h is None or best_v is None:
        return False, None, excluded
    return True, max(best_h[1], best_v[1]), excluded


def edge_dark_ratio(gray: np.ndarray, band: int) -> float:
    """四边边缘带内暗像素占比（检测刻度/标签被切一半）。"""
    h, w = gray.shape
    bands = [gray[:band, :], gray[-band:, :], gray[:, :band], gray[:, -band:]]
    dark = sum(int((b < DARK_PIXEL).sum()) for b in bands)
    total = band * (2 * w + 2 * h)
    return dark / total if total else 0.0


def cut_suspicion(gray: np.ndarray, band: int) -> list:
    """检测四边"内容顶边被切断"的疑似边（内容截断启发式）。

    被裁一半/裁缺角的图：切口侧的内容（曲线、刻度、标签）直接顶到边界终止，
    边界带墨量与内侧带接近；正常图（尤其带白边）边界带应远淡于内侧。
    返回疑似边名称列表，如 ["下边", "右边"]；空列表 = 无嫌疑。
    """
    h, w = gray.shape
    inner = CUT_INNER_BAND
    sides = {
        "上边": (gray[:band, :], gray[band:band + inner, :]),
        "下边": (gray[-band:, :], gray[-band - inner:-band, :]),
        "左边": (gray[:, :band], gray[:, band:band + inner]),
        "右边": (gray[:, -band:], gray[:, -band - inner:-band]),
    }
    suspicious = []
    for name, (edge, mid) in sides.items():
        edge_ratio = float((edge < DARK_PIXEL).mean())
        mid_ratio = float((mid < DARK_PIXEL).mean())
        if edge_ratio >= CUT_EDGE_DENSITY and edge_ratio >= mid_ratio * CUT_RATIO_OVER_INNER:
            suspicious.append(f"{name}(边缘墨量{edge_ratio:.0%}/内侧{mid_ratio:.0%})")
    return suspicious


# PaddleOCR 实例全局复用（模型只加载一次，多张图共用，避免每张图重复加载）
_OCR_INSTANCE = None
OCR_OPTIONS = dict(lang="ch", use_textline_orientation=False)


def get_ocr():
    """获取全局复用的 PaddleOCR 实例（惰性初始化，首次调用才加载模型）。"""
    global _OCR_INSTANCE
    if _OCR_INSTANCE is None:
        os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")
        from paddleocr import PaddleOCR
        _OCR_INSTANCE = PaddleOCR(**OCR_OPTIONS)
    return _OCR_INSTANCE


def ocr_words(path: Path):
    """PaddleOCR 提取图内文字清单（参考项，不参与判定）。"""
    res = get_ocr().predict(str(path))
    words = []
    if res:
        d = res[0]
        words = d.get("rec_texts") or []
    return [w for w in words if w and w.strip()]


def ocr_profile():
    """模型或软件变更后自动失效。只在当前作业目录缓存识别文字。"""
    root = Path(os.environ.get("PADDLE_PDX_CACHE_HOME", Path.home() / ".paddlex")) / "official_models"
    files = sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns)
                   for p in root.glob("*/inference*") if p.is_file())
    return json.dumps([version("paddleocr"), version("paddlex"), OCR_OPTIONS, str(root), files])


def cached_words(path, cache, profile):
    if not cache:
        return ocr_words(path)
    key = hashlib.sha256((profile + file_sha256(path)).encode()).hexdigest()
    file = cache / (key + ".json")
    try:
        words = json.loads(file.read_text("utf8"))
        if isinstance(words, list) and all(isinstance(w, str) for w in words):
            print(f"[复用] {path.name} 图内文字")
            return words
    except (OSError, ValueError):
        pass
    words = ocr_words(path)
    try:
        cache.mkdir(exist_ok=True, parents=True)
        file.write_text(json.dumps(words, ensure_ascii=False), "utf8")
    except OSError as exc:
        print(f"[提示] 识别成功，未保存缓存 {exc}")
    return words


def check_one(path: Path, args) -> list:
    """检查单张图；只有严格坐标图模式把启发式风险升级为硬失败。"""
    report = []
    gray = gray_img(path)
    hard_geometry = args.strict and args.figure_type == "axis"
    if args.figure_type not in {"circuit", "photo", "blank"}:
        has_axis, dev, excluded = detect_axes(gray)
        if excluded:
            report.append(f"[提示] {path.name} 排除 {excluded} 条曲线拟合候选线段（非错误）")
        if not has_axis:
            level = "[失败]" if hard_geometry else ("[提示]" if args.figure_type == "axis" else "[参考]")
            report.append(f"{level} {path.name} 未检出完整轴系候选（坐标图须回原卷确认）")
        elif dev > args.angle_threshold:
            level = "[失败]" if hard_geometry else ("[提示]" if args.figure_type == "axis" else "[参考]")
            report.append(f"{level} {path.name} 轴线候选角度偏差 {dev:.2f}° > {args.angle_threshold}°")
        else:
            report.append(f"[参考] {path.name} 轴线候选角度偏差 {dev:.2f}° ≤ {args.angle_threshold}°")

    ratio = edge_dark_ratio(gray, args.edge_band)
    if ratio > args.edge_density:
        level = "[失败]" if hard_geometry else "[提示]"
        report.append(f"{level} {path.name} 边缘带暗像素占比 {ratio:.1%} > {args.edge_density:.2%}（对照原卷核边界）")
    else:
        report.append(f"[参考] {path.name} 边缘暗像素占比 {ratio:.1%}")

    cut_sides = cut_suspicion(gray, args.edge_band)
    if cut_sides:
        report.append(f"[提示] {path.name} 内容顶到边缘疑似被切断: {'/'.join(cut_sides)}（对照原卷核边界）")

    if not args.no_ocr:
        words = cached_words(path, args.ocr_cache, args.ocr_profile)
        if words:
            report.append(f"[参考] {path.name} OCR 文字: {' | '.join(words[:12])}")
        else:
            report.append(f"[参考] {path.name} OCR 未识别出文字（人工确认标签是否齐全）")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="裁剪题图几何风险扫描（原图对照辅助）")
    ap.add_argument("input", nargs="+", help="图片路径或目录（可多个）")
    ap.add_argument("--angle-threshold", type=float, default=DEFAULT_ANGLE_THRESHOLD,
                    help=f"坐标轴偏离角度阈值（度，默认 {DEFAULT_ANGLE_THRESHOLD}）")
    ap.add_argument("--edge-band", type=int, default=EDGE_BAND_PX,
                    help=f"边缘切字检测带宽（像素，默认 {EDGE_BAND_PX}）")
    ap.add_argument("--edge-density", type=float, default=DEFAULT_EDGE_DENSITY,
                    help=f"边缘暗像素占比阈值（默认 {DEFAULT_EDGE_DENSITY:.3f}）")
    ap.add_argument("--figure-type", choices=["auto", "axis", "circuit", "photo", "blank"], default="auto",
                    help="图类型；只有 axis 在 --strict 下把几何风险升级为硬失败")
    ap.add_argument("--strict", action="store_true",
                    help="严格坐标图模式：需同时指定 --figure-type axis")
    ap.add_argument("--no-ocr", action="store_true", help="跳过 OCR 文字清单（只跑几何项）")
    ap.add_argument("--ocr-cache", type=Path, help="仅供本卷各次制卷复用的图内文字目录")
    args = ap.parse_args()
    args.ocr_profile = ocr_profile() if args.ocr_cache and not args.no_ocr else None

    images = []
    for one in args.input:
        for p in collect_images(one):
            # 排除非交付图：_vis（画框预览，红框线本身含暗像素）、_corrected（矫正图，整页边距会误报）、_cand（粗定位候选，未精调不参与判定）
            if p.stem.endswith(REVIEW_SUFFIXES):
                continue
            images.append(p)
    report = []
    failures = 0
    risks = 0
    for img_path in images:
        lines = check_one(img_path, args)
        report.extend(lines)
        failures += sum(1 for ln in lines if ln.startswith("[失败]"))
        risks += sum(1 for ln in lines if ln.startswith("[提示]"))

    for ln in report:
        print(ln)
    print(f"\n结果: 共检查 {len(images)} 张图，硬失败 {failures} 处，风险提示 {risks} 处。")
    if failures:
        print("严格坐标图模式存在硬失败，请重裁后再跑。")
    else:
        print("无硬失败；风险提示必须结合 review_crop 原图对照图逐项确认。")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
