#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
image_common.py —— 物理试卷标准化 图像相关公共常量与收集逻辑。

供 crop_figures.py 与 locate_figures.py 等脚本共用。
"""
import hashlib
import json
from pathlib import Path
import sys
import re

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
PAGE_MANIFEST = "scan_manifest.json"


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def page_inputs(input_path):
    """识别已制备的坐标基准。校验目录时也检查是否缺页、混入额外图像。"""
    images = collect_images(input_path)
    manifest = images[0].parent / PAGE_MANIFEST
    if not manifest.exists():
        return images, False
    data = json.loads(manifest.read_text(encoding="utf-8"))
    pages = data["pages"]
    expected = {page["file"]: page["sha256"] for page in pages}
    if data["format"] != "exam-pages-v1" or len(expected) != len(pages):
        raise ValueError(f"页面清单格式错误或存在重复页名：{manifest}")
    if Path(input_path).is_dir() and [p.name for p in images] != list(expected):
        raise ValueError(f"页面数量或顺序与清单不符：{manifest}")
    for image in images:
        if expected.get(image.name) != file_sha256(image):
            raise ValueError(f"页面与制备记录不符，请从原件重新制备：{image}")
    return images, True


def collect_images(input_path: str, *, allow_empty=False):
    """收集待处理图片路径：单文件返回 [路径]；目录返回排序后的图片列表；非法路径/非图片退出。"""
    p = Path(input_path)
    if p.is_file():
        if p.suffix.lower() not in IMAGE_EXTS:
            print(f"[错误] 输入不是支持的图片文件: {input_path}（支持 {sorted(IMAGE_EXTS)}）",
                  file=sys.stderr)
            sys.exit(1)
        return [p]
    if p.is_dir():
        files = sorted((f for f in p.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXTS),
                       key=lambda f: [int(c) if c.isdigit() else c for c in re.split(r"(\d+)", f.name.casefold())])
        if not files and not allow_empty:
            print(f"[错误] 目录 {p} 下没有找到图片文件", file=sys.stderr)
            sys.exit(1)
        return files
    print(f"[错误] 输入路径不存在: {input_path}", file=sys.stderr)
    sys.exit(1)
