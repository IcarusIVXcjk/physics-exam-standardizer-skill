#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
OMML 原生公式构造函数（Word/WPS 通用），支持嵌套组合。

背景：理科卷里大量公式是嵌套结构（分式分子里带下标、根号里带分式、
上标作用于右括号等），旧版函数只接受字符串、只能构造单层公式，
复杂公式只能手搓 XML。本版新增"片段构造器"层：每个构造器返回一段
可再嵌入其他构造器的 XML 片段，任意嵌套。

用法（嵌套示例）：
    add_math(p, frac(expr(text('('), ssub('v', '1'), text('+'),
                        ssub('v', '2'), ssup(text(')'), '2')),
                     text('2')))
    # 渲染为 (v₁+v₂)²/2

兼容性：add_plain / add_sub / add_sup / add_subsup / add_frac /
add_sqrt / add_rad 签名与旧版完全一致，旧调用方无需改动。
"""
from docx.oxml import parse_xml
from shared.docx_common import M_NS


# ---------- 基础 ----------

def _esc(s: str) -> str:
    """XML 文本转义，防止数学文本里的 & < > 破坏 OMML 结构。"""
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _piece(x) -> str:
    """把输入规范为 OMML 片段：普通字符串按文本处理，构造器产物直接透传。

    约定：所有片段构造器的返回值都以 '<m:' 开头（文本节点 m:r 也是），
    普通数学文本不会以 '<m:' 开头，据此区分两种输入。
    """
    if isinstance(x, str):
        if x.lstrip().startswith('<m:'):
            return x
        return text(x)
    return str(x)


def text(s: str) -> str:
    """普通文本片段（m:r），可作 base / num / den / e 等任意子元素。

    xml:space="preserve" 必须加：Word 默认折叠 XML 空白，不带 preserve 的
    数学文本首尾/连续空格会被吞（如 "v = 5 m" 里的间隔）。
    """
    return f'<m:r xmlns:m="{M_NS}"><m:t xml:space="preserve">{_esc(s)}</m:t></m:r>'


def expr(*parts) -> str:
    """把多个片段合并成一段公式体（文本与嵌套结构可混排）。"""
    return ''.join(_piece(p) for p in parts)


# ---------- 嵌套结构构造器（返回片段，可互相嵌套）----------

def ssub(base, sub) -> str:
    """下标结构：base_sub。base/sub 可为文本或任意片段。"""
    return f'<m:sSub><m:e>{_piece(base)}</m:e><m:sub>{_piece(sub)}</m:sub></m:sSub>'


def ssup(base, sup) -> str:
    """上标结构：base^sup。"""
    return f'<m:sSup><m:e>{_piece(base)}</m:e><m:sup>{_piece(sup)}</m:sup></m:sSup>'


def ssubsup(base, sub, sup) -> str:
    """上下标同存结构。"""
    return (f'<m:sSubSup><m:e>{_piece(base)}</m:e>'
            f'<m:sub>{_piece(sub)}</m:sub><m:sup>{_piece(sup)}</m:sup></m:sSubSup>')


def frac(num, den) -> str:
    """分式结构：num/den。num/den 可为文本或任意片段（分子套下标等）。"""
    return f'<m:f><m:num>{_piece(num)}</m:num><m:den>{_piece(den)}</m:den></m:f>'


def sqrt(content) -> str:
    """平方根结构：√content。content 可为文本或任意片段。"""
    return f'<m:rad><m:deg/><m:e>{_piece(content)}</m:e></m:rad>'


def rad(degree, content) -> str:
    """n 次根式结构：degree 为根指数，可为文本或片段。"""
    return f'<m:rad><m:deg>{_piece(degree)}</m:deg><m:e>{_piece(content)}</m:e></m:rad>'


# ---------- 追加到段落 ----------

def add_math(paragraph, *parts) -> None:
    """把一个或多个片段（文本/嵌套公式）包成 m:oMath 追加到段落。"""
    body = expr(*parts)
    paragraph._p.append(parse_xml(f'<m:oMath xmlns:m="{M_NS}">{body}</m:oMath>'))


# ---------- 旧 API 兼容（签名不变） ----------

def add_plain(paragraph, text_: str) -> None:
    """插入普通公式文本（希腊字母、运算符等）。"""
    add_math(paragraph, text(text_))


def add_sub(paragraph, base: str, sub: str) -> None:
    """下标：base_sub，例如 v_1。"""
    add_math(paragraph, ssub(text(base), text(sub)))


def add_sup(paragraph, base: str, sup: str) -> None:
    """上标：base^sup，例如 v^2。"""
    add_math(paragraph, ssup(text(base), text(sup)))


def add_subsup(paragraph, base: str, sub: str, sup: str) -> None:
    """上下标同时存在。"""
    add_math(paragraph, ssubsup(text(base), text(sub), text(sup)))


def add_frac(paragraph, num: str, den: str) -> None:
    """分式：num / den。"""
    add_math(paragraph, frac(text(num), text(den)))


def add_sqrt(paragraph, content: str) -> None:
    """平方根。"""
    add_math(paragraph, sqrt(text(content)))


def add_rad(paragraph, degree: str, content: str) -> None:
    """n 次根式：degree 为根指数。"""
    add_math(paragraph, rad(text(degree), text(content)))
