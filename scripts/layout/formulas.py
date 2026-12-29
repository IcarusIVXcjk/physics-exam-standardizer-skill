"""把公式标注转换为可编辑的 OMML。"""
import re
import sys
from layout.omml_helpers import expr, frac, sqrt, ssub, ssubsup, ssup, text
from shared.paper_rules import UNIT_SYMBOLS


_UNIT_SUFFIX_RE = re.compile(r"^([A-Za-zμΩ°]+)(\d)$")
# "数值 + 多字母单位" 紧贴写法保护：token 正则会把 "2kg" 拆成 "2" + "kg"，
# 再按 base/suffix 拆成 k + 下标 g（2→2k_g）。数字分支必须先整体吃掉单位。
_UNIT_PREFIXES = tuple(sorted((u for u in UNIT_SYMBOLS if len(u) > 1),
                              key=len, reverse=True))


def _leading_unit(rest: str):
    """rest 开头是已知多字母单位符号则返回该符号（后面紧跟字母/数字的不算），否则 None。"""
    for unit in _UNIT_PREFIXES:
        if rest.startswith(unit):
            nxt = rest[len(unit):len(unit) + 1]
            if not (nxt.isascii() and nxt.isalnum()):
                return unit
    return None


# ---------- 公式规范文本 → OMML 片段 ----------

def _unit_ssub_or_ssup(base: str, suffix: str) -> str:
    """变量/单位符号 + 单个数字后缀：单位符号 → 上标（m/s²），变量 → 下标（v₁）。

    分母里 s2 是 s²（单位），v2 是 v₂（变量）——这是单位 vs 变量消歧的关键规则，
    白名单集合缺失会导致整个分式结构错，符号表统一维护在 layout/paper-layout.json。
    """
    if base in UNIT_SYMBOLS:
        return ssup(text(base), text(suffix))
    return ssub(text(base), text(suffix))


def inline_subsup(spec: str) -> list:
    """拆内嵌上下标（解析器最终兜底）：v1+v2 → [ssub(v,1), text("+"), ssub(v,2)]；
    v12 → [ssubsup(v,1,2)]（v₁²，双数字歧义打 ⚠）；s2 在单位白名单 → 上标。
    支持显式 _x / ^x 混排：v_1+v_2 → [ssub(v,1), text("+"), ssub(v,2)]；
    v_1^2 → ssubsup(v,1,2)；s^2 → ssup(s,2)。
    下标体不贪婪：v_1v_2 → [ssub(v,1), ssub(v,2)]（下标后的字母若跟 _/^ 则不属于
    下标，是下一个变量的起点——历史 bug：v_1v_2 曾被贪婪吃成 ssub(v,"1v")+字面"_2"）。

    覆盖 "x1:x2=1:3，v1:v2=1:2"、"v_1+v_2"、"v12+v22"（根号内容）这类整段公式文本。
    """
    pieces = []
    pos = 0
    for m in re.finditer(r"(?:[A-Za-z0-9μΩ°]+(?:_(?:[0-9\u4e00-\u9fa5]+|[A-Za-z\u4e00-\u9fa5]+(?![_^]))(?:[0-9]+)?(?:\^-?[A-Za-z0-9]+)?|\^-?[A-Za-z0-9]+)|[A-Za-zμΩ°]+\d{1,2}|\d+)",
                         spec):
        if m.start() < pos:
            continue  # 已被前一个 token 连单位一起吃掉（"2kg" 里的 "kg"），不再重复拆
        if m.start() > pos:
            pieces.append(text(spec[pos:m.start()]))
        tok = m.group(0)
        mm = re.match(r"^([A-Za-z0-9μΩ°]+)_([A-Za-z0-9\u4e00-\u9fa5]+)(?:\^(-?[A-Za-z0-9]+))?$", tok)
        if mm:
            base, sub = mm.group(1), mm.group(2)
            pieces.append(ssubsup(text(base), text(sub), text(mm.group(3)))
                          if mm.group(3) else ssub(text(base), text(sub)))
            pos = m.end()
            continue
        mm = re.match(r"^([A-Za-z0-9μΩ°]+)\^(-?[A-Za-z0-9]+)$", tok)
        if mm:
            pieces.append(ssup(text(mm.group(1)), text(mm.group(2))))
            pos = m.end()
            continue
        if tok.isdigit():
            unit = _leading_unit(spec[m.end():])
            if unit:
                pieces.append(text(tok + unit))
                pos = m.end() + len(unit)
            else:
                pieces.append(text(tok))
                pos = m.end()
            continue
        base, suf = re.fullmatch(r"([A-Za-zμΩ°]+)(\d{1,2})", tok).groups()
        if len(suf) == 2:
            print(f"  ⚠ 歧义公式 [{tok}] 按 {base}_{suf[0]}² 启发式处理，"
                  f"请核对（规范写法 {base}_{suf[0]}^{suf[1]}）", file=sys.stderr)
            pieces.append(ssubsup(text(base), text(suf[0]), text(suf[1])))
        else:
            pieces.append(_unit_ssub_or_ssup(base, suf))
        pos = m.end()
    if pos < len(spec):
        pieces.append(text(spec[pos:]))
    return pieces or [text(spec)]


