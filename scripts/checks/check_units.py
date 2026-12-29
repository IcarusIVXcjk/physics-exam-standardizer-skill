#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_units.py —— 裸数字疑似清单（参考校验，不硬拦）。

扫描 docx 全部文本（正文 + 表格 + 嵌套表格），找出"疑似没带单位的数字"
（如选项里只写"30"没有 m/s）。物理量必须数值与单位成对（原铁律4）。

本脚本是参考校验：输出疑似清单退出码恒为 0——疑似≠错误，
由 AI 在交付复核时逐条确认。题号 / 年份 / 分值 / 计数类 / 已带单位 /
后接标点的合法场景会自动排除，尽量少误报。

用法:
    ./scripts/run.ps1 check_units <docx路径>

退出码:
    0 = 检查完成（清单可能为空，也可能有疑似项供人工确认）
"""
import argparse
import os
import re
import sys

from docx import Document

from shared.docx_common import iter_all_paragraphs

# 单位表（多字符单位在前，优先匹配）
UNITS = ("m/s²", "m/s", "km/h", "N·m", "m²", "m³", "°C", "min", "cm", "mm",
         "km", "kg", "mL", "mol", "rad", "m", "s", "g", "N", "J", "W", "A",
         "V", "Ω", "Hz", "Pa", "C", "F", "T", "H", "L", "K", "h", "t", "d",
         "分", "米", "秒", "牛", "焦", "瓦", "安", "伏", "欧", "赫", "帕",
         "库", "法", "特", "亨", "升", "摩", "开", "度", "%", "°")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
SKIP_PREFIX = ("第", "共", "每", "约", "平均")
SKIP_TAIL = "、．.。，；、！？)）]】\"'"
SKIP_COUNT = "分%题倍个次种项"
NUM_DOT = ".．"


def is_unit_tail(tail: str) -> bool:
    """数字后窗口是否以单位开头（多字符单位优先）。"""
    for u in UNITS:
        if tail.startswith(u):
            return True
    return False


def find_suspects(text: str) -> list:
    """找出疑似裸数字，返回 [(数字原文, 数字后窗口文本), ...]。"""
    suspects = []
    for m in NUM_RE.finditer(text):
        num = m.group()
        if YEAR_RE.match(num):
            continue
        head = text[:m.start()].rstrip()
        tail = text[m.end():m.end() + 6]
        if not head or head.endswith(tuple(SKIP_PREFIX)):
            continue
        if tail[:1] in NUM_DOT:
            continue
        if tail[:1] in SKIP_COUNT:
            continue
        if is_unit_tail(tail):
            continue
        if not tail or tail[:1].isspace():
            continue
        if tail[:1] in SKIP_TAIL:
            continue
        suspects.append((num, tail[:4]))
    return suspects


def main() -> int:
    ap = argparse.ArgumentParser(description="裸数字疑似清单（参考校验，非硬拦截）")
    ap.add_argument("docx_path", help="待检查的 docx 文件")
    a = ap.parse_args()

    if not os.path.isfile(a.docx_path):
        print("docx 不存在:", a.docx_path)
        return 1

    doc = Document(a.docx_path)
    suspects = []
    for p in iter_all_paragraphs(doc):
        for num, tail in find_suspects(p.text):
            suspects.append((num, tail, p.text.strip()[:50]))

    if not suspects:
        print("未发现疑似裸数字（数值与单位成对检查参考通过）。")
        return 0

    print(f"发现 {len(suspects)} 处疑似裸数字（供 AI 逐条确认，非硬拦截）：")
    for num, tail, ctx in suspects:
        print(f"  数字: {num}  后接: '{tail}'  上下文: {ctx}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
