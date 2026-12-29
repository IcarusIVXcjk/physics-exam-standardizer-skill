#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
结构级硬校验：检查 docx 的 XML 结构是否干净合法，
专门拦截"元素顺序错乱/空公式/结构残缺/选项缺漏"类低级错误。

检查项:
  1) oMath 结构合法性: sSub/sSup 必须含 e+sub/sup, f 必须含 num+den,
     rad 必须含 e, 公式内 m:t 不允许为空(空公式)
  2) 选项标识位置: 段落以公式开头且含选项标识(A、B、C、D) -> 报错
     (正常选项段应以"A、"开头；"分式 分式 A、"即公式抢占了标识位置)
  3) 空 run 残留(无文本、无公式、无图片的 w:r)；含 drawing/pict 的图片 run 不算空
  4) 填空答题线：连续全角空格(2 个及以上)必须带下划线
  5) 结构标记残留：未处理的 [[表格]]/[[题图]]/[[公式]] 硬拦
  6) 选项完整性: 每题 ABCD 四个选项齐全；同题选项公式数量差异过大报警
     (拦截"整段公式漏写"类内容缺失)

用法:
    ./scripts/run.ps1 verify_docx_structure <docx路径>
退出码:
    0 = 结构检查全部通过
    1 = 发现结构异常，禁止交付

