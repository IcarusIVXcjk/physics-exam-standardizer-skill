"""标注输入与 DOCX 可见文字共用的标记检查。只定位，不改写原文。"""
import re


ANSWER_IMAGE = re.compile(r"〔答图([1-9][0-9]*)-([1-9][0-9]*)〕")
_TAG = re.compile(r"\[\[(/?)(公式|题图|表格|待确认|卷头结束)\]\]")
_RESIDUE = re.compile(
    r"\[\[|\]\]|\[/?(?:公式|题图|表格|待确认|卷头结束)\]|[〔【［\[]\s*答图"
    r"|\\(?:[()[\]]|[a-zA-Z]+)"
    r"|\$+|\x60+|\*\*[^*\n]+\*\*|~~[^~\n]+~~|!?\[[^\]]*\]\([^)]+\)|^\s*#{1,6}\s+"
)
_PRICE = re.compile(r"\$\s*\d+(?:,\d{3})*(?:\.\d+)?(?![\dA-Za-z_$^]|\.\d|\s*[+−×÷=/]|\s+[a-zA-Z]+/)")


def marker_errors(line, *, allowed=(), math_dollars=()):
    """输入仅允许指定类型的非空成对标记。成品默认不允许任何标记。"""
    errors = []

    def issue(pos, message):
        snippet = line[max(0, pos - 14):pos + 22]
        errors.append(f"第{pos + 1}列 {message}，附近 {snippet!r}")

    opened = None
    end = 0
    for match in _RESIDUE.finditer(line):
        pos = match.start()
        if pos < end:
            continue
        image = ANSWER_IMAGE.match(line, pos)
        if image and "答图" in allowed and not opened:
            end = image.end()
            continue
        tag = _TAG.match(line, pos)
        if tag:
            closing, name = tag.groups()
            end = tag.end()
            if name not in allowed:
                issue(pos, f"不应出现 {tag[0]}")
            elif name == "卷头结束":
                if closing or line.strip() != tag[0]:
                    issue(pos, "卷头结束标记须独占一行")
            elif closing:
                if not opened or opened[2] != name:
                    issue(pos, f"结束标记不匹配 {tag[0]}")
                else:
                    if not line[opened.end():pos].strip():
                        issue(pos, f"{name}内容为空")
                    if name in ("题图", "表格") and line.strip() != line[opened.start():end]:
                        issue(pos, f"{name}标记须独占一行")
                    opened = None
            elif opened:
                issue(pos, f"不能嵌套 {tag[0]}")
            else:
                opened = tag
            continue
        # 普通文字中的美元标价保留。公式内部的美元符和孤立的尾符一律报错。
        if match[0] == "$" and not opened and pos not in math_dollars and _PRICE.match(line, pos):
            continue
        issue(pos, f"标记残留 {match[0]!r}")
    if opened:
        issue(opened.start(), f"{opened[0]} 未闭合")
    return errors
