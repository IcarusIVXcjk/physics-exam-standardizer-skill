#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
docx_common.py —— 物理试卷标准化 各脚本共用的 docx 访问公共逻辑。

本模块集中存放：OOXML 命名空间常量、段落遍历（正文 + 表格 + 嵌套表格）、公式判定。
"""
import re
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.table import Table

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


def iter_all_paragraphs(doc):
    """按 body 子元素真实文档顺序遍历段落 + 表格单元格段落（含嵌套表格）。

    必须保持 w:p 与 w:tbl 交替的原始顺序：若先把 doc.paragraphs 全部产出、
    再产出所有表格，表格内的选项段落会脱离所属题干，导致选项分组错位。
    """
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, doc)
        elif child.tag == qn("w:tbl"):
            yield from _iter_table_paragraphs(Table(child, doc))


def _iter_table_paragraphs(table):
    for row in table.rows:
        for cell in row.cells:
            yield from cell.paragraphs
            for sub_table in cell.tables:
                yield from _iter_table_paragraphs(sub_table)


def located_paragraphs(doc):
    """按制卷书签定位题号，表格和教师解析沿用最近的题号。"""
    location = "卷头"
    for i, p in enumerate(iter_all_paragraphs(doc), 1):
        for name in p._p.xpath("./w:bookmarkStart/@w:name"):
            if match := re.fullmatch(r"Exam(Q|Space)(\d+)", name):
                location = ("答题卡" if match[1] == "Space" else "") + f"第 {match[2]} 题"
            elif name == "ExamCard":
                location = "答题卡"
        yield f"{location} 段#{i}", p


def has_math(paragraph) -> bool:
    """段落内是否已含原生 OMML 公式（含混合段落判定）。"""
    return bool(paragraph._p.xpath('.//*[local-name()="oMath"]'))