def _top_groups(spec):
    """给出最外层各对括号的 [start, end)，不拆开嵌套分式或根式。"""
    depth = 0
    for i, char in enumerate(spec):
        if char == "(":
            if depth == 0:
                start = i
            depth += 1
        elif char == ")":
            if depth == 0:
                return
            depth -= 1
            if depth == 0:
                yield start, i + 1


def _outside_fraction(segment):
    """保留分式外的运算符和间隔，单独解析相邻因子（可能是 9.8 m/s^2）。"""
    middle = segment.strip(" \t×·÷*")
    if not middle:
        return [text(segment)] if segment else []
    left, _, right = segment.partition(middle)
    # 外部乘数的括号须显示，例如 (Q)/(W)×(a+b) 中的 (a+b)。
    if next(_top_groups(middle), None) == (0, len(middle)):
        parts = [text("("), *parse_math(middle[1:-1]), text(")")]
    else:
        parts = parse_math(middle)
    return ([text(left)] if left else []) + parts + ([text(right)] if right else [])


def _grouped_fractions(spec):
    """以显式分子、分母的配对括号为界，保留前后因子及多个分式之间的运算符。"""
    pieces = []
    offset = 0
    groups = list(_top_groups(spec))
    for i, (start, end) in enumerate(groups):
        if start < offset:
            continue  # 该组已经是上一分式的分母。
        followed_by_den = i + 1 < len(groups) and spec[end:groups[i + 1][0]].strip() == "/"
        inner = spec[start + 1:end - 1]
        radical = start > offset and spec[start - 1] == "√"
        if not followed_by_den and not re.search(r"\)\s*/\s*\(", inner):
            continue
        term = expr(*parse_math(inner))
        if radical:  # √(A)/(B) 或 √((A)/(B))×2
            start -= 1
            term = sqrt(term)
        elif not followed_by_den:  # 保留 ((A)/(B))×2 的外层括号
            term = expr(text("("), term, text(")"))
        pieces.extend(_outside_fraction(spec[offset:start]))
        if followed_by_den:
            den_start, end = groups[i + 1]
            term = frac(term, expr(*parse_math(spec[den_start + 1:end - 1])))
        pieces.append(term)
        offset = end
    if pieces:
        pieces.extend(_outside_fraction(spec[offset:]))
    return pieces


