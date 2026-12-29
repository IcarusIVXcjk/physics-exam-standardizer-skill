#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
crop_zoom.py —— 疑点区域切图放大 / 候选框精调工具（OCR 核对 / 形近字母 / 公式区细节 / 漏检补裁用）

用途：AI 回看图核对 OCR 疑点、形近字母、公式区细节，或把 locate_figures 的粗定位
      候选框精调成精确题图时，把原图指定区域切成小图并可放大——禁止每次临时写一次性脚本。

两种起点（二选一）：
    A. 直接给精确坐标：   --box x1,y1,x2,y2
    B. 从候选框出发精调： --from-cand <候选图名> --report <locate_report.json> --adjust dx1,dy1,dx2,dy2
       --adjust 四边微调像素（正=外扩、负=内收），如 --adjust 0,30,0,50 = 上边不动、下边外扩30、左边不动、右边外扩50；
       不给 --adjust 则原样裁候选框。"粗定位→精调"焊成一条命令，禁止再裸写 crop_manual 脚本。

用法：
    ./scripts/run.ps1 crop_zoom <图片> --box x1,y1,x2,y2 [--scale 4] [--out 目录] [--name 名字]
    ./scripts/run.ps1 crop_zoom <矫正图> --from-cand page_cand01.png --report locate_report.json --adjust 0,30,0,50 --out 目录
    ./scripts/run.ps1 crop_zoom <矫正图> --from-cand page_cand01.png --report locate_report.json --scale 2 --out 目录

参数：
    --box        裁剪区域（像素坐标，4 个数逗号分隔：x1,y1,x2,y2；与 --from-cand 二选一）
    --from-cand  候选图文件名（如 page_cand01.png），从 --report 的 locate_report.json 取 candidate_box 作起始框
    --report     locate_figures 输出的 locate_report.json 路径（配合 --from-cand 使用）
    --adjust     四边微调像素 dx1,dy1,dx2,dy2（正=外扩、负=内收；默认 0）。
                 左/上边外扩会减小 x1/y1，右/下边外扩会增大 x2/y2。
                 注意：微调含负数用等号形式，如 --adjust=-20,0,0,50
    --scale      放大倍率（默认 1 = 只切不放大；核对细节建议 4/6/8，局部再放大到 10/20）
    --out        输出目录（默认 ./verify）
    --name       输出文件名（默认 <原图名>_<x1>_<y1>_<x2>_<y2>_<scale>x.png；
                 不带 .png 扩展名时自动补上）

说明：
    - 坐标以原图实际像素为准（Read 图片时注意显示尺寸，不确定先切大区域再逐级放大）
    - 坐标越界自动夹取到图像范围内；框选为空或颠倒时报错
    - 同一区域多倍率核对：改 --scale 重跑即可，不必换脚本
    - --from-cand 的坐标基准与 locate_figures 输入图一致（都是矫正图），禁止拿未矫正原图混用
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image


def parse_args():
    ap = argparse.ArgumentParser(description="疑点区域切图放大 / 候选框精调工具")
    ap.add_argument("input", help="图片路径")
    ap.add_argument("--box", default=None, help="裁剪区域 x1,y1,x2,y2（像素坐标，与 --from-cand 二选一）")
    ap.add_argument("--from-cand", default=None,
                    help="候选图文件名（如 page_cand01.png），从 --report 取 candidate_box 作起始框")
    ap.add_argument("--report", default=None, help="locate_figures 输出的 locate_report.json 路径（配合 --from-cand）")
    ap.add_argument("--adjust", default=None,
                    help="四边微调像素 dx1,dy1,dx2,dy2（正=外扩、负=内收；默认 0）")
    ap.add_argument("--scale", type=int, default=1, help="放大倍率（默认 1 = 只切不放大）")
    ap.add_argument("--out", default="./verify", help="输出目录（默认 ./verify）")
    ap.add_argument("--name", default=None, help="输出文件名（默认按区域与倍率自动生成）")
    return ap.parse_args()


def resolve_box(box_str: str, w: int, h: int) -> tuple:
    """解析坐标字符串并夹取到图像范围内，返回 (x1, y1, x2, y2)。"""
    parts = [int(v) for v in box_str.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--box 需要 4 个坐标值，收到 {len(parts)} 个: {box_str}")
    x1, y1, x2, y2 = parts
    x1 = max(0, min(x1, w))
    y1 = max(0, min(y1, h))
    x2 = max(0, min(x2, w))
    y2 = max(0, min(y2, h))
    if x2 <= x1 or y2 <= y1:
        raise ValueError(f"裁剪区域为空或坐标颠倒: {x1},{y1},{x2},{y2}（图像 {w}x{h}）")
    return x1, y1, x2, y2


def apply_adjust(box, adjust_str):
    """四边微调：正=外扩、负=内收。返回新框 [x1, y1, x2, y2]。"""
    if not adjust_str:
        return box
    parts = [int(v) for v in adjust_str.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--adjust 需要 4 个值 dx1,dy1,dx2,dy2（正=外扩、负=内收），收到 {len(parts)} 个: {adjust_str}")
    dx1, dy1, dx2, dy2 = parts
    return [box[0] - dx1, box[1] - dy1, box[2] + dx2, box[3] + dy2]


def load_cand_box(report_path, cand_name):
    """从 locate_report.json 按候选图文件名取 candidate_box（像素坐标）。"""
    with open(report_path, encoding="utf-8") as f:
        report = json.load(f)
    for item in report:
        if Path(item["output"]).name == cand_name:
            return list(item["candidate_box"])
    raise ValueError(f"在 {report_path} 中找不到候选图 {cand_name}（报告共 {len(report)} 条）")


def crop_and_scale(img: Image.Image, box: tuple, scale: int) -> Image.Image:
    """按区域裁剪并按倍率放大（LANCZOS 保持清晰）。"""
    crop = img.crop(box)
    if scale > 1:
        crop = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    return crop


def main() -> int:
    args = parse_args()
    if bool(args.box) == bool(args.from_cand):
        print("[错误] --box 与 --from-cand 必须且只能给一个", file=sys.stderr)
        return 1
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.scale < 1:
        print("[错误] --scale 必须是 ≥1 的整数", file=sys.stderr)
        return 1

    try:
        img = Image.open(args.input)
        if args.from_cand:
            if not args.report:
                print("[错误] 使用 --from-cand 必须同时给 --report（locate_report.json 路径）",
                      file=sys.stderr)
                return 1
            box = load_cand_box(args.report, args.from_cand)
        else:
            box = [int(v) for v in args.box.split(",")]
        box = apply_adjust(box, args.adjust)
        box = resolve_box(",".join(str(v) for v in box), img.width, img.height)
        out = crop_and_scale(img, box, args.scale)
    except Exception as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1

    stem = Path(args.input).stem
    name = args.name
    # --name 不带扩展名自动补 .png（AI 手滑漏写扩展名会保存成无后缀文件，历史踩坑）
    if name and not name.lower().endswith(".png"):
        name += ".png"
    name = name or f"{stem}_{box[0]}_{box[1]}_{box[2]}_{box[3]}_{args.scale}x.png"
    out_path = out_dir / name
    out.save(out_path)
    print(f"  切图 -> {out_path}  (区域={box} 倍率={args.scale}x 尺寸={out.size[0]}x{out.size[1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