配合 check_plain_formulas（公式格式）与 verify_docx（图片MD5）使用，
三者全部通过才允许交付。
"""
import sys
import re
import argparse
from docx import Document

from shared.docx_common import W_NS, M_NS, A_NS, iter_all_paragraphs, located_paragraphs
from shared.markers import marker_errors

OPT_RE = re.compile(r"^[A-D]\s*[、．.]")
QNO_RE = re.compile(r"^\s*(\d{1,2})[\.．、](?!\d)")
# 小问行：（1）（2）——大题/实验题判定用（与 gen_docx 口径一致）
SUBQ_RE = re.compile(r"^[（(][0-9一二三四五六七八九十]+[）)]")
# 题号段自身紧跟小问（gen_docx 大题题号并入首个内容行的形态：13. （1）…——
# 无分值大题若只有一个小问，docx 里没有独立"（1）"段，必须从段自身识别）
SUBQ_QNO_RE = re.compile(r"^\s*\d{1,2}\.\s*[（(][0-9一二三四五六七八九十]+[）)]")
# 纯"数值+单位"选项（0.2 s、4m、6.25m、8V）豁免：单位字母非物理量符号，
# 正文正体即可，无需公式化（与 check_units_style 单位写法口径一致）
NUM_UNIT_RE = re.compile(r"^-?\d+(?:\.\d+)?(?:\s*[A-Za-zμΩ°]+)*$")
# 句中"数字+单位"（100 g、50 g）：单位字母跟在数字后，属文本单位不是变量
NUM_UNIT_PAIR_RE = re.compile(r"\d+(?:\.\d+)?\s*[A-Za-zμΩ°]+")
# 真代数语境：字母紧邻运算符（含全角＝）、或字母后接数字下标；孤立点标签（a和b）不命中
VAR_CONTEXT_RE = re.compile(
    r"[A-Za-z][A-Za-z0-9]*\s*[=/\^·×+\-_\u2212＝]"
    r"|[=/\^·×+\-_\u2212＝]\s*[A-Za-z]"
    r"|[A-Za-z]\d")
MATH_TAGS = {"sSub", "sSup", "sSubSup", "f", "rad", "deg", "e", "num", "den",
             "sub", "sup", "r", "t", "oMath", "oMathPara"}
# 填空答题线：连续全角空格必须带下划线（与 gen_docx 口径一致，防漏加）；
# 选择题答案括号 (　　)/（　　）内的空格原卷不带下划线，lookaround 排除
BLANK_SPACE = "\u3000"
BLANK_RUN_RE = re.compile(rf"(?<![(（]){BLANK_SPACE}{{2,}}(?![)）])")
# oMath 内允许出现的排版/属性类子元素（不属于公式本体结构，不参与合法性判定）
ALLOWED_MATH_META = {"rPr", "mPr", "oMathParaPr", "degHide", "ctrlPr",
                     "sSubPr", "sSupPr", "sSubSupPr", "radPr", "fPr", "type", "sty", "nor"}
# 各公式结构标签必须包含的子元素标签
OMATH_REQUIRED = {
    "sSub": ("e", "sub"),
    "sSup": ("e", "sup"),
    "sSubSup": ("e", "sub", "sup"),
    "f": ("num", "den"),
    "rad": ("e",),
}


def local(el):
    return el.tag.split("}")[-1]


def text_flow_tokens(p):
    """按文档顺序返回段落 token 列表: ("text", s) | ("math", s)。"""
    tokens = []
    for el in p._p:
        tag = local(el)
        if tag == "r":
            txt = "".join(t.text or "" for t in el.findall(".//{%s}t" % W_NS))
            if txt:
                tokens.append(("text", txt))
        elif tag == "oMath":
            txt = "".join(t.text or "" for t in el.findall(".//{%s}t" % M_NS))
            tokens.append(("math", txt))
    return tokens


def is_empty_omath(om) -> bool:
    """oMath 是否为空：无任何 m:t 文本（结构全空或文本全空白都算空公式）。"""
    ms = om.findall(".//{%s}t" % M_NS)
    if not ms:
        return True
    return not "".join(t.text or "" for t in ms).strip()


def check_one_omath(om, report, errors):
    """校验单个 oMath 的结构合法性与空公式，违规项追加到 report 并累加错误数。"""
    for ch in om.iter():
        tag = local(ch)
        if ch.tag.startswith("{" + W_NS + "}") and any(local(parent) == "rPr" for parent in ch.iterancestors()):
            continue
        if tag not in MATH_TAGS and tag not in ALLOWED_MATH_META:
            report.append(f"  [结构异常] oMath 含未知子元素 <{tag}>")
            errors[0] += 1
    # 字面 _/^ 残留硬校验：上下标必须转成 sSub/sSup 结构，m:t 内出现字面 _/^
    # 说明解析残留（历史事故：v_1v_2 被贪婪解析成 ssub(v,"1v")+字面"_2"，文本流
    # 比对却全匹配——结构错在文本流层隐身）。退出码 1 拦死。
    for t_node in om.iter("{%s}t" % M_NS):
        txt = t_node.text or ""
        if "_" in txt or "^" in txt:
            report.append(f"  [结构异常] oMath 文本节点含未解析的字面 '_'/'^' 字符: {txt!r}"
                          "（上下标必须转成 sSub/sSup 结构，修改标注后重跑 gen_docx）")
            errors[0] += 1
    for tag, need in OMATH_REQUIRED.items():
        for node in om.iter("{%s}%s" % (M_NS, tag)):
            children = [local(c) for c in node]
            for need_tag in need:
                if need_tag not in children:
                    report.append(f"  [结构异常] <{tag}> 缺少 <{need_tag}>")
                    errors[0] += 1
    if is_empty_omath(om):
        report.append("  [空公式] 发现 oMath 内无任何文本")
        errors[0] += 1


def check_omath_structures(doc, report):
    errors = 0
    counter = [0]
    for om in doc.element.body.iter("{%s}oMath" % M_NS):
        check_one_omath(om, report, counter)
    return counter[0]


def check_option_position(doc, report):
    """选项段必须以标识开头；公式抢占了标识位置 -> 报错。"""
    errors = 0
    for p in iter_all_paragraphs(doc):
        tokens = text_flow_tokens(p)
        if not tokens:
            continue
        flow = "".join(s for _, s in tokens)
        if not OPT_RE.search(flow):
            continue
        first_kind, first_txt = tokens[0]
        if first_kind == "math":
            report.append(f"  [顺序异常] 选项段以公式开头，选项标识被挤到后面: 文本流={flow[:60]!r}")
            errors += 1
        elif not OPT_RE.match(first_txt.lstrip()) and len(first_txt.strip()) <= 2:
            report.append(f"  [顺序异常] 选项标识前有多余短文本: 文本流={flow[:60]!r}")
            errors += 1
    return errors


def check_empty_runs(doc, report):
    """空 run：无文本、无公式、无图片才算空；drawing/pict 图片 run 正常跳过。"""
    errors = 0
    for p in iter_all_paragraphs(doc):
        for r in p.runs:
            has_text = bool(r._r.findall(".//{%s}t" % W_NS))
            has_math = bool(r._r.findall(".//{%s}oMath" % M_NS))
            has_drawing = bool(r._r.findall(".//{%s}drawing" % W_NS)) \
                or bool(r._r.findall(".//{%s}pict" % W_NS)) \
                or bool(r._r.findall(".//{%s}blip" % A_NS))
            if not has_text and not has_math and not has_drawing:
                report.append(f"  [空run] 发现无内容的 w:r（疑似残留）: {p.text[:40]!r}")
                errors += 1
                break  # 一段报一次即可
    return errors


def check_blank_underlines(doc, report):
    """填空答题线：连续全角空格必须带下划线，防生成器漏加或空格被当普通文本。"""
    errors = 0
    for p in iter_all_paragraphs(doc):
        for r in p.runs:
            if BLANK_RUN_RE.search(r.text) and not r.font.underline:
                report.append(f"  [答题线缺失] 连续全角空格未加下划线: {p.text[:40]!r}")
                errors += 1
                break  # 一段报一次即可
    return errors


def check_residual_markers(doc, report):
    """按文档顺序拼接文字与公式，覆盖跨 run、表格和 m:t 内的残留。"""
    errors = 0
    for location, p in located_paragraphs(doc):
        nodes = p._p.xpath(".//w:t | .//m:t | .//w:br | .//w:tab")
        parts, math_dollars, offset = [], set(), 0
        for node in nodes:
            part = (node.text or "") if local(node) == "t" else " "
            if node.tag == f"{{{M_NS}}}t" and "$" in part:
                math_dollars.update(offset + i for i, ch in enumerate(part) if ch == "$")
            parts.append(part)
            offset += len(part)
        content = "".join(parts)
        option = re.match(r"([A-D])(?:\s*项|[、．.])", content)
        if option:
            location += f" {option[1]} 项"
        for detail in marker_errors(content, math_dollars=math_dollars):
            report.append(f"  [标记残留] {location} {detail}")
            errors += 1
    return errors


def build_question_groups(doc):
    """把正文+表格段落按题号分组：题干段开启新题，ABCD 选项归入当前题。
    收满 ABCD 后再来的选项自动归入下一题（无题号选项组）。
    大题/实验题判定：题号段后第一个非空段以（1）小问开头 → 该题选项可不齐全
    （实验题选项可以少于 4 个，原卷如此；按题型查，选择题照样硬查 ABCD）。"""
    questions = []
    current = None
    paras = list(iter_all_paragraphs(doc))

    def flush():
        nonlocal current
        if current is not None and current["options"]:
            questions.append(current)
        current = None

    for i, p in enumerate(paras):
        text = p.text.strip()
        if not text:
            continue
        omath_count = len(p._p.findall(".//{%s}oMath" % M_NS))
        qm = QNO_RE.match(text)
        if qm and not OPT_RE.match(text):
            flush()
            # 大题/实验题判定（两种形态都认）：
            #   ① 题号段自身带小问（gen_docx 题号并入首个内容行：13. （1）…，唯一小问也命中）；
            #   ② 题块内任何位置出现（1）小问（题干/材料/题图之后才出小问的形态），
            #      扫描到下一个题号行即题块边界。
            is_big = bool(SUBQ_QNO_RE.match(text))
            if not is_big:
                for nxt in paras[i + 1:]:
                    nxt_text = nxt.text.strip()
                    if not nxt_text:
                        continue
                    if QNO_RE.match(nxt_text):
                        break
                    if SUBQ_RE.match(nxt_text):
                        is_big = True
                        break
            current = {"no": qm.group(1), "options": {}, "stem_math": omath_count,
                       "stem_text": text[:50], "big": is_big}
            continue
        if current is None:
            continue
        om = OPT_RE.match(text)
        if not om:
            continue
        label = om.group(0)[0]
        if len(current["options"]) == 4 and label not in current["options"]:
            flush()
            current = {"no": "?", "options": {}, "stem_math": 0, "stem_text": "(无题号选项组)"}
        current["options"][label] = {"text": text[:50], "math_count": omath_count}
    flush()
    return questions


def option_has_physical_symbol(text: str) -> bool:
    """选项是否出现应公式化的物理量变量（真代数语境）。

    豁免：纯文字陈述、纯数值+单位、句中数字+单位（100 g）、孤立点标签（a和b）；
    只有字母紧邻运算符/上下标、构成代数表达式时才判定漏公式。
    """
    body = OPT_RE.sub("", text.strip())
    if NUM_UNIT_RE.match(body):
        return False
    body = NUM_UNIT_PAIR_RE.sub("", body)
    return bool(VAR_CONTEXT_RE.search(body))


def check_option_completeness(doc, report):
    """每题 ABCD 齐全；含物理量符号的选项不应整段漏公式。

    纯文字陈述选项（"乙做曲线运动""以上选项都不对"、纯数字与比值）
    不含小写物理量/单位字母，豁免公式量对比，避免规则误报。
    大题/实验题（题块内含（1）小问）选项可不足 4 个（原卷如此），跳过完整性
    检查但仍保留选项漏公式检查；选择题（无小问）ABCD 缺失照常报。
    """
    errors = 0
    for q in build_question_groups(doc):
        labels = set(q["options"].keys())
        missing = {"A", "B", "C", "D"} - labels
        if missing and not q.get("big"):
            report.append(f"  [选项缺失] 第{q['no']}题缺少选项: {''.join(sorted(missing))}（题干={q['stem_text']!r}）")
            errors += 1
            continue
        if q["stem_math"] == 0:
            continue
        zero_labels = [label for label, info in q["options"].items()
                       if info["math_count"] == 0
                       and option_has_physical_symbol(info["text"])]
        if zero_labels:
            report.append(
                f"  [选项漏公式] 第{q['no']}题选项{''.join(zero_labels)}"
                f"无公式: { {k: v['math_count'] for k, v in q['options'].items()} }"
            )
            errors += 1
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    a = ap.parse_args()

    try:
        doc = Document(a.docx)
    except Exception as e:
        print("[错误] 无法打开 docx:", e)
        return 1

    report = []
    errs = 0
    errs += check_omath_structures(doc, report)
    errs += check_option_position(doc, report)
    errs += check_empty_runs(doc, report)
    errs += check_blank_underlines(doc, report)
    errs += check_residual_markers(doc, report)
    errs += check_option_completeness(doc, report)

    if errs == 0:
        print("结果: 结构检查全部通过（oMath 合法、无空公式、无顺序异常、无空run、答题线齐全、无标记残留、选项齐全）")
        return 0
    print(f"结果: 发现 {errs} 处结构异常，禁止交付：")
    for line in report:
        print(line)
    return 1


if __name__ == "__main__":
    sys.exit(main())
