#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成题图原图框选/清理对照证据，并登记、批准题图来源清单。

先不带 --approve 运行并 Read 两张核对图；确认完整印刷元素均保留后，
用完全相同的参数追加 --approve。批准后源图或成品变化会使 manifest 校验失败。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from intake.crop_zoom import resolve_box

BOX_COLOR = (220, 30, 30)
HEADER_HEIGHT = 28
PANEL_PAD = 10
MANIFEST_VERSION = 1


def sha256(path) -> str:
    """流式计算文件哈希，避免大扫描页一次性读入内存。"""
    digest = hashlib.sha256()
    with open(path, "rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def absolute(path) -> str:
    return str(Path(path).expanduser().resolve())


def load_manifest(path: Path) -> dict:
    if not path.exists():
        return {"version": MANIFEST_VERSION, "figures": {}}
    with open(path, encoding="utf-8") as file_obj:
        data = json.load(file_obj)
    if data.get("version") != MANIFEST_VERSION or not isinstance(data.get("figures"), dict):
        raise ValueError(f"不支持的 manifest 格式: {path}")
    return data


def save_manifest(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as file_obj:
        json.dump(data, file_obj, ensure_ascii=False, indent=2)
        file_obj.write("\n")


def make_overlay(source: Image.Image, box, name: str, out_path: Path) -> None:
    """整页叠加框用于检查框外是否还有所属元素，防止只看框内自证。"""
    overlay = source.convert("RGB").copy()
    draw = ImageDraw.Draw(overlay)
    line_width = max(2, round(max(source.size) / 1000))
    draw.rectangle(box, outline=BOX_COLOR, width=line_width)
    draw.text((box[0], max(0, box[1] - 18)), name, fill=BOX_COLOR)
    overlay.save(out_path)


def make_compare(source: Image.Image, crop: Image.Image, box, out_path: Path) -> None:
    """并列周边上下文、原区域与清理图，既能核框内元素也能看框外断线。"""
    margin_x = max(20, round((box[2] - box[0]) * 0.2))
    margin_y = max(20, round((box[3] - box[1]) * 0.2))
    context_box = (max(0, box[0] - margin_x), max(0, box[1] - margin_y),
                   min(source.width, box[2] + margin_x), min(source.height, box[3] + margin_y))
    context = source.crop(context_box).convert("RGB")
    context_draw = ImageDraw.Draw(context)
    relative_box = (box[0] - context_box[0], box[1] - context_box[1],
                    box[2] - context_box[0], box[3] - context_box[1])
    context_draw.rectangle(relative_box, outline=BOX_COLOR, width=2)
    original = source.crop(box).convert("RGB")
    cleaned = crop.convert("RGB")
    panels = [context, original, cleaned]
    labels = ["CONTEXT", "SOURCE", "CLEANED"]
    width = sum(panel.width for panel in panels) + PANEL_PAD * (len(panels) + 1)
    height = max(panel.height for panel in panels) + HEADER_HEIGHT + PANEL_PAD * 2
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    x_offset = PANEL_PAD
    for label, panel in zip(labels, panels):
        draw.text((x_offset, 8), label, fill="black")
        canvas.paste(panel, (x_offset, HEADER_HEIGHT))
        x_offset += panel.width + PANEL_PAD
    canvas.save(out_path)


def matching_approved_entry(entry, source_hash, crop_hash, box) -> bool:
    return (entry.get("source_sha256") == source_hash
            and entry.get("crop_sha256") == crop_hash
            and entry.get("box") == list(box)
            and Path(entry.get("overlay", "")).is_file()
            and Path(entry.get("compare", "")).is_file())


def approve_review(manifest_path: Path, name: str, source_hash: str,
                   crop_hash: str, box) -> None:
    data = load_manifest(manifest_path)
    entry = data["figures"].get(name)
    if not entry or not matching_approved_entry(entry, source_hash, crop_hash, box):
        raise ValueError("没有与当前源图、坐标、成品及核对证据完全匹配的待批准记录")
    entry["approved"] = True
    entry["approved_crop_sha256"] = crop_hash
    save_manifest(manifest_path, data)
    print(f"[已批准] {name}；后续改图必须重新生成对照并批准")


def create_review(args, box) -> None:
    source_path = Path(args.source).resolve()
    crop_path = Path(args.crop).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(args.name).stem
    overlay_path = out_dir / f"{stem}_overlay.png"
    compare_path = out_dir / f"{stem}_compare.png"
    with Image.open(source_path) as source, Image.open(crop_path) as crop:
        make_overlay(source, box, args.name, overlay_path)
        make_compare(source, crop, box, compare_path)

    manifest_path = Path(args.manifest).resolve()
    data = load_manifest(manifest_path)
    original_path = absolute(args.original) if args.original else ""
    data["figures"][args.name] = {
        "question": args.question,
        "figure_type": args.figure_type,
        "source": str(source_path),
        "source_sha256": sha256(source_path),
        "original": original_path,
        "original_sha256": sha256(original_path) if original_path else "",
        "box": list(box),
        "crop": str(crop_path),
        "crop_sha256": sha256(crop_path),
        "overlay": str(overlay_path),
        "compare": str(compare_path),
        "approved": False,
        "approved_crop_sha256": "",
    }
    save_manifest(manifest_path, data)
    print(f"[待核对] {args.name}\n  叠加图: {overlay_path}\n  对照图: {compare_path}")
    print("Read 两张核对图并确认后，用相同参数追加 --approve")


def parse_args():
    parser = argparse.ArgumentParser(description="题图原图对照证据与来源清单")
    parser.add_argument("source", help="裁剪所用的矫正图")
    parser.add_argument("--box", required=True, help="裁剪框 x1,y1,x2,y2")
    parser.add_argument("--crop", required=True, help="最终清理后的题图")
    parser.add_argument("--out", default="./crop_review", help="核对图输出目录")
    parser.add_argument("--manifest", required=True, help="figures_manifest.json 路径")
    parser.add_argument("--name", required=True, help="题图唯一名，如 fig05.png")
    parser.add_argument("--question", default="", help="所属题号（可选）")
    parser.add_argument("--figure-type", choices=["auto", "axis", "circuit", "photo", "blank"], default="auto")
    parser.add_argument("--original", help="用户原始扫描页（可选，用于额外登记来源哈希）")
    parser.add_argument("--approve", action="store_true", help="核对证据后批准当前记录")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with Image.open(args.source) as source:
            box = resolve_box(args.box, source.width, source.height)
        if args.approve:
            approve_review(Path(args.manifest).resolve(), args.name,
                           sha256(args.source), sha256(args.crop), box)
        else:
            create_review(args, box)
    except Exception as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
