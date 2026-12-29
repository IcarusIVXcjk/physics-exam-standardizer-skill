"""先根据教师答案计算留白尺寸，卡面只接收作答任务与尺寸。"""
from pathlib import Path
import math
import re

from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from layout import annotation, elements
from layout.writing_space import size_tasks
from layout.style import BODY_SIZE, CARD, HEADER_SIZE

TRIAL = CARD["trial_defaults"]
GRID = CARD["choice_grid"]


def tasks(q, spec):
    labels = [m[0].translate(str.maketrans("()", "（）")) for line in q.raw_lines
              if (m := annotation.SUBQ_RE.match(line))]
    blanks = sum(len(annotation.BLANK_RUN_RE.findall(line)) for line in q.raw_lines)
    responses = spec.get("responses")
    if q.kind == "choice" and responses is None and any(
            isinstance(line, str) and re.search("理由|解释|原因|依据", line) for line in q.tail):
        if not blanks:
            responses = [{"type": "reason"}]
    if responses is None:
        if blanks or any(re.search(r"画出|作图|连线|填表|描点|连接实物|说明理由|写出理由", line)
                         for line in q.raw_lines):
            raise ValueError(f"{q.num} 需明确填空单位、说理或作图任务")
        if q.kind == "choice":
            return []
        responses = [{"type": "work", "label": label}
                     for label in labels] or [{"type": "work"}]
    if not isinstance(responses, list) or not responses:
        raise ValueError(f"{q.num} 作答区为空")
    actual = [x.get("label", "") for x in responses]
    ordered = [label for i, label in enumerate(actual) if not i or actual[i-1] != label]
    if labels and ordered != labels:
        raise ValueError(f"{q.num} 小问号与答题卡不一致，原题 {labels}")
    count = 0
    for item in responses:
        kind = item.get("type")
        if kind == "blank":
            units = item.get("units")
            if not isinstance(units, list) or not units or not all(isinstance(u, str) for u in units):
                raise ValueError(f"{q.num} 每个空须指定单位，无单位填空字符串")
            count += len(units)
        elif kind in ("draw", "table"):
            if not item.get("file"):
                raise ValueError(f"{q.num} 缺空白图表")
        elif kind in ("work", "reason"):
            if not 12 <= item.get("mm", TRIAL["unspecified_mm"]) <= 230:
                raise ValueError(f"{q.num} 书写区高度超出范围")
        else:
            raise ValueError(f"{q.num} 未知作答类型 {kind}")
    if blanks and count != blanks:
        raise ValueError(f"{q.num} 题面 {blanks} 空，卡面 {count} 空")
    if any("理由" in line for line in q.tail if isinstance(line, str)) and not any(
            x["type"] in ("reason", "work", "blank") for x in responses):
        raise ValueError(f"{q.num} 缺说理区")
    return size_tasks(q.num, responses, spec, labels, q.kind == "choice")


def paragraph(doc, text, *, bold=True, size=BODY_SIZE):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    elements.add_marked_text(p, text, size, bold=bold)
    return p


def grid(doc, rows, cols):
    table = doc.add_table(rows=rows, cols=cols)
    table.style = "Table Grid"
    table.autofit = False
    for row in table.rows:
        elements.set_row_cant_split(row)
    return table


def choice_grid(doc, numbers):
    cols = math.ceil(len(numbers) / math.ceil(len(numbers) / GRID["max_per_row"]))
    for i in range(0, len(numbers), cols):
        group = numbers[i:i+cols]
        table = grid(doc, 2, len(group) + 1)
        for row_index, row in enumerate(table.rows):
            row.height = Mm(GRID["header_mm"] if row_index == 0 else GRID["answer_mm"])
            for j, cell in enumerate(row.cells):
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.keep_with_next = row_index == 0
                value = ("题号", "答案")[row_index] if not j else ("" if row_index else group[j-1])
                if value:
                    elements.add_text_runs(p, value, BODY_SIZE, True)
        if i + cols < len(numbers):
            doc.add_paragraph().paragraph_format.space_after = Pt(0)