_SYMBOL = "(?:" + "|".join(map(re.escape, sorted(UNIT_SYMBOLS, key=len, reverse=True))) + ")"
_POWER = r"(?:\^?[123]|[²³])?"
_FACTOR = _SYMBOL + _POWER
_UNIT = rf"{_FACTOR}(?:·{_FACTOR})*"
_RATIO = rf"{_UNIT}\s*/\s*(?:{_FACTOR}|\({_UNIT}(?:·(?:°C|℃))?\))"
_QUANTITY = re.compile(
    rf"(?P<value>[+−±-]?\s*(?:\d+(?:\.\d+)?|\.\d+)(?:\s*×\s*10\^-?\d+)?\s*)?"
    rf"(?P<unit>{_RATIO})"
)


def unit_parts(unit):
    """只在单位内部排上标。斜杠和复合分母的括号原样保留。"""
    for part in re.split(r"([/·()\s])", unit):
        if not part:
            continue
        power = re.fullmatch(rf"({_SYMBOL})\^?([123²³])", part)
        if power:
            yield ssup(text(power[1]), text(power[2].translate(str.maketrans("²³", "23"))))
        else:
            yield text(part)


def split_relations(spec):
    """只拆括号外的关系符，避免把前一个等式或近似号吞进分子。"""
    depth = start = 0
    for i, char in enumerate(spec):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and char in "=＝≈≃≠≤≥<>≡":
            yield spec[start:i], char
            start = i + 1
    if start:
        yield spec[start:], ""


