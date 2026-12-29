#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_units_style.py —— 单位写法硬校验（规则9）

扫描 docx 全部 oMath：物理单位（m/s、m/s²、km/h 等）必须写成斜杠形式
（OMML 内 m、/、s 平排，次方用 sSup 上标），禁止做成 m:f 上下分式；
数学分式（分子分母为变量/代数式）必须写成 m:f 上下分式，禁止斜杠文本。
同时输出全部单位写法清单，供 AI 逐条核对（疑似≠错误）。

用法:
    ./scripts/run.ps1 check_units_style <docx路径>
退出码:
    0 = 未发现单位/分式写法违规，可交付
    1 = 存在违规，禁止交付（逐条列出）

配合规则9使用：AI 标注时判定分式类别（数学分式用 frac、物理单位用斜杠），
本脚本兜底写法，防止"把单位做成上下分式"或"把数学分式写成斜杠"漏网。
"""
import argparse
import re
import sys
from docx import Document

from shared.paper_rules import UNIT_SYMBOLS
from shared.docx_common import M_NS, W_NS, located_paragraphs


# 单位符号允许的上标数字（如 m/s²、m/s³，由 sSup 结构造成文本连写 "s2"）
SUP_DIGITS = {"1", "2", "3"}
# 斜杠单位片段正则（非锚定）：在 oMath 文本里抠出 m/s、m/s²、km/h 这类片段，
# 后面跟上标数字（sSup 结构文本连写 "s2"）。不再要求"整个公式就是单位"，
# 数值+单位混排（如 10 m/s 的 oMath 文本 "10m/s"）也能识别出单位片段。
SLASH_UNIT_RE = re.compile(r"([A-Za-zμΩ°]+)/([A-Za-zμΩ°]+)([123]?)")
# 变量斜杠正则：v1/v2、xA/xB 这类分子分母均为变量的斜杠写法（数学分式误写）
VAR_SLASH_RE = re.compile(r"^([A-Za-z][A-Za-z0-9]*)/([A-Za-z][A-Za-z0-9]*)$")


def is_unit_token(text: str) -> bool:
    """单个文本是否为纯单位符号（去空白后精确匹配白名单）。"""
    return text.strip() in UNIT_SYMBOLS


def den_is_unit(den_text: str) -> bool:
    """分母是否为单位：纯符号 或 符号+上标数字（s² 连写为 s2）。"""
    t = den_text.strip().translate(str.maketrans("²³", "23"))
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1]
    if "·" in t:
        return all(part in ("°C", "℃") or den_is_unit(part) for part in t.split("·"))
    if is_unit_token(t):
        return True
    m = re.match(r"^([A-Za-zμΩ°]+)\^?([123])$", t)
    return bool(m) and m.group(1) in UNIT_SYMBOLS and m.group(2) in SUP_DIGITS


def omath_text(om) -> str:
    """oMath 内全部 m:t 文本按文档顺序拼接（含上下标连写）。"""
    return "".join(t.text or "" for t in om.iter("{%s}t" % M_NS))


def math_fraction_texts(om) -> list:
    """返回 oMath 内所有 m:f 的 (num文本, den文本, f元素) 列表。"""
    fracs = []
    for f in om.iter("{%s}f" % M_NS):
        num_el = f.find("{%s}num" % M_NS)
        den_el = f.find("{%s}den" % M_NS)
        num = "".join(t.text or "" for t in num_el.iter("{%s}t" % M_NS)) if num_el is not None else ""
        den = "".join(t.text or "" for t in den_el.iter("{%s}t" % M_NS)) if den_el is not None else ""
        fracs.append((num.strip(), den.strip(), f))
    return fracs


def is_unit_context(f) -> bool:
    """分式是否处单位语境：前面的兄弟元素文本含数字或"单位"字样。

    只看白名单会误判——s、t、v、A 等既是单位符号又是物理变量名，
    "v=s/t" 里 s/t 是变量比值不是单位；只有紧邻数值（10 m/s）或
    "单位为"字样后的上下分式才是违规的单位写法。
    """
    # 数量可能在同一公式中，也可能是紧靠公式的正文。不能跨过等号或变量下标。
    def previous(node):
        for el in node.itersiblings(preceding=True):
            if el.tag not in (f"{{{W_NS}}}r", f"{{{M_NS}}}r"):
                break
            yield "".join(t.text or "" for t in el.iter(f"{{{W_NS}}}t", f"{{{M_NS}}}t"))

    parts = list(previous(f))
    if f.getparent().tag == f"{{{M_NS}}}oMath" and len(parts) == f.getparent().index(f):
        parts.extend(previous(f.getparent()))
    ctx = "".join(reversed(parts))
    return bool(re.search(r"(?:\d|单位[是为]?)\s*$", ctx))


def unit_fraction(num, den, f):
    """独立回读 m:f。数值可能在分子里面，也可能位于分式之前。"""
    if not den_is_unit(den):
        return False
    # 打平下标会把 s_2 看成 s²。复合数学结构由其内部节点自行检查。
    if any(f.find(f".//{{{M_NS}}}{tag}") is not None for tag in ("sSub", "sSubSup", "rad", "f")):
        return False
    if den_is_unit(num) and is_unit_context(f):
        return True
    match = re.search(r"(?:^|[=＝≈≃≠≤≥<>≡])\s*[±+−-]?\s*(?:\d+(?:\.\d+)?|\.\d+)"
                      r"(?:\s*×\s*10\^?[−-]?\d+)?\s*([A-Za-zμΩ°].*)$", num)
    return bool(match and den_is_unit(match[1]))


def check_one(om, para_idx, report, violations) -> None:
    """校验单个 oMath 的单位/分式写法：斜杠单位列清单，违规项累加。"""
    text = omath_text(om)
    location = f"段#{para_idx}" if isinstance(para_idx, int) else para_idx
    # 斜杠形式单位片段（如 m/s、m/s²、km/h）：合法，进清单供核对
    for sm in SLASH_UNIT_RE.finditer(text):
        if sm.group(1) in UNIT_SYMBOLS and sm.group(2) in UNIT_SYMBOLS:
            report.append(f"  {location} [斜杠单位] {sm.group(0)}")
    # 上下分式：分子分母均为单位符号且处单位语境 → 违反规则9（单位必须斜杠）
    # 语境限定防止误判 v=s/t（s/t 是变量比值，虽都是单位白名单符号）
    for num, den, f_el in math_fraction_texts(om):
        if unit_fraction(num, den, f_el):
            violations.append(f"  {location} [单位写成上下分式] 分子 {num!r}，分母 {den!r}")
    # 数学分式写成斜杠文本（v1/v2 这类变量比值）：违反规则9（数学分式必须 frac）
    vm = VAR_SLASH_RE.match(text)
    if vm and not SLASH_UNIT_RE.match(text):
        violations.append(f"  {location} [数学分式写成斜杠文本] {text}")


def scan_units(doc):
    report, violations = [], []
    for location, p in located_paragraphs(doc):
        for om in p._p.findall(".//{%s}oMath" % M_NS):
            check_one(om, location, report, violations)
    return report, violations


def main() -> int:
    ap = argparse.ArgumentParser(description="单位写法硬校验（规则9）")
    ap.add_argument("docx", help="待校验 docx 路径")
    args = ap.parse_args()

    try:
        doc = Document(args.docx)
    except Exception as e:
        print("[错误] 无法打开 docx:", e)
        return 1

    report, violations = scan_units(doc)

    print("单位写法清单（识别出的斜杠单位，供逐条核对）：")
    for line in report:
        print(line)
    if not report:
        print("  （未识别出独立斜杠单位）")

    if violations:
        print(f"\n结果: 发现 {len(violations)} 处单位/分式写法违规，禁止交付：")
        for line in violations:
            print(line)
        print("提示: 单位用 expr(text('m'),'/',ssup(text('s'),'2')) 斜杠写法；"
              "数学分式用 frac() 上下写法。")
        return 1
    print("\n结果: 未发现写法违规，单位/分式写法检查通过，可交付")
    return 0


if __name__ == "__main__":
    sys.exit(main())
