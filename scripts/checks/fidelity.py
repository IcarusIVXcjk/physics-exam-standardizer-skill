"""按原始标注逐项核对可见文字、OMML、题图及其相对位置。"""
from hashlib import sha256
from pathlib import Path
import re

from docx import Document
from docx.oxml.ns import qn
from layout import annotation as notation, elements
from checks.regress_compare import _walk
from shared.paper_rules import UNIT_SYMBOLS


def unit_powers(formula):
    """单位的 ²、³ 与原生上标等价。仅对公式作比较，不改正文或变量下标。"""
    def canonical(match):
        if match[1] not in UNIT_SYMBOLS:
            return match[0]
        return match[1] + ("^2" if match[2] == "²" else "^3")
    return re.sub(r"([A-Za-zμΩ°]+)([²³])", canonical, formula)


def normalize(text):
    # 保留填空横线长度，忽略普通排版空格。
    text = re.sub(r"[ \t\r\n]+", "", text)
    if "²" in text or "³" in text:
        text = notation.FORMULA_RE.sub(lambda m: unit_powers(m[0]), text)
    text = re.sub(r"\^\(([−-]?\d+)\)", r"^\1", text)
    return re.sub(r"\^−(?=\d)", "^-", text)


def image_token(blob):
    return "<图" + sha256(blob).hexdigest() + ">"


def visible(node, doc):
    if node.tag == qn("w:t"):
        return node.text or ""
    if node.tag == qn("m:oMath"):
        out = []
        _walk(node, out)
        return "[[公式]]" + "".join(out) + "[[/公式]]"
    if node.tag == qn("a:blip"):
        return image_token(doc.part.related_parts[node.get(qn("r:embed"))].blob)
    if node.tag == qn("w:tbl"):
        rows = node.findall(qn("w:tr"))
        if len(rows) == 1:
            cells = rows[0].findall(qn("w:tc"))
            # 左文右图的逻辑阅读顺序为共用题图、选项或小问。
            if (len(cells) == 2 and cells[1].xpath(".//a:blip")
                    and not cells[1].xpath(".//w:t|.//m:oMath")
                    and not cells[0].xpath(".//a:blip")):
                return visible(cells[1], doc) + visible(cells[0], doc)
    return "".join(visible(child, doc) for child in node)


def source_text(annotation, figures, answers=None):
    parts = []
    current = None
    lines = Path(annotation).read_text(encoding="utf-8-sig").splitlines()
    in_body = notation.HEADER_END_MARK not in [s.strip() for s in lines]
    for raw in lines:
        line = raw.strip(" \t")
        if line == notation.HEADER_END_MARK:
            in_body = True
            continue
        if answers and in_body:
            match = notation.QUESTION_RE.match(line)
            if match or notation.SECTION_RE.match(line) or notation.VOLUME_RE.match(line):
                if current:
                    parts.append("【参考答案】" + answers[current])
                current = match[1] if match else None
        if not line.strip():
            continue
        image = notation.FIG_TAG_RE.match(line)
        table = notation.TABLE_TAG_RE.match(line)
        if image:
            parts.append(image_token((Path(figures) / Path(image[1]).name).read_bytes()))
        elif table:
            snippet = Document(Path(figures) / Path(table[1]).name)
            tbl = snippet.tables[0]._tbl
            elements.convert_table_cell_units(tbl)
            parts.append(visible(tbl, snippet))
        else:
            parts.append(line)
    if current:
        parts.append("【参考答案】" + answers[current])
    return "".join(parts)


def compare(expected, actual):
    a, b = normalize(expected), normalize(actual)
    if a == b:
        return
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    raise ValueError(f"题文、公式或题图位置不一致，第 {i+1} 字附近，"
                     f"标注 {a[max(0,i-14):i+36]!r}，成品 {b[max(0,i-14):i+36]!r}")


def verify(annotation, figures, file):
    expected = source_text(annotation, figures)
    if "[[待确认" in expected:
        raise ValueError("标注尚有待确认内容")
    doc = Document(file)
    compare(expected, visible(doc.element.body, doc))
