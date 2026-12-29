#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
unify_fonts.py —— 字符统一脚本（生成 DOCX 后、WPS 实测前执行）

把 docx 三层文本统一成固定字体字号（gen_docx 写完后兜底统一）：
  1) 总体标题（卷头/章节名）  ：字号 > 正文号 → title 规格（默认 宋体 16pt 加粗）
  2) 题目总号（一、/二、/17.（12分）类）→ heading 规格（默认 宋体 10.5pt 加粗）
  3) 具体内容（题干/选项/小问）→ body 规格（默认 宋体 10.5pt，保留原加粗属性）
纯规则识别、零 AI；OMML 公式不在段落 w:r 中，天然不受影响。
识别规则：
  标题 = 段内最大 run 字号 > body_size
  题号 = 一、/二、…分节行；或 数字.（N分）开头且整段只有题号（独立题号行）——均含加粗 run
  内容 = 其余段落（题号并入内容段的走 body、run 级加粗保留；正文 + 表格全部遍历）

用法:
    ./scripts/run.ps1 unify_fonts <docx路径> [--title-size 16] [--no-title-bold]
           [--heading-size 10.5] [--no-heading-bold] [--body-size 10.5]

退出码:
    0 = 完成（输出归层报告，逐层抽查）
"""
import argparse
import re
import sys
from pathlib import Path

import docx
from docx.shared import Pt
from layout.style import BODY_FONT, BODY_SIZE, HEADER_SIZE, TYPE

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# 题目总号开头：中文数字分类（一、二、…）或 数字大题号（17.（12分））
HEADING_CN = re.compile(r"^[一二三四五六七八九十百]+[、．.]")
HEADING_NUM = re.compile(r"^\d{1,2}\.\s*（\d+\s*分）")


def set_run_font(r, font_name, size_pt, bold):
    """统一单个 run 的字体：latin/hAnsi + eastAsia + 字号 + 加粗。"""
    r.font.name = font_name
    rPr = r._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(W + "eastAsia", font_name)
    r.font.size = Pt(size_pt)
    if bold is not None:
        r.font.bold = bold


def classify(text: str, runs, body_size: float) -> str:
    """返回段落层级：title / heading / body。

    题号归层要点：大题题号已并入内容行（"17.（12分）（1）…"/"13.（13分）题干…"），
    若仅按行首正则匹配会把整行当题目总号糊全段加粗——数字题号必须**去掉题号前缀后
    无实质内容**（独立题号行"17.（12分）"）才归 heading；并入内容段的走 body
    （run 级加粗由 gen_docx 题号 run 保留，题干文字不被整段刷粗）。
    中文分节"一、"整行是标题语义，不受此限。
    """
    sizes = [r.font.size.pt if r.font.size else None for r in runs]
    max_size = max((s for s in sizes if s), default=0.0)
    if HEADING_CN.match(text):
        return "heading"
    if max_size > body_size:
        return "title"
    has_bold = any(r.font.bold for r in runs)
    if not has_bold:
        return "body"
    if HEADING_NUM.match(text) \
            and not HEADING_NUM.sub("", text).strip():
        return "heading"                        # 独立题号行：整段只有题号 → 题目总号
    return "body"                               # 题号+内容同段 → body（run 级加粗保留）


def process_paragraph(p, body_size: float, spec: dict, line_multiple: float) -> str:
    text = p.text.strip()
    if not text or not p.runs:
        return None
    layer = classify(text, p.runs, body_size)
    # 行距显式固化（三层统一），防默认样式漂移；段前段后保留现状不动
    p.paragraph_format.line_spacing = line_multiple
    for r in p.runs:
        if not r.text:
            continue
        set_run_font(r, spec[layer]["font"], spec[layer]["size"],
                     spec[layer].get("bold"))
    return layer


def main() -> int:
    ap = argparse.ArgumentParser(description="字符统一：三层字体字号兜底统一（零 AI）")
    ap.add_argument("docx", help="待统一 docx 路径")
    ap.add_argument("--title-font", default=BODY_FONT)
    ap.add_argument("--title-size", type=float, default=HEADER_SIZE)
    ap.add_argument("--no-title-bold", action="store_true", help="标题不加粗")
    ap.add_argument("--heading-font", default=BODY_FONT)
    ap.add_argument("--heading-size", type=float, default=TYPE["section_pt"])
    ap.add_argument("--no-heading-bold", action="store_true", help="题目总号不加粗")
    ap.add_argument("--body-font", default=BODY_FONT)
    ap.add_argument("--body-size", type=float, default=BODY_SIZE)
    ap.add_argument("--line-multiple", type=float, default=TYPE["body_line_multiple"],
                    help="行距倍数（三层统一显式固化，默认 %(default)s 倍）")
    args = ap.parse_args()

    spec = {
        "title": {"font": args.title_font, "size": args.title_size,
                  "bold": TYPE["title_bold"] and not args.no_title_bold},
        "heading": {"font": args.heading_font, "size": args.heading_size,
                    "bold": TYPE["section_bold"] and not args.no_heading_bold},
        "body": {"font": args.body_font, "size": args.body_size, "bold": None},
    }

    doc = docx.Document(args.docx)
    counts = {"title": 0, "heading": 0, "body": 0}
    samples = {"title": [], "heading": [], "body": []}

    def visit(paras):
        for p in paras:
            text = p.text.strip()
            if not text or not p.runs:
                continue
            layer = process_paragraph(p, args.body_size, spec, args.line_multiple)
            if layer:
                counts[layer] += 1
                if len(samples[layer]) < 5:
                    samples[layer].append(text[:40])

    visit(doc.paragraphs)
    for tb in doc.tables:
        for row in tb.rows:
            for cell in row.cells:
                visit(cell.paragraphs)

    doc.save(args.docx)

    print(f"字符统一完成 | {args.docx}")
    print(f"  行距 → 统一 {args.line_multiple:g} 倍（显式固化，段前段后保留现状）")
    print(f"  总体标题 → {spec['title']['font']} {spec['title']['size']:g}pt "
          f"加粗={spec['title']['bold']}  共 {counts['title']} 段")
    print(f"  题目总号 → {spec['heading']['font']} {spec['heading']['size']:g}pt "
          f"加粗={spec['heading']['bold']}  共 {counts['heading']} 段")
    print(f"  具体内容 → {spec['body']['font']} {spec['body']['size']:g}pt "
          f"（保留原加粗）  共 {counts['body']} 段")
    for layer in ("title", "heading", "body"):
        if samples[layer]:
            print(f"  [{layer} 样例] " + " | ".join(samples[layer]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
