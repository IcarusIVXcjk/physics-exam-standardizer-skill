"""编排选择题、大题和图文组合。"""
import re
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from layout.annotation import FORMULA_RE, Question, SUBQ_RE
from layout.elements import (
    add_free_pic, add_keep_lines, add_keep_next, add_marked_text, add_picture_sized,
    add_stem_blocks, add_tail_blocks, clamp_figure_width, hide_table_borders,
    insert_data_table, natural_width_cm, set_row_cant_split, width_for_height_limit,
)
from layout.style import (
    BODY_W_CM, FIG_ROW_HEIGHT_MAX_CM, FIG_ROW_MIN_COUNT, FREE_PIC_HEIGHT_MAX_CM,
    FREE_PIC_WIDTH_CM, OPT_TABLE_W_CM, SIDE_LAYOUT, TYPE,
)
from layout.omml_helpers import text
from shared.paper_rules import RULES, keep_questions_together

PURE_OPT_LABEL_RE = re.compile(r"^[A-D][.．、]?$")


def _is_four_image_options(q: Question) -> bool:
    """四个选项均仅有标号且各配一张图时，采用 1×4 单行并排。"""
    if len(q.opts) != 4:
        return False
    return all(
        PURE_OPT_LABEL_RE.match(opt.strip()) and len(q.option_images.get(idx, [])) == 1
        for idx, opt in enumerate(q.opts)
    )


# ---------- 版式输出 ----------

def add_option_grid(doc, q: Question, size: float) -> None:
    """选项表：四纯图选项用一行四列并排；其余用 A/B 一行、C/D 一行无边框两列。"""
    if _is_four_image_options(q):
        table = doc.add_table(rows=1, cols=4)
        table.autofit = False
        hide_table_borders(table)
        set_row_cant_split(table.rows[0])
        col_w = BODY_W_CM / 4
        max_h_cm = RULES.get("choice", {}).get("image_options_max_height_mm", 36) / 10
        for idx, opt in enumerate(q.opts):
            table.columns[idx].width = Cm(col_w)
            cell = table.rows[0].cells[idx]
            cell.width = Cm(col_w)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            par = cell.paragraphs[0]
            par.paragraph_format.space_after = Pt(2)
            add_keep_next(par)
            add_marked_text(par, opt, size)
            path = q.option_images[idx][0]
            pic = cell.add_paragraph()
            pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic.paragraph_format.space_after = Pt(2)
            if q.tail:
                add_keep_next(pic)
            max_w = min(col_w - 0.35, width_for_height_limit(path, max_h_cm))
            add_picture_sized(pic, path, max_w)
        return

    table = doc.add_table(rows=2, cols=2)
    table.autofit = False
    hide_table_borders(table)
    widths = [Cm(OPT_TABLE_W_CM), Cm(OPT_TABLE_W_CM)]
    for i, w in enumerate(widths):
        table.columns[i].width = w
    for row in table.rows:
        set_row_cant_split(row)
    for (r_i, c_i), opt in zip([(0, 0), (0, 1), (1, 0), (1, 1)], q.opts):
        row = table.rows[r_i]
        cell = row.cells[c_i]
        cell.width = widths[c_i]
        par = cell.paragraphs[0]
        par.paragraph_format.space_after = Pt(2)
        if r_i == 0 or q.tail:
            add_keep_next(par)
        add_marked_text(par, opt, size)
        for path in q.option_images.get(r_i * 2 + c_i, []):
            pic = cell.add_paragraph()
            pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_picture_sized(pic, path, OPT_TABLE_W_CM - 0.5)