def parse_math(spec: str) -> list:
    """规范文本 → OMML 片段列表（可含多个片段）。

    递归解析：显式分式 → 根号 → 旧式除法 → 纯括号剥除 → 显式上下标 → 旧格式后缀 → 内嵌√ → 兜底。
    支持显式 _x / ^x 与旧格式单字符后缀；双数字后缀（v12）按 v₁² 启发式并打 ⚠。
    """
    # 只化简纯整数指数的分组括号，保留负号及其余数学括号。
    spec = re.sub(r"\^\(([−-]?\d+)\)", r"^\1", spec.strip())
    spec = re.sub(r"\^−(?=\d)", "^-", spec)
    if not spec:
        return [text("")]

    if "/" in spec:
        relations = list(split_relations(spec))
        if relations:
            parts = []
            for side, sign in relations:
                if side.strip():
                    parts.extend(parse_math(side))
                if sign:
                    parts.append(text(sign))
            return parts
        # 已知单位必须先于通用除法解析。显式 (A)/(B) 仍是数学分式。
        quantity = _QUANTITY.fullmatch(spec)
        if quantity:
            value = quantity["value"]
            return (inline_subsup(value) if value else []) + list(unit_parts(quantity["unit"]))
        fractions = _grouped_fractions(spec)
        if fractions:
            return fractions

    # 1) 其余根号先于兼容旧式除法解析，避免把半个根式吞进分子。分支顺序：
    #   a) √(A)/(B) 无嵌套√接分式 → rad 作分式分子（契约推荐 (√(A))/(B)）
    #   b) √(A) 平衡括号（支持 √(A+B)、√((A)/(2)) 嵌套）——用 (?:[^()]|\([^()]*\))* 匹配
    #      一层内括号，避免贪婪回溯吃掉末尾右括号（旧版 `^√\((.+)\)$` 会把 √((A)/(2))
    #      的 group1 吞成 "((A)/(2)" 少括号）
    #   c) √2 / √v_1^2 单项兼容（无括号）
    m = re.match(r"^√\(([^()]+)\)/(.+)$", spec)
    if m:
        return [frac(expr(*parse_math("√(" + m.group(1) + ")")), expr(*parse_math(m.group(2))))]
    m = re.match(r"^√\(((?:[^()]|\([^()]*\))*)\)$", spec)
    if m:
        return [sqrt(expr(*parse_math(m.group(1))))]
    m = re.match(r"^√([A-Za-zμΩ°0-9_^]+)$", spec)
    if m:
        return [sqrt(expr(*parse_math(m.group(1))))]

    # 2) 兼容未按 (分子)/(分母) 成对标注的旧式除法。
    m = re.match(r"^\((.+)\)/(.+)$", spec) or re.match(r"^([^=]+)/(.+)$", spec)
    if m:
        num_s, den_s = m.group(1), m.group(2)
        num_s = num_s.strip()
        den_s = den_s.strip()
        # 产品铭牌比率（kW·h/24 h）：分子为单位串、分母为"数字+单位"，斜杠平排
        # （规则9：单位禁上下分式），分母数字与单位整体作文本
        den_rate_m = re.match(r"^(\d+(?:\.\d+)?)\s*([A-Za-zμΩ°]+)$", den_s)
        if re.match(r"^[A-Za-zμΩ°][A-Za-zμΩ°·]*$", num_s) and den_rate_m:
            return [expr(text(num_s), text("/"), text(den_s))]
        # 数学分式（分子剥括号；分母可含变量/数字，递归解析）
        return [frac(expr(*parse_math(num_s)), expr(*parse_math(den_s)))]

    # 只剥一整对括号，不能把 (A+B)×(C+D) 的首尾括号误作一对。
    if spec.startswith("(") and next(_top_groups(spec), None) == (0, len(spec)):
        return parse_math(spec[1:-1])

    # 3) 显式上下标：v_1 / v_1^2 / m/s^2（_x ^x 后紧跟字母数字，禁止歧义）
    m = re.match(r"^([A-Za-z0-9μΩ°]+)_([A-Za-z0-9\u4e00-\u9fa5]+)\^(-?[A-Za-z0-9]+)$", spec)
    if m:
        return [ssubsup(text(m.group(1)), text(m.group(2)), text(m.group(3)))]
    m = re.match(r"^([A-Za-z0-9μΩ°]+)_([A-Za-z0-9\u4e00-\u9fa5]+)$", spec)
    if m:
        return [ssub(text(m.group(1)), text(m.group(2)))]
    m = re.match(r"^([A-Za-z0-9μΩ°]+)\^(-?[A-Za-z0-9]+)$", spec)
    if m:
        return [ssup(text(m.group(1)), text(m.group(2)))]

    # 4) 仅兼容旧数字后缀。线段 ab、单位 min 等连续字母原样保留。
    m = _UNIT_SUFFIX_RE.fullmatch(spec)
    if m:
        return [_unit_ssub_or_ssup(m.group(1), m.group(2))]

    # 5) 兼容旧格式双数字后缀：v12 → v₁²（物理卷 √(v₁²+v₂²) 语境；其他卷面须显式改写）
    m = re.match(r"^([A-Za-zμΩ°]+)(\d)(\d)$", spec)
    if m:
        print(f"  ⚠ 歧义公式 [{spec}] 按 {m.group(1)}_{m.group(2)}² 启发式处理，"
              f"请核对（规范写法 {m.group(1)}_{m.group(2)}^{m.group(3)}）", file=sys.stderr)
        return [ssubsup(text(m.group(1)), text(m.group(2)), text(m.group(3)))]

    # 6) 内嵌 √ 切分 + 上下标兜底：整串统一扫描——√ 段递归解析，
    #    文本段也走 inline_subsup（防 "x1:√2" 这类前缀上下标在切分时丢失）
    pieces = []
    pos = 0
    for rm in re.finditer(r"√(?:\([^()]*\)|[0-9A-Za-zμΩ°]+)", spec):
        if rm.start() > pos:
            pieces.extend(inline_subsup(spec[pos:rm.start()]))
        pieces.extend(parse_math(rm.group(0)))
        pos = rm.end()
    if pos < len(spec):
        pieces.extend(inline_subsup(spec[pos:]))
    if pieces:
        return pieces

    # 7) 兜底：内嵌上下标扫描（v1+v2 / x1:x2 / v12+v22 整段），纯文本原样进 oMath
    return inline_subsup(spec)


def math_tokens(spec: str) -> list:
    """公式标记内容 → OMML 片段列表（整串结构化解析，parse_math 已含内嵌√/上下标兜底）。"""
    return parse_math(spec)