def check_choice_grid(nodes, plan):
    """从卡首逐格回读，遇到第一道非选择题作答区即停止。"""
    expected = [no for no, (choice, _) in plan.items() if choice]
    actual = []
    for node in nodes:
        if any(b.get(qn("w:name"), "").startswith("ExamSpace") for b in node.iter(qn("w:bookmarkStart"))):
            break
        if node.tag != qn("w:tbl"):
            continue
        rows = [r.findall(qn("w:tc")) for r in node.findall(qn("w:tr"))]
        def content(cell):
            return "".join(t.text or "" for t in cell.iter(qn("w:t"))).strip()
        if (len(rows) != 2 or len(rows[0]) < 2 or len(rows[0]) != len(rows[1])
                or [content(r[0]) for r in rows] != ["题号", "答案"]):
            raise ValueError("选择题答题格行列或表头不符")
        for head, blank in zip(rows[0][1:], rows[1][1:]):
            actual.append(content(head))
            if content(blank) or blank.xpath(".//m:oMath | .//w:drawing | .//w:pict | .//w:sym"):
                raise ValueError(f"学生答题卡第 {actual[-1]} 题答案格未留空")
    if actual != expected:
        raise ValueError(f"答题卡选择题号不符，预期 {expected}，实际 {actual}")


def add_task(doc, no, item, assets):
    kind = item["type"]
    show = CARD["print_all_subquestion_numbers"]
    if show is None:
        show = TRIAL["show_subquestion_labels"]
    label = f"第{no}题" + (item.get("label", "") if show else "")
    if kind == "blank":
        p = paragraph(doc, label)
        p.paragraph_format.keep_with_next = False
        p.paragraph_format.keep_together = True
        p.paragraph_format.line_spacing = CARD["blank_line_multiple"]
        rules = CARD["handwriting"]
        indent = Mm(rules["blank_indent_mm"])
        p.paragraph_format.left_indent = indent
        p.paragraph_format.first_line_indent = -indent
        p.paragraph_format.tab_stops.add_tab_stop(indent)
        p.runs[-1].add_tab()
        used = 0
        for unit, (width, lines) in zip(item["units"], item["blank_sizes"], strict=True):
            if used and used + width > rules["blank_row_em"]:
                p.runs[-1].add_break()
                used = 0
            for i in range(lines):
                if i:
                    p.runs[-1].add_break()
                elements.add_text_runs(p, "　" * width, BODY_SIZE)
            elements.add_marked_text(p, unit + "   ", BODY_SIZE)
            used += width + len(unit) + 2
        return
    paragraph(doc, label + ("　说明理由" if kind == "reason" else ""))
    if kind in ("work", "reason"):
        table = grid(doc, 1, 1)
        row = table.rows[0]
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        row.height = Mm(item.get("mm", TRIAL["unspecified_mm"]))
        return
    name = item["file"]
    if Path(name).name != name or not (assets / name).is_file():
        raise ValueError(f"{label} 缺少答题卡专用空白素材 {name}")
    if kind == "table":
        elements.insert_data_table(doc, assets / name)
    else:
        width = item.get("width_mm", CARD["blank_diagram_width_mm"])
        if not 20 <= width <= 170:
            raise ValueError(f"{label} 底图宽度超出范围")
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(assets / name), width=Mm(width))


def append_card(doc, title, plan, assets):
    doc.core_properties.category = "学生版"
    p = paragraph(doc, title + "答题卡", size=HEADER_SIZE)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.page_break_before = True
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:name"), "ExamCard")
    end = OxmlElement("w:bookmarkEnd")
    for el in (start, end):
        el.set(qn("w:id"), "20000")
    p._p.get_or_add_pPr().addnext(start)
    p._p.append(end)
    paragraph(doc, "姓名________________", bold=False)
    choices = [no for no, (choice, _) in plan.items() if choice]
    if choices:
        paragraph(doc, "选择题　请在对应题号下填写选项字母")
        choice_grid(doc, choices)
    for no, (_, items) in plan.items():
        if items:
            start = len(doc.element.body) - 1
            for item in items:
                add_task(doc, no, item, assets)
            elements.mark_question(list(doc.element.body)[start:-1], no, card=True)
