"""按卷面顺序比对标注与原生 OMML。带表格时须指定 --figures。"""
import argparse
import re
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from checks.fidelity import normalize, source_text, unit_powers, visible
from layout.annotation import FORMULA_RE
from checks.regress_compare import _walk


def main():
    parser = argparse.ArgumentParser(description="按卷面实际顺序及上下文核对原生公式")
    parser.add_argument("ann", type=Path)
    parser.add_argument("docx", type=Path)
    parser.add_argument("--figures", type=Path, help="含题图和表格片段的目录")
    args = parser.parse_args()
    doc = Document(args.docx)
    if args.figures:
        source = source_text(args.ann, args.figures)
    else:
        raw = args.ann.read_text("utf-8-sig")
        if "[[表格]]" in raw:
            raise SystemExit("[失败] 表格可能含有公式，请指定 --figures 表格片段目录")
        source = re.sub(r"\[\[题图\]\].*?\[\[/题图\]\]", "", raw.replace("[[卷头结束]]", ""))
    expected = [normalize(unit_powers(m[1])) for m in FORMULA_RE.finditer(source)]
    actual = []
    for element in doc.element.body.iter(qn("m:oMath")):
        parts = []
        _walk(element, parts)
        actual.append(normalize(unit_powers("".join(parts))))
    print(f"原生公式总数，标注 {len(expected)}，成品 {len(actual)}")
    if actual != expected:
        from itertools import zip_longest
        for i, (a, b) in enumerate(zip_longest(expected, actual), 1):
            if a != b:
                print(f"[不一致] 卷内第 {i} 个公式，标注 {a!r}，成品 {b!r}")
        return 1
    text = visible(doc.element.body, doc)
    if not args.figures:
        text = re.sub(r"<图[0-9a-f]{64}>", "", text)
    def locations(content):
        # 同一个公式随选项交换位置时，单比序列不足以发现归属变化。
        stream = normalize(content)
        return [(m.start(), stream[max(0, m.start()-16):m.start()]) for m in FORMULA_RE.finditer(stream)]
    if locations(text) != locations(source):
        print("[不一致] 公式在题文中的位置变化，请核查选项和小问")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
