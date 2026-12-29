"""按题图目录核对内嵌图片。传入 --annotation 时再核对正文顺序及图片出现位置。"""
import sys
import os
import zipfile
import hashlib
import argparse
from collections import Counter

from shared.image_common import IMAGE_EXTS


def md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def hash_multisets_match(first: dict, second: dict) -> bool:
    """比较哈希多重集合，防止重复图片数量不同却因 set 去重而误判通过。"""
    return Counter(first.values()) == Counter(second.values())


def collect_docx_images(docx_path: str) -> dict:
    """返回 {docx内media文件名: md5}，按编号排序。"""
    images = {}
    with zipfile.ZipFile(docx_path, "r") as z:
        media = [n for n in z.namelist()
                 if n.startswith("word/media/") and n.lower().endswith(tuple(IMAGE_EXTS))]
        media.sort(key=lambda n: (len(n), n))
        for m in media:
            images[os.path.basename(m)] = md5_bytes(z.read(m))
    return images


def collect_source_images(src_dir: str) -> dict:
    """返回 {原始图文件名: md5}。排除裁剪可视化预览图(_vis)与漏检候选图(_cand)。"""
    from checks.check_crop_manifest import final_figures
    from pathlib import Path
    return {p.name: md5_bytes(p.read_bytes()) for p in final_figures(Path(src_dir))}


def main() -> int:
    ap = argparse.ArgumentParser(description="docx 内嵌图片与原始图目录 MD5 双向比对")
    ap.add_argument("docx", help="待校验 docx 路径")
    ap.add_argument("src_dir", help="最终题图目录（排除 _vis 预览图与 _cand 候选图）")
    ap.add_argument("--annotation", help="从标注核对全文与实际引用的图片位置")
    a = ap.parse_args()

    if not os.path.isfile(a.docx):
        print("docx 不存在:", a.docx)
        return 1
    if not os.path.isdir(a.src_dir):
        print("原始图目录不存在:", a.src_dir)
        return 1

    docx_imgs = collect_docx_images(a.docx)
    src_imgs = collect_source_images(a.src_dir)

    print("docx 内嵌图片数:", len(docx_imgs))
    print("题图目录图片数:", len(src_imgs))

    src_md5_set = set(src_imgs.values())
    docx_md5_set = set(docx_imgs.values())

    ok = True
    if a.annotation:
        from checks import fidelity
        try:
            fidelity.verify(a.annotation, a.src_dir, a.docx)
        except Exception as exc:
            print(f"[失败] {exc}")
            return 1
        # DOCX 对字节相同的媒体只存一份，出现次数已在正文中逐次比对。
        from pathlib import Path
        from layout import annotation as notation
        names = {Path(m[1]).name for line in Path(a.annotation).read_text("utf-8-sig").splitlines()
                 if (m := notation.FIG_TAG_RE.match(line.strip()))}
        if names != set(src_imgs) or src_md5_set != docx_md5_set:
            print("[失败] 题图目录、标注或文档媒体不一致", names ^ set(src_imgs))
            return 1
        print("全文、公式及题图位置一致")
        return 0

    print("未指定 --annotation，仅比较媒体文件，不核对图文位置。")
    # 1. 数量与重复次数都一致（纯 set 会漏掉 A,A,B vs A,B,B）
    if len(docx_imgs) != len(src_imgs) or not hash_multisets_match(docx_imgs, src_imgs):
        print("[失败] 图片数量或重复图片配比不一致")
        ok = False

    # 2. 每张原始图必须能在 docx 里找到
    print("\n--- 题图目录 -> docx 匹配情况 ---")
    for name, h in src_imgs.items():
        found = h in docx_md5_set
        print(f"{'[OK] ' if found else '[缺失] '}{name}")
        if not found:
            ok = False

    # 3. docx 里每张图必须来自原始图（否则是旧图/污染图）
    print("\n--- docx 内嵌图 -> 原始图 来源情况 ---")
    for name, h in docx_imgs.items():
        from_orig = h in src_md5_set
        print(f"{'[OK] ' if from_orig else '[非原始图!] '}{name}")
        if not from_orig:
            ok = False

    print("\n结果:", "docx 内嵌图片与题图目录一致" if ok else "存在不匹配，禁止交付")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
