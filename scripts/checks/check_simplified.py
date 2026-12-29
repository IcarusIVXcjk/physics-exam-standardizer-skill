#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_simplified.py —— 全文简体硬校验（原铁律"全文简体"下沉为脚本）。

扫描 docx 全部文本（正文 + 表格 + 嵌套表格），发现繁体字即报错退出。
防"概率噪声输出繁体"：输入再干净（用户给简体图+简体聊天），模型输出
也可能带繁体——噪声不听劝，只能机器拦死。

用法:
    ./scripts/run.ps1 check_simplified <docx路径>

退出码:
    0 = 全文简体，可交付
    1 = 存在繁体字，禁止交付
"""
import argparse
import os
import sys

from docx import Document

from shared.docx_common import iter_all_paragraphs

# 物理/数学试卷高频繁体字表（简体同形字不入表：光/波/力/水/大/小 等简繁同形）
TRAD_CHARS = "學質點裡僅體對運動為時個數圖題聲電長國會來這說進過還當應開間與書風門關車馬氣熱發後見線紙"


def find_trad_chars(text: str) -> list:
    """返回文本中出现的繁体字（保持出现顺序，去重）。"""
    seen = []
    for ch in text:
        if ch in TRAD_CHARS and ch not in seen:
            seen.append(ch)
    return seen


def main() -> int:
    ap = argparse.ArgumentParser(description="全文简体硬校验：扫描 docx 全部文本中的繁体字")
    ap.add_argument("docx_path", help="待校验的 docx 文件")
    a = ap.parse_args()

    if not os.path.isfile(a.docx_path):
        print("docx 不存在:", a.docx_path)
        return 1

    doc = Document(a.docx_path)
    violations = []
    for p in iter_all_paragraphs(doc):
        chars = find_trad_chars(p.text)
        if chars:
            violations.append(("".join(chars), p.text.strip()[:60]))

    if not violations:
        print("全文简体检查通过，无繁体字。")
        return 0

    print(f"发现 {len(violations)} 处繁体字（禁止交付）：")
    for chars, ctx in violations:
        print(f"  繁体: {chars}  上下文: {ctx}")
    print("结果: 存在繁体字，先修正再重跑本校验，退出码 0 后才可交付。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
