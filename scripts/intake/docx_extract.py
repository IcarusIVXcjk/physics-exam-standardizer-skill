"""按正文顺序提取 DOCX 阅读稿和题图。浮动图按锚点登记，显示位置以原卷为准。"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from checks.regress_compare import _walk
from shared.image_common import IMAGE_EXTS, file_sha256


def extract(source, out):
    if out.exists() and any(out.iterdir()):
        raise ValueError("请使用空的取材目录")
    doc = Document(source)
    folder = out / "题图"
    folder.mkdir(parents=True, exist_ok=True)
    refs, notes, text = [], [], []
    vml = "{urn:schemas-microsoft-com:vml}imagedata"
    for index, p in enumerate(doc.element.body.iter(qn("w:p")), 1):
        parts = []
        for node in p.iter():
            if node.tag == qn("w:t"):
                parts.append(node.text or "")
            elif node.tag == qn("m:oMath"):
                tokens = []
                _walk(node, tokens)
                parts.append("[[公式]]" + "".join(tokens) + "[[/公式]]")
            elif node.tag in (qn("a:blip"), vml):
                rid = node.get(qn("r:embed")) or node.get(qn("r:id"))
                part = doc.part.related_parts.get(rid)
                if part is None or Path(part.partname).suffix.lower() not in IMAGE_EXTS:
                    notes.append(f"段 {index} 有链接图或非位图，请回看校样")
                    continue
                name = Path(part.partname).name
                (folder / name).write_bytes(part.blob)
                refs.append({"paragraph": index, "file": name, "sha256": sha256(part.blob).hexdigest(),
                             "floating": next(node.iterancestors(qn("wp:anchor")), None) is not None})
                parts.append(f"[[题图]]{name}[[/题图]]")
            elif node.tag == qn("w:object"):
                notes.append(f"段 {index} 有嵌入对象，请核实公式或图形")
        tag = "表格" if p.xpath("ancestor::w:tc") else "正文"
        text.append(f"{index} {tag} " + "".join(parts))
    report = {"source_sha256": file_sha256(source), "images": refs, "review": notes}
    (out / "原卷清单.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    (out / "阅读稿.txt").write_text("\n".join(text), "utf8")
    return report


def compare_inventory(manifest, annotation, figures):
    """按出现次数提示差异。拆图、重绘、去校徽等可能合理，留待原卷对照。"""
    from layout.annotation import FIG_TAG_RE
    data = json.loads(manifest.read_text("utf-8-sig"))
    used = Counter(figures[Path(m[1]).name] for line in annotation.read_text("utf-8-sig").splitlines()
                   if (m := FIG_TAG_RE.match(line.strip())))
    notes = list(data["review"])
    for item in data["images"]:
        if used[item["sha256"]]:
            used[item["sha256"]] -= 1
        else:
            notes.append(f"原卷段 {item['paragraph']} 的 {item['file']} 未原样引用，请核对是否漏图或改图")
    if sum(used.values()):
        notes.append(f"题面有 {sum(used.values())} 处新增或改动的图，请对照原件")
    return notes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = extract(args.source, args.out)
    print(f"原卷共 {len(report['images'])} 处图片引用。请核对阅读稿、图片和原卷清单。")
    for note in report["review"]:
        print("[复核]", note)
