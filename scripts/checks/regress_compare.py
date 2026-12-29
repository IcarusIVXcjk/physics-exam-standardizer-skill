#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
docx 对比工具：比较两个 docx 的文本流与图片清单差异。

用途：任意两份 docx（如新旧版本、手动产出的两份文档）做文本与图片
一致性比对，文本和图片不一致即返回差异。

用法：
    ./scripts/run.ps1 regress_compare 文档A.docx 文档B.docx
退出码：0 = 文本与图片完全一致；1 = 存在差异（列出差异明细）。
"""
import argparse
import hashlib
import sys
import zipfile

from docx import Document
from docx.oxml.ns import qn
from shared.docx_common import iter_all_paragraphs

W_T = qn("w:t")   # 普通文本节点
M_T = qn("m:t")   # OMML 公式文本节点（公式内容也要进比对，否则漏公式测不出来）
M_RAD = qn("m:rad")  # 根号结构：√ 是结构不是文本，必须显式补出，否则"1:√2"与"1:2"无法区分
M_F = qn("m:f")   # 分式结构：补标记区分分子分母，避免连写歧义
M_DEN = qn("m:den")
M_SUB = qn("m:sub")  # 下标结构：补 "_"，否则 sSub(v,1) 提取成 "v1" 与显式契约 v_1 对不上
M_SUP = qn("m:sup")  # 上标结构：补 "^"，否则 sSup(s,2) 提取成 "s2" 与 s^2 对不上


def _walk(el, parts) -> None:
    """递归收集段落 XML 的文本流：普通文本/公式文本/根号/分式/上下标对称标记。

    用递归而非 iter()：分式 m:f 需要"结束补右括号"，iter 是扁平遍历
    无法知道 f 何时收尾；递归在子树遍历完后补 ")"，保证括号对称。
    提取口径 = 标注公式契约（check_formulas_match 左标准）：分式 "(A)/(B)"、
    根号 "√(A)"、下标 "A_B"、上标 "A^B"——标注文本与提取流必须一字不差。
    """
    tag = el.tag
    if not isinstance(tag, str):
        return  # 注释/处理指令等非元素节点
    if tag == W_T or tag == M_T:
        parts.append(el.text or "")
        return
    if tag == M_RAD:
        parts.append("√(")  # 根号符号 + 左括号补出（契约 √ 一律带括号）
    elif tag == M_F:
        parts.append("(")  # 分式起点标记
    elif tag == M_DEN:
        parts.append(")/(")  # 分子结束、分母开始
    elif tag == M_SUB:
        parts.append("_")  # 下标分隔标记
    elif tag == M_SUP:
        parts.append("^")  # 上标分隔标记
    for child in el:
        _walk(child, parts)
    if tag == M_RAD or tag == M_F:
        parts.append(")")  # 根号/分式结束补右括号，与起点对称


def text_flow(docx_path: str) -> list:
    """按文档顺序提取正文+表格全部段落的文本流（含 OMML 公式文本）。"""
    doc = Document(docx_path)
    flow = []
    for p in iter_all_paragraphs(doc):
        parts = []
        _walk(p._p, parts)
        flow.append("".join(parts))
    return flow


def media_hashes(docx_path: str) -> dict:
    """提取 docx 内嵌图片（word/media/*）的 MD5 清单。"""
    hashes = {}
    with zipfile.ZipFile(docx_path) as z:
        for name in z.namelist():
            if name.startswith("word/media/") and not name.endswith("/"):
                hashes[name] = hashlib.md5(z.read(name)).hexdigest()
    return hashes


def compare_docx(base_path: str, new_path: str) -> bool:
    """逐段比对文本流，再比对图片清单；任一不同即 False。"""
    ok = True
    base_text, new_text = text_flow(base_path), text_flow(new_path)
    if len(base_text) != len(new_text):
        print(f"段落数不一致：基准 {len(base_text)} 段 vs 新产出 {len(new_text)} 段")
        ok = False
    for i, (b, n) in enumerate(zip(base_text, new_text)):
        if b != n:
            print(f"段落 {i} 文本不同：\n  基准: {b!r}\n  新:   {n!r}")
            ok = False

    base_img, new_img = media_hashes(base_path), media_hashes(new_path)
    if set(base_img) != set(new_img):
        print(f"图片清单不一致：基准 {sorted(base_img)} vs 新产出 {sorted(new_img)}")
        ok = False
    for name in set(base_img) & set(new_img):
        if base_img[name] != new_img[name]:
            print(f"图片 {name} MD5 不一致")
            ok = False
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description="docx 文本与图片回归比对")
    parser.add_argument("base", help="基准 docx 路径")
    parser.add_argument("new", help="新产出 docx 路径")
    args = parser.parse_args()

    ok = compare_docx(args.base, args.new)
    if ok:
        print("回归通过：文本流与图片清单与基准完全一致")
        sys.exit(0)
    sys.exit(1)


if __name__ == "__main__":
    main()
