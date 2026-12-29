"""把教师用的〔答图题号-序号〕与答案图目录逐一配对。"""
from pathlib import Path
import re

from PIL import Image

from shared.image_common import IMAGE_EXTS
from shared.markers import ANSWER_IMAGE


def collect(answers, folder: Path):
    """目录独立于题图和卡面。无图的旧作业无需创建目录。"""
    required = set()
    for no, text in answers.items():
        for ref in ANSWER_IMAGE.finditer(text):
            if ref[1] != no:
                raise ValueError(f"第 {no} 题不能引用其他题的答图 {ref[0]}")
            if ref[0] in required:
                raise ValueError(f"第 {no} 题重复引用 {ref[0]}，多图请分别编号")
            required.add(ref[0])

    images = {}
    if folder.exists():
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError(f"请检查答案图目录 {folder}")
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in IMAGE_EXTS:
                continue
            match = re.fullmatch(r"q([1-9][0-9]*)-([1-9][0-9]*)", path.stem)
            if (not match or not path.is_file() or path.is_symlink()
                    or path.suffix.lower() not in (".png", ".jpg", ".jpeg")):
                raise ValueError(f"无效答案图 {path.name}，请按 q题号-序号.png、.jpg 或 .jpeg 命名")
            key = f"〔答图{match[1]}-{match[2]}〕"
            if key in images:
                raise ValueError(f"同一答图编号有多个文件 {key}")
            if key not in required:
                raise ValueError(f"未引用的答案图 {path.name}，请核对 {key}")
            try:
                with Image.open(path, formats=("PNG", "JPEG")) as image:
                    image.load()
            except OSError as exc:
                raise ValueError(f"{key} 无法读取答案图 {path.name}") from exc
            images[key] = path
    if missing := required - images.keys():
        raise ValueError(f"缺少答案图 {'、'.join(sorted(missing))}，请核对 {folder}")
    return images