def add_figure_row(doc, fig_paths: list, fig_widths: dict, height_max_cm: float) -> None:
    """连续多图横排：一行无边框表格，每列一张图居中，列宽 = 正文宽 / 图数。

    选择题与大题共用。每张图受"列宽"与"单图高上限"双重钳制（--fig-width-cm 可再收窄），
    图多时不会被压成细条；图行与下方内容尽量同页（单元格段落 keepNext）。"""
    table = doc.add_table(rows=1, cols=len(fig_paths))
    table.autofit = False
    hide_table_borders(table)
    set_row_cant_split(table.rows[0])
    col_w_cm = BODY_W_CM / len(fig_paths)
    for idx, fig_path in enumerate(fig_paths):
        table.columns[idx].width = Cm(col_w_cm)
        cell = table.rows[0].cells[idx]
        cell.width = Cm(col_w_cm)
        # 底端对齐：各图高矮不一（横图矮、竖图高）时，图注仍落在同一水平线上
        cell.vertical_alignment = WD_ALIGN_VERTICAL.BOTTOM
        par = cell.paragraphs[0]
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.space_after = Pt(2)
        add_keep_next(par)
        requested = (fig_widths or {}).get(fig_path.name, col_w_cm)
        max_w = min(requested, col_w_cm, width_for_height_limit(fig_path, height_max_cm))
        add_picture_sized(par, fig_path, max_w)


def side_layout(lines, path, size, fig_widths=None, column_cm=None, *, big=False):
    """按最长一行及图片比例分配栏宽。容不下清晰图片时返回 None。"""
    rules = SIDE_LAYOUT
    def estimate(line):
        text = FORMULA_RE.sub(r"\1", line)
        units = sum(0.55 if ch.isascii() else 1 for ch in text)
        return units * size * 2.54 / 72

    inset = rules["cell_allowance_mm"] / 10
    longest = max(map(estimate, lines), default=0) + inset
    limit = rules["big_max_column_mm" if big else "max_column_mm"] / 10
    ideal = rules["min_column_mm"] / 10
    # 长文字允许自然换行。右栏不能把左栏挤成窄条。
    right = min(limit, max(ideal, BODY_W_CM - longest))
    requested = (fig_widths or {}).get(path.name)
    if big:
        target = clamp_figure_width(path, FREE_PIC_WIDTH_CM, FREE_PIC_HEIGHT_MAX_CM)
    else:
        height = rules["choice_height_mm"] / 10
        target = clamp_figure_width(path, rules["choice_width_mm"] / 10, height)
    if requested is not None:
        target = min(requested, natural_width_cm(path))
    if column_cm is not None:
        right = column_cm
    else:
        if big and target + inset > right:
            # 长小问可以换行。最多按两行预留文字宽度，优先保持图中标记可读。
            two_lines = (longest - inset) / 2 + inset
            right = max(right, min(limit, BODY_W_CM - two_lines))
        right = min(right, max(ideal, target + inset))
    width = min(target, right - inset)
    if width <= 0 or width < rules["min_fit_ratio"] * target:
        return None
    return right, width


def add_side_panel(doc, lines, path, size, layout, answer=None):
    """单行两列。教师版的长小问或选项允许续页，右图仍为完整的行内图。"""
    right, width = layout
    table = doc.add_table(rows=1, cols=2)
    table.autofit = False
    hide_table_borders(table)
    if keep_questions_together(doc):
        set_row_cant_split(table.rows[0])
    left_cell, image_cell = table.rows[0].cells
    for column, cell, cm in zip(table.columns, (left_cell, image_cell),
                                (BODY_W_CM - right, right)):
        column.width = cell.width = Cm(cm)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    for i, line in enumerate(lines):
        par = left_cell.add_paragraph() if i else left_cell.paragraphs[0]
        par.paragraph_format.space_after = Pt(3 if i + 1 < len(lines) or answer else 0)
        add_keep_lines(par)
        add_marked_text(par, line, size)
    if answer:
        par = left_cell.add_paragraph()
        par.paragraph_format.space_after = Pt(0)
        add_marked_text(par, "【参考答案】", size, bold=True)
        add_marked_text(par, answer, size)
    pic = image_cell.paragraphs[0]
    pic.paragraph_format.line_spacing = 1.0
    pic.paragraph_format.space_after = Pt(0)
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_picture_sized(pic, path, width)
    return table


