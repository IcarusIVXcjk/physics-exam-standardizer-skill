"""检查意外空页及与实际 DOCX、校样绑定的 WPS 页码。页尾自然留白不限。"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from docx import Document
from docx.oxml.ns import qn
import pymupdf as fitz
from shared.paper_rules import keep_questions_together
from layout.style import BODY_FONT, BODY_SIZE, HEADER_SIZE, PAGE, TYPE, MARGINS_MM


def check_print_layout(file):
    """只拦截可确定的版式偏差。印刷观感、浮动空间等留给校样复核。"""
    doc = Document(file)
    for sec in doc.sections:
        for key, expected in {"page_width": PAGE["width_mm"], "page_height": PAGE["height_mm"],
                              **{k + "_margin": v for k, v in MARGINS_MM.items()}}.items():
            value = getattr(sec, key)
            if value is None or abs(value.mm - expected) > .1:
                raise ValueError(f"{file.name} 纸张或页边距 {key} 应为 {expected} mm")
    width = PAGE["width_mm"] - MARGINS_MM["left"] - MARGINS_MM["right"]
    for i, table in enumerate(doc.tables, 1):
        if sum(c.width.mm for c in table.columns if c.width) > width + .5:
            raise ValueError(f"{file.name} 第 {i} 张表格列宽合计超过版心")
    for i, shape in enumerate(doc.inline_shapes, 1):
        if shape.width.mm > width + .5:
            raise ValueError(f"{file.name} 第 {i} 张图片宽度超过版心")
    for i, p in enumerate(doc.paragraphs, 1):
        if "ExamCard" in p._p.xpath("./w:bookmarkStart/@w:name"):
            break  # 卡面另有专用行距
        if not p.text.strip():
            continue
        spacing = p.paragraph_format.line_spacing
        if spacing is None or abs(spacing - TYPE["body_line_multiple"]) > .01:
            raise ValueError(f"{file.name} 第 {i} 段行距不符")
        for r in p.runs:
            if r.text.strip() and (r.font.name != BODY_FONT or not r.font.size
                                   or r.font.size.pt not in {HEADER_SIZE, BODY_SIZE, TYPE["section_pt"]}):
                raise ValueError(f"{file.name} 第 {i} 段字体或字号不符")
    # WPS 实测位置比推算行高可靠。矢量图、裁切图及非等像素比例只提示。
    notes = []
    with fitz.open(file.with_suffix(".pdf")) as pdf:
        for page in pdf:
            for im in page.get_image_info():
                box = fitz.Rect(im["bbox"])
                if box.x0 < MARGINS_MM["left"] * 72 / 25.4 - 2 or box.x1 > page.rect.width - MARGINS_MM["right"] * 72 / 25.4 + 2:
                    notes.append(f"第 {page.number+1} 页图片可能超出版心")
                if box.height and im["width"] and abs(box.width*im["height"]/(box.height*im["width"]) - 1) > .03:
                    notes.append(f"第 {page.number+1} 页图片比例需核对")
    return list(dict.fromkeys(notes))


def digest(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def marks(doc):
    return [n for b in doc.element.body.iter(qn("w:bookmarkStart"))
            if re.fullmatch(r"Exam(Q\d+|Card|Space\d+)", n := b.get(qn("w:name"), ""))]


def check(pdf, docx=None, proof=None):
    with fitz.open(pdf) as rendered:
        count = len(rendered)
        if not count:
            raise ValueError("无有效页")
        for page in rendered:
            if not (page.get_text().strip() or page.get_image_info() or page.get_drawings()):
                raise ValueError(f"发现空白页 {page.number+1}")
    if docx is None or proof is None:
        if docx or proof:
            raise ValueError("需同时给出 DOCX 与 WPS 页码记录")
        print(f"[仅查空页] 校样 {count} 页，无空白页。未验整题同页，不能作为总验收。")
        return
    if not Path(proof).is_file():
        raise ValueError("缺少 WPS 页码记录，请先运行 plan_pagination。仅查空页可单独运行 check_pagination。")
    data = json.loads(Path(proof).read_text("utf8"))
    if data["docx"] != digest(docx) or data["pdf"] != digest(pdf):
        raise ValueError("校样、DOCX 或页码记录已经变动")
    pages = data["pages"]
    doc = Document(docx)
    expected = marks(doc)
    keep_whole = keep_questions_together(doc)
    if not keep_whole and "ExamCard" in expected:
        raise ValueError("教师卷不能含学生答题卡")
    if not expected or len(expected) != len(pages) or set(expected) != set(pages):
        raise ValueError("题目书签与实测页码缺失或重复")
    prev = 0
    for key in expected:
        a, b = pages[key]
        if not 1 <= a <= b <= count or a < prev:
            raise ValueError(f"{key} 实际第 {a}–{b} 页，页码越界或页序异常")
        if a != b and (keep_whole or not key.startswith("ExamQ")):
            raise ValueError(f"{key} 实际第 {a}–{b} 页，跨页或页序异常")
        if key == "ExamCard" and a <= prev:
            raise ValueError("学生答题卡未另起一页")
        prev = b
    label = "整题同页" if keep_whole else "按题序自然分页"
    print(f"WPS 共 {count} 页，{sum(k.startswith('ExamQ') for k in pages)} 题{label}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("--docx")
    parser.add_argument("--proof")
    try:
        check(**vars(parser.parse_args()))
    except Exception as exc:
        raise SystemExit(f"[失败] {exc}")
