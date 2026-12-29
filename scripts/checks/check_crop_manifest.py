#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""硬校验题图来源清单：漏登记、未批准、批准后改图、来源变化均禁止交付。"""
import argparse
import sys
from pathlib import Path

from shared.image_common import collect_images
from intake.review_crop import load_manifest, sha256

REVIEW_SUFFIXES = ("_vis", "_corrected", "_cand", "_overlay", "_compare")


def final_figures(figures_dir: Path):
    return [path for path in collect_images(str(figures_dir), allow_empty=True)
            if not path.stem.endswith(REVIEW_SUFFIXES)]


def verify_manifest(figures_dir: Path, manifest_path: Path) -> list:
    errors = []
    data = load_manifest(manifest_path)
    entries = data["figures"]
    images = final_figures(figures_dir)
    for image in images:
        entry = entries.get(image.name)
        if not entry:
            errors.append(f"{image.name} 未登记来源与核对证据")
            continue
        if not entry.get("approved"):
            errors.append(f"{image.name} 尚未批准原图对照")
        if sha256(image) != entry.get("approved_crop_sha256"):
            errors.append(f"{image.name} 批准后已变化，必须重新核对")
        source = entry.get("source", "")
        if not source or not Path(source).is_file() or sha256(source) != entry.get("source_sha256"):
            errors.append(f"{image.name} 裁剪来源缺失或已变化")
        for evidence_key in ("overlay", "compare"):
            if not Path(entry.get(evidence_key, "")).is_file():
                errors.append(f"{image.name} 缺少 {evidence_key} 核对图")
        original = entry.get("original", "")
        if original and (not Path(original).is_file() or sha256(original) != entry.get("original_sha256")):
            errors.append(f"{image.name} 原始扫描页缺失或已变化")
    known_names = {image.name for image in images}
    for name in sorted(set(entries) - known_names):
        errors.append(f"manifest 含已不在交付目录的旧记录: {name}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="题图来源与人工对照批准硬校验")
    parser.add_argument("figures_dir")
    parser.add_argument("manifest")
    args = parser.parse_args()
    try:
        errors = verify_manifest(Path(args.figures_dir), Path(args.manifest))
    except Exception as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
    for error in errors:
        print(f"[失败] {error}")
    if errors:
        print(f"结果: {len(errors)} 处来源/批准问题，禁止交付")
        return 1
    count = len(final_figures(Path(args.figures_dir)))
    print(f"结果: {count} 张题图均已登记来源、保留对照证据并批准")
    return 0


if __name__ == "__main__":
    sys.exit(main())