def side_question_parts(items):
    """只提取全题共用的单图。小问内部插图、数据表、多图不得挪位。"""
    images = [i for i, (tag, _) in enumerate(items) if tag == "IMG"]
    if len(images) != 1 or any(tag in ("IMGS", "TBL") for tag, _ in items):
        return None
    idx = images[0]
    stems = [s for s, _ in items[:idx]]
    questions = [s for s, _ in items[idx + 1:]]
    if not questions or not SUBQ_RE.match(questions[0]):
        return None
    if any(SUBQ_RE.match(s) for s in stems):
        return None
    return stems, items[idx][1], questions


def try_side_question(doc, q, items, size, fig_widths, page_break):
    parts = side_question_parts(items)
    if parts is None:
        return False
    stems, path, questions = parts
    layout = side_layout(questions, path, size, fig_widths, big=True)
    if layout is None:
        return False
    for i, line in enumerate(stems or [""]):
        par = doc.add_paragraph()
        if i == 0:
            par.paragraph_format.page_break_before = page_break
            par.paragraph_format.space_before = Pt(6)
            add_marked_text(par, q.num + " ", size, bold=TYPE["number_bold"])
        par.paragraph_format.space_after = Pt(2)
        add_keep_next(par)
        add_marked_text(par, line, size)
    answer = None
    if questions[-1].startswith("【参考答案】") and questions[-1] != "【参考答案】":
        answer = questions.pop()[len("【参考答案】"):]
    add_side_panel(doc, questions, path, size, layout, answer)
    return True


def add_choice(doc, q: Question, size: float, fig_widths: dict = None,
               page_break: bool = False,
               table_right_cm: float = None,
               fig_row_min: int = FIG_ROW_MIN_COUNT) -> None:
    """P0 选择题：题号+题干同段（题号 run 加粗，与原卷"1. 题干"同行版式一致；
    题块解析边界仍在标注.txt 的题号独立行，生成端合并展示）。

    版式三分支：无图 → A/B 一行 C/D 一行；单图 → 左选项各一行 + 右列放图；
    多图（含单张合图）→ 题干下方放图，再排两行两列选项。
    page_break=True 时题干段段前分页（--page-break-before 指定题整题从新页开始）。
    table_right_cm 为右列宽（--fig-table-right-cm 可调）。"""
    stem_par = doc.add_paragraph()
    if page_break:
        stem_par.paragraph_format.page_break_before = True
    stem_par.paragraph_format.space_after = Pt(3)
    add_keep_next(stem_par)
    add_marked_text(stem_par, q.num + " ", size, bold=TYPE["number_bold"])
    add_stem_blocks(doc, stem_par, q, size)

    if len(q.figs) == 1 and q.choice_figure_count() > 1:
        # 合图保留原始像素与内部顺序，使用整行宽度，不受右侧小栏限制。
        path = q.figs[0]
        width = min(BODY_W_CM, (fig_widths or {}).get(path.name, BODY_W_CM))
        add_free_pic(doc, path, size, width)
        add_option_grid(doc, q, size)
    elif len(q.figs) == 1 and fig_row_min > 1 and not q.option_images:
        path = q.figs[0]
        layout = side_layout(q.opts, path, size, fig_widths, table_right_cm)
        if layout:
            add_side_panel(doc, q.opts, path, size, layout)
        else:
            add_free_pic(doc, path, size, (fig_widths or {}).get(path.name, FREE_PIC_WIDTH_CM))
            add_option_grid(doc, q, size)
    else:
        if q.figs:
            add_figure_row(doc, q.figs, fig_widths, FIG_ROW_HEIGHT_MAX_CM)
        add_option_grid(doc, q, size)

    # 选项表格之后的块（答题线/数据表），逐段直出，不并入选项表
    add_tail_blocks(doc, q, size)


