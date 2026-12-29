#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
自动把 docx 里的"纯文本公式"转成 Word 原生 OMML 公式（兼容 WPS）。
保守规则，只转明确无疑的模式，绝不碰单位（如 m/s、km/h 分母是字母的跳过）。

转换范围:
  1) Unicode 上下标: v₁ → v 下标1 ; m/s² → s 上标2 ; 10⁻³ → 10 上标-3
  2) 斜杠分式(分母为纯数字): 1/2、v/2、(v₁+v₂)/2 → 分式（分子为括号表达式或单个单元，避免 a+b/2 误转）
  3) 根号: √2、√(x+y) → 根式

用法:
    ./scripts/run.ps1 fix_plain_formulas <docx路径> [--dry-run]
默认原地修改 docx 并打印转换清单；--dry-run 只报告不修改。
含 m:oMath 或含图片的混合段落跳过（保留原样，交给人工处理）。

转换后必须再跑 check_plain_formulas.py 确认无残留，才允许交付。
"""
import sys
import re
import argparse
from copy import deepcopy
from docx import Document
from docx.oxml import parse_xml
from xml.sax.saxutils import escape

from shared.docx_common import M_NS, W_NS, A_NS, iter_all_paragraphs, has_math

# Unicode 上下标 -> ASCII 映射
SUB_MAP = {"\u2080": "0", "\u2081": "1", "\u2082": "2", "\u2083": "3", "\u2084": "4",
           "\u2085": "5", "\u2086": "6", "\u2087": "7", "\u2088": "8", "\u2089": "9",
           "\u208a": "+", "\u208b": "-"}
SUP_MAP = {"\u00b2": "2", "\u00b3": "3", "\u00b9": "1", "\u2070": "0", "\u2074": "4",
           "\u2075": "5", "\u2076": "6", "\u2077": "7", "\u2078": "8", "\u2079": "9",
           "\u207a": "+", "\u207b": "-", "\u207c": "=", "\u207f": "n"}

SUBS = "".join(SUB_MAP.keys())
SUPS = "".join(SUP_MAP.keys())

RE_SUB = re.compile(r"([A-Za-z])([" + SUBS + r"]+)")
RE_SUP = re.compile(r"([A-Za-z0-9]+)([" + SUPS + r"]+)")
RE_SQRT = re.compile(r"\u221a(?:\([^()]*\)|[0-9A-Za-z]+)")
# 分式：分子为括号表达式 或 单个单元(字母/数字/带下标，不含+ - 等运算符，防 a+b/2 误转)
RE_FRAC = re.compile(r"(\([^()]*\)|[A-Za-z0-9" + SUBS + SUPS + r"]+)/(\d{1,3})")


def _mr(t):
    return f'<m:r xmlns:m="{M_NS}"><m:t xml:space="preserve">{escape(t)}</m:t></m:r>'


def _wrap(body):
    return f'<m:oMath xmlns:m="{M_NS}">{body}</m:oMath>'


def sub_xml(base, sub):
    return f'<m:sSub><m:e>{_mr(base)}</m:e><m:sub>{_mr(sub)}</m:sub></m:sSub>'


def sup_xml(base, sup):
    return f'<m:sSup><m:e>{_mr(base)}</m:e><m:sup>{_mr(sup)}</m:sup></m:sSup>'


def sqrt_xml(content):
    return f'<m:rad><m:deg/><m:e>{_mr(content)}</m:e></m:rad>'


def frac_xml(num_body, den_body):
    return f'<m:f><m:num>{num_body}</m:num><m:den>{den_body}</m:den></m:f>'


def convert_inline(text):
    """把一段文本里的上下标/根号转成 token 列表。
    token: ("text", s) | ("sub", base, sub) | ("sup", base, sup) | ("sqrt", content)
    """
    tokens = []
    i, pos = 0, 0
    n = len(text)
    while i < n:
        m = RE_SQRT.match(text, i)
        if m:
            if i > pos:
                tokens.append(("text", text[pos:i]))
            tokens.append(("sqrt", m.group(0)[1:]))
            pos = i = m.end()
            continue
        m = RE_SUP.match(text, i)
        if m:
            if i > pos:
                tokens.append(("text", text[pos:i]))
            base, sup = m.group(1), m.group(2)
            tokens.append(("sup", base, "".join(SUP_MAP.get(c, c) for c in sup)))
            pos = i = m.end()
            continue
        m = RE_SUB.match(text, i)
        if m:
            if i > pos:
                tokens.append(("text", text[pos:i]))
            base, sub = m.group(1), m.group(2)
            tokens.append(("sub", base, "".join(SUB_MAP.get(c, c) for c in sub)))
            pos = i = m.end()
            continue
        i += 1
    if pos < n:
        tokens.append(("text", text[pos:]))
    return tokens


def inline_tokens_body(tokens):
    """公式内部：token 列表 → OMML body（text 用数学文本 run m:r）。"""
    parts = []
    for t in tokens:
        if t[0] == "text":
            parts.append(_mr(t[1]))
        elif t[0] == "sub":
            parts.append(sub_xml(t[1], t[2]))
        elif t[0] == "sup":
            parts.append(sup_xml(t[1], t[2]))
        elif t[0] == "sqrt":
            parts.append(sqrt_xml(t[1]))
    return "".join(parts)


def split_frac(text):
    """按分式切分，返回 ("text", s) | ("frac", (num_text, den_text)) token 列表。"""
    tokens = []
    pos = 0
    for m in RE_FRAC.finditer(text):
        if m.start() > pos:
            tokens.append(("text", text[pos:m.start()]))
        num, den = m.group(1), m.group(2)
        if num.startswith("(") and num.endswith(")"):
            num = num[1:-1]  # 剥掉括号再递归转换分子
        tokens.append(("frac", (num, den)))
        pos = m.end()
    if pos < len(text):
        tokens.append(("text", text[pos:]))
    return tokens


def _emit_inline(inline, out):
    """把 convert_inline 产出的 token 列表拆成 text/omml 条目追加到 out。"""
    for tk in inline:
        if tk[0] == "text":
            out.append(("text", tk[1]))
            continue
        out.append(("omml", _wrap(inline_tokens_body([tk]))))


def tokenize(text):
    """全文 tokenize → XML 片段列表 (kind, payload)。
    kind: "text"=普通文本 w:r（在公式外）；"omml"=m:oMath 公式。
    普通文本绝不放进 oMath，只有公式本体进。
    """
    out = []
    for t in split_frac(text):
        if t[0] != "text":
            num, den = t[1]
            num_body = inline_tokens_body(convert_inline(num))
            out.append(("omml", _wrap(frac_xml(num_body, _mr(den)))))
            continue
        inline = convert_inline(t[1])
        if any(k != "text" for k, *_ in inline):
            _emit_inline(inline, out)
        else:
            out.append(("text", t[1]))
    return out


def has_image(p) -> bool:
    """段落是否含图片（w:drawing / w:pict / a:blip）。

    含图段落禁止重建——rebuild_paragraph 会删掉段落全部 run，
    图片 run（w:r 内嵌 w:drawing）也会被删，导致题图丢失。
    """
    return bool(
        p._p.findall(f".//{{{W_NS}}}drawing")
        or p._p.findall(f".//{{{W_NS}}}pict")
        or p._p.findall(f".//{{{A_NS}}}blip")
    )


def convert_runs(p):
    """仅替换命中公式的纯文字 run，保留其他格式、书签、制表符和超链接。"""
    changed = False
    for run in list(p.runs):
        old = run._r
        if any(el.tag not in (f"{{{W_NS}}}rPr", f"{{{W_NS}}}t") for el in old):
            continue
        tokens = tokenize(run.text)
        if all(kind == "text" for kind, _ in tokens):
            continue
        for kind, payload in tokens:
            if kind == "text":
                node = deepcopy(old)
                node.text = payload
            else:
                node = parse_xml(payload)
            old.addprevious(node)
        old.getparent().remove(old)
        changed = True
    return changed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--dry-run", action="store_true", help="只报告，不修改文件")
    a = ap.parse_args()

    try:
        doc = Document(a.docx)
    except Exception as e:
        print("[错误] 无法打开 docx:", e)
        return 1

    converted = []
    skipped_mixed = []
    for i, p in enumerate(iter_all_paragraphs(doc)):
        text = p.text
        if not text.strip():
            continue
        # 含既有 OMML 公式或含图片的段落跳过：重建会破坏公式/删掉图片 run
        if has_math(p) or has_image(p):
            skipped_mixed.append(i)
            continue
        if convert_runs(p):
            converted.append((i, text[:50]))

    if a.dry_run:
        print(f"[dry-run] 将转换 {len(converted)} 段，跳过混合段落 {len(skipped_mixed)} 段")
    else:
        doc.save(a.docx)
        print(f"已原地保存: {a.docx}")
        print(f"转换 {len(converted)} 段，跳过混合段落 {len(skipped_mixed)} 段")

    print("\n--- 转换段落（段# : 原文本前50字）---")
    for i, t in converted:
        print(f"  段#{i} : {t}")
    if skipped_mixed:
        print("\n--- 跳过（含既有 OMML 的混合段落，需人工处理）---")
        for i in skipped_mixed:
            print(f"  段#{i}")
    print("\n转换完成。必须继续运行 check_plain_formulas.py 确认无残留。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
