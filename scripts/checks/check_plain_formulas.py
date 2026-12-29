#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
交付前硬校验：扫描 docx，找出所有"疑似公式但不是 OMML"的纯文本特征
（裸下标、Unicode 上下标、斜杠分式、√ 根号），存在任何一处即禁止交付。

用法:
    ./scripts/run.ps1 check_plain_formulas <docx路径> [--detail]
退出码:
    0 = 干净，无纯文本公式特征，可交付
    1 = 存在非 OMML 公式特征，禁止交付（逐条列出位置与内容）

从标注或答案源文件修正裸下标，重新生成并验收。
"""
import sys
import re
import argparse
from docx import Document
from docx.oxml.ns import qn

from shared.paper_rules import UNIT_SYMBOLS
from shared.docx_common import located_paragraphs
from layout.annotation import BARE_SUBSCRIPT_RE

# 非 OMML 公式特征正则（宁可多报，不可漏报）
UNI_SUB = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089\u208a\u208b\u2090\u2091\u2092\u2093\u2094"  # 下标
UNI_SUP = "\u00b2\u00b3\u00b9\u2070\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b\u207c\u207f"  # 上标
SQRT = "\u221a"  # √

RE_SUB = re.compile(f"[{UNI_SUB}]")
RE_SUP = re.compile(f"[{UNI_SUP}]")
RE_SQRT = re.compile(f"[{SQRT}]")
# 斜杠分式候选：分子/分母为 字母/数字/上下标/括号/运算符 组成的表达式
# （不再限定分母是纯数字——v₁/v₂、x/2、(v₁+v₂)/2 这类数学分式写成斜杠文本也要报）
RE_FRAC = re.compile(
    r"(?:[A-Za-z0-9\u2080-\u2089\u00b2\u00b3\u2070\u2074-\u2079()+\-*]+)"
    r"/(?:[A-Za-z0-9\u2080-\u2089\u00b2\u00b3\u2070\u2074-\u2079()+\-*]+)"
)
# 单位斜杠（m/s、m/s²、km/h 等）：分子分母均为字母，分子可带数值前缀（5m/s、10N/kg），
# 分母可带上标数字；命中再按白名单豁免
UNIT_SLASH_RE = re.compile(
    r"^(\d+(?:\.\d+)?)?([A-Za-zμΩ°]+)/([A-Za-zμΩ°]+)([\u00b2\u00b3\u00b9\u2070\u2074-\u2079])?$")


# 表头/坐标轴"物理量/单位"标签（I/A、U/V、S/mm2、t/s）：单字母变量（可带数字
# 下标）/ 单位（可带数字上标）。斜杠是"以…为单位"的标签分隔，不是数学除法
HEADER_LABEL_RE = re.compile(r"^[A-Za-z]\d?/[A-Za-zμΩ°]+(?:\d)?$")

FEATURE_NAMES = [("裸下标", BARE_SUBSCRIPT_RE), ("下标", RE_SUB), ("上标", RE_SUP), ("根号", RE_SQRT)]


def paragraph_in_table(paragraph) -> bool:
    """段落是否位于表格单元格内（用于区分表头标签与正文分式）。"""
    return bool(paragraph._p.iterancestors(qn("w:tbl")))


def is_unit_slash(frag: str, prefix: str) -> bool:
    """是否为单位斜杠（如 10 m/s、5km/h、10N/kg）：分子分母在单位白名单。

    不能只看白名单——s、t、v、A、V 等既是单位符号又是物理常用变量名，
    "v=s/t" 里 s/t 是变量比值不是单位。单位判定必须带语境：
    分子带数值前缀（5m/s、10N/kg、100N/m）时数值已替它作证，直接豁免；
    否则看前文含数字（数值跟随后必是单位）才算，没有就宁可多报交给人工确认。
    """
    m = UNIT_SLASH_RE.match(frag)
    if not m:
        return False
    if m.group(2) not in UNIT_SYMBOLS or m.group(3) not in UNIT_SYMBOLS:
        return False
    if m.group(1):
        return True
    return bool(re.search(r"\d", prefix[-6:]))


def check_paragraph(text, in_table: bool = False):
    """返回该段命中的特征列表 [(特征名, 匹配片段)]。"""
    hits = []
    for name, regex in FEATURE_NAMES:
        for m in regex.finditer(text):
            hits.append((name, m.group(0)))
    for m in RE_FRAC.finditer(text):
        frag = m.group(0)
        if is_unit_slash(frag, text[:m.start()]):
            continue  # 单位斜杠是正规写法，豁免
        if in_table and HEADER_LABEL_RE.match(frag):
            continue  # 表头"物理量/单位"标签，非除法，豁免
        hits.append(("分式", frag))
    return hits


def scan_document(doc):
    """按题号和段落定位。跨文字 run 连读，在原生公式、图片和换行处断开。"""
    for location, p in located_paragraphs(doc):
        nodes = p._p.xpath(".//w:t[not(ancestor::m:oMath)] | .//m:oMath | .//w:drawing | .//w:br | .//w:tab")
        text = "".join((n.text or "") if n.tag == qn("w:t") else "\ufffc" for n in nodes)
        for feature, fragment in check_paragraph(text, paragraph_in_table(p)):
            yield location, feature, fragment, text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--detail", action="store_true", help="显示命中段落的完整文本")
    a = ap.parse_args()

    try:
        doc = Document(a.docx)
    except Exception as e:
        print("[错误] 无法打开 docx:", e)
        return 1

    hits = list(scan_document(doc))
    if not hits:
        print("结果: 未发现非 OMML 公式特征，公式检查通过，可交付")
        return 0

    for location, name, frag, text in hits:
        snippet = text if a.detail else text[:60] + ("…" if len(text) > 60 else "")
        print(f"  {location} [{name}] {frag!r}  <- {snippet}")
    print(f"[失败] 发现 {len(hits)} 处非 OMML 公式特征，禁止交付。请修正标注或答案后重新生成。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