def add_plain_question(doc, q: Question, size: float, page_break: bool = False,
                       fig_widths: dict = None) -> None:
    """填空题（无选项、无小问）：题号+题干同段直出普通段落，不建选项表格、不占大题槽位；
    tail 段（若有）紧随题干之后。fig_widths 支持逐图覆盖自由插图宽。"""
    stem_par = doc.add_paragraph()
    if page_break:
        stem_par.paragraph_format.page_break_before = True
    stem_par.paragraph_format.space_after = Pt(3)
    if q.figs:
        add_keep_next(stem_par)   # 题干与 own 配图同页；图为链尾，不绑下一题
    else:
        add_keep_lines(stem_par)
    add_marked_text(stem_par, q.num + " ", size, bold=TYPE["number_bold"])
    add_stem_blocks(doc, stem_par, q, size)
    for fig_path in q.figs:
        add_free_pic(doc, fig_path, size,
                     (fig_widths or {}).get(fig_path.name, FREE_PIC_WIDTH_CM),
                     keep_next=False)
    add_tail_blocks(doc, q, size)


def group_consecutive_figures(items: list, min_count: int) -> list:
    """把大题中相邻的 IMG 项合成 IMGS 图组；不足阈值的仍逐图纵排。

    只合并原标注中连续出现的题图，中间隔着题干或小问就不合并，避免改变图文对应关系。
    """
    grouped = []
    pending = []

    def flush_pending() -> None:
        if len(pending) >= min_count:
            grouped.append(("IMGS", pending.copy()))
        else:
            grouped.extend(("IMG", path) for path in pending)
        pending.clear()

    for item in items:
        if item[0] == "IMG":
            pending.append(item[1])
            continue
        flush_pending()
        grouped.append(item)
    flush_pending()
    return grouped


def add_big_question(doc, q: Question, size: float,
                     page_break: bool = False, fig_widths: dict = None,
                     fig_row_min: int = FIG_ROW_MIN_COUNT) -> None:
    """共用单图与小问并排，其余题保留图表位置，由版本规则决定是否整题同页。"""
    items = group_consecutive_figures(q.subq, fig_row_min)
    if try_side_question(doc, q, items, size, fig_widths, page_break):
        return
    n = len(items)
    merged = False
    for i, item in enumerate(items):
        if item[0] == "TBL":
            insert_data_table(doc, item[1])
            continue
        if item[0] == "IMGS":
            if not merged:
                stem_par = doc.add_paragraph()
                if page_break:
                    stem_par.paragraph_format.page_break_before = True
                stem_par.paragraph_format.space_before = Pt(6)
                stem_par.paragraph_format.space_after = Pt(3)
                add_keep_next(stem_par)
                add_marked_text(stem_par, q.num, size, bold=True)
                merged = True
            add_figure_row(doc, item[1], fig_widths, FIG_ROW_HEIGHT_MAX_CM)
            continue
        if item[0] == "IMG":
            if not merged:
                stem_par = doc.add_paragraph()
                if page_break:
                    stem_par.paragraph_format.page_break_before = True
                stem_par.paragraph_format.space_before = Pt(6)
                stem_par.paragraph_format.space_after = Pt(3)
                add_keep_next(stem_par)
                add_marked_text(stem_par, q.num, size, bold=True)
                merged = True
            add_free_pic(doc, item[1], size,
                         (fig_widths or {}).get(item[1].name, FREE_PIC_WIDTH_CM))
            continue
        par = doc.add_paragraph()
        if not merged:
            if page_break:
                par.paragraph_format.page_break_before = True
            par.paragraph_format.space_before = Pt(6)
            add_marked_text(par, q.num + " ", size, bold=TYPE["number_bold"])
            merged = True
        par.paragraph_format.space_after = Pt(2)
        if i >= n - 1:
            add_keep_lines(par)
        else:
            add_keep_next(par)           # 小问内部：与下一段（选项/题图）同页
        add_marked_text(par, item[0], size)
    # 防御：大题无内容行时题号独立段保底（保持可读）
    if not merged:
        stem_par = doc.add_paragraph()
        if page_break:
            stem_par.paragraph_format.page_break_before = True
        stem_par.paragraph_format.space_before = Pt(6)
        stem_par.paragraph_format.space_after = Pt(3)
        add_keep_next(stem_par)
        add_marked_text(stem_par, q.num, size, bold=True)
