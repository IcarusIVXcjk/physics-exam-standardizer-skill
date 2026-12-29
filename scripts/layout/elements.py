"""构建段落、图片、表格和分页书签。"""
import re
from copy import deepcopy
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from shared.docx_common import M_NS
from shared.markers import ANSWER_IMAGE
from layout.annotation import BLANK_RUN_RE, BLANK_SPLIT_RE, FORMULA_RE
from layout.formulas import math_tokens, parse_math
from layout.style import BODY_FONT, FREE_PIC_HEIGHT_MAX_CM, FREE_PIC_WIDTH_CM, NATIVE_DISPLAY_DPI
from layout.omml_helpers import add_math, expr, text
from pathlib import Path


# ---------- 段落与版式工具 ----------

def set_run_font(run, size: float, bold: bool = False) -> None:
    """宋体 + 字号 + 加粗 + eastAsia 字体同步（WPS 下宋体中文必需 eastAsia）。"""
    run.font.name = BODY_FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), BODY_FONT)


def add_text_runs(par, text: str, size: float, bold: bool = False) -> None:
    """普通文本切段写入：连续全角空格（填空答题线）单独成 run 并加下划线，其余正常。"""
    for piece in BLANK_SPLIT_RE.split(text):
        if not piece:
            continue
        run = par.add_run(piece)
        set_run_font(run, size, bold)
        if BLANK_RUN_RE.fullmatch(piece):
            run.font.underline = True


def add_marked_text(par, text_with_marks: str, size: float, bold: bool = False) -> None:
    """按 [[公式]]/[[待确认]] 标记切段写段：文本 run + 公式 oMath 交错，填空全角空格自动加下划线。"""
    pos = 0
    for m in FORMULA_RE.finditer(text_with_marks):
        if m.start() > pos:
            add_text_runs(par, text_with_marks[pos:m.start()], size, bold)
        add_math(par, *math_tokens(m.group(1)))
        pos = m.end()
    if pos < len(text_with_marks):
        add_text_runs(par, text_with_marks[pos:], size, bold)



def add_keep_next(par) -> None:
    par.paragraph_format.keep_with_next = True


def add_keep_lines(par) -> None:
    ppr = par._p.get_or_add_pPr()
    kl = OxmlElement("w:keepLines")
    ppr.append(kl)


def hide_table_borders(table) -> None:
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        borders.append(el)
    tblpr.append(borders)


def set_row_cant_split(row) -> None:
    trpr = row._tr.get_or_add_trPr()
    cs = OxmlElement("w:cantSplit")
    trpr.append(cs)


def natural_width_cm(path: Path) -> float:
    """图按自然显示密度折算的原生宽度（cm）：低分辨率图原生尺寸偏小，
    不会被强行放大；高分辨率图原生尺寸偏大，再交给宽/高上限封顶。"""
    from PIL import Image
    with Image.open(path) as im:
        w_px, _ = im.size
    return w_px / NATIVE_DISPLAY_DPI * 2.54


def clamp_figure_width(path: Path, max_w_cm: float, max_h_cm: float) -> float:
    """最终图宽 = min(自然宽, 宽上限, 高上限反推宽)。保持宽高比、只缩放不拉伸。"""
    return min(natural_width_cm(path), max_w_cm,
               width_for_height_limit(path, max_h_cm))


def add_picture_sized(par, path: Path, max_w_cm: float) -> None:
    """按宽等比缩放插图（只缩放不拉伸，保持宽高比——题图插入纪律）。
    调用方已把高上限反推进 max_w_cm，这里再用自然宽钳制，禁止放大低分辨率图。"""
    from PIL import Image
    with Image.open(path) as im:
        w_px, h_px = im.size
    width_cm = min(natural_width_cm(path), max_w_cm)
    height_cm = width_cm * h_px / w_px
    run = par.add_run()
    run.add_picture(str(path), width=Cm(width_cm), height=Cm(height_cm))


# 表格单元格内"字母/(单位)"复合单位（revs/(kW·h)）：单元格内转原生 OMML
TABLE_CELL_UNIT_RE = re.compile(r"([A-Za-z]+)/\(([A-Za-zμΩ°℃·0-9^]+)\)")
# 全角减号（单位表头里的"上标负号"，如 cm·s－1）在数字前归一为显式上标符
CELL_EXP_MINUS_RE = re.compile(r"－(?=\d)")


def make_cell_text_run(rpr_template, txt: str):
    """带 rPr 模板的 w:r（保留原表格字体），写入文本 txt。"""
    r = OxmlElement("w:r")
    if rpr_template is not None:
        r.append(deepcopy(rpr_template))
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = txt
    r.append(t)
    return r


def convert_table_cell_units(tbl_element) -> None:
    """表格单元格内的复合单位（revs/(kW·h)）转原生 OMML，其余文本保留。

    只处理整段内命中"字母/(单位)"的段落；保留首个 run 的 rPr 作字体模板，
    清空原 run 后按"前缀文本 + oMath + 后缀文本"重建。
    """
    for p_el in tbl_element.findall(".//" + qn("w:p")):
        full = "".join(t.text or "" for t in p_el.findall(".//" + qn("w:t")))
        full = CELL_EXP_MINUS_RE.sub("^", full)
        m = TABLE_CELL_UNIT_RE.search(full)
        if not m:
            continue
        rpr_template = None
        first_r = p_el.find(qn("w:r"))
        if first_r is not None:
            rpr = first_r.find(qn("w:rPr"))
            if rpr is not None:
                rpr_template = deepcopy(rpr)
        for r in p_el.findall(qn("w:r")):
            p_el.remove(r)
        pre, post = full[:m.start()], full[m.end():]
        if pre:
            p_el.append(make_cell_text_run(rpr_template, pre))
        num, inner = m.group(1), m.group(2)
        omath_xml = (f'<m:oMath xmlns:m="{M_NS}">'
                     + text(num) + text("/") + text("(")
                     + expr(*parse_math(inner)) + text(")") + "</m:oMath>")
        p_el.append(parse_xml(omath_xml))
        if post:
            p_el.append(make_cell_text_run(rpr_template, post))


def insert_data_table(doc, snippet_path: Path) -> None:
    """深拷贝表格片段里的数据表插入正文（构建顺序即正确位置）。

    片段只含一张表，深拷贝 w:tbl 保留原边框与列宽；数据表无图片关系，
    不涉及 rId 跨文档引用。单元格内复合单位转原生 OMML 后再插入。
    """
    snippet = Document(str(snippet_path))
    if len(snippet.tables) != 1 or snippet.tables[0]._tbl.xpath(".//w:drawing|.//w:pict|.//w:hyperlink"):
        raise ValueError(f"请单独提供一张不含外部关系的数据表 {snippet_path}")
    tbl_copy = deepcopy(snippet.tables[0]._tbl)
    convert_table_cell_units(tbl_copy)
    doc.element.body.insert(-1, tbl_copy)


def add_stem_blocks(doc, start_par, q: "Question", size: float):
    """按顺序写题干块：文本进当前段，遇表格块插入并新建续行段。"""
    par = start_par
    for block in q.stem:
        if isinstance(block, tuple):
            if block[0] == "IMG":
                add_free_pic(doc, block[1], size)
            else:
                insert_data_table(doc, block[1])
            par = doc.add_paragraph()
            par.paragraph_format.space_after = Pt(3)
            add_keep_next(par)
        else:
            add_marked_text(par, block, size)
    return par


def add_tail_blocks(doc, q: "Question", size: float) -> None:
    """选项表格后的块：文本逐段直出，表格块插入，均不并入选项表。"""
    for block in q.tail:
        if isinstance(block, tuple) and block[0] == "TBL":
            insert_data_table(doc, block[1])
            continue
        tail_par = doc.add_paragraph()
        tail_par.paragraph_format.space_after = Pt(2)
        add_keep_lines(tail_par)
        add_marked_text(tail_par, block, size)


def width_for_height_limit(path: Path, height_cm: float) -> float:
    """按"图高上限"反推允许的图宽（保持宽高比）：width = height × w_px / h_px。

    带图选择题"图高≈7 行选项（≈3cm）"约束由它实现——只限高不限宽，横图宽、
    竖图窄都按各自宽高比自适应；超扁横图由右列宽钳制（add_choice）兜底。
    """
    from PIL import Image
    with Image.open(path) as im:
        w_px, h_px = im.size
    if h_px <= 0:
        return height_cm
    return height_cm * w_px / h_px


def add_free_pic(doc, path: Path, size: float, width_cm: float = FREE_PIC_WIDTH_CM,
                 keep_next: bool = True) -> None:
    """大题自由插图：居中、keepNext（插图与后文同页）。width_cm 可被 --fig-width-cm 覆盖
    （大图挤页时的缩图微调，替代临时写 picsize 脚本）。keep_next=False 时图为题块链尾，
    仅锁行内——填空题配图后不再绑定下一题，防 keepNext 跨题链把整串推下页。"""
    from PIL import Image
    with Image.open(path) as im:
        w_px, h_px = im.size
    width_cm = clamp_figure_width(path, width_cm, FREE_PIC_HEIGHT_MAX_CM)
    height_cm = width_cm * h_px / w_px
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if keep_next:
        add_keep_next(par)
    else:
        add_keep_lines(par)
    par.paragraph_format.space_after = Pt(4)
    run = par.add_run()
    run.add_picture(str(path), width=Cm(width_cm), height=Cm(height_cm))
    _ = size  # 图片无字体


def mark_question(nodes, number, *, card=False, keep_whole=True):
    """两版都标记题首题尾，仅学生卷、答题区和干净题面串联各段。"""
    from docx.text.paragraph import Paragraph
    paragraphs = [p for node in nodes for p in node.iter(qn("w:p"))]
    for node in nodes:
        for row in node.iter(qn("w:tr")):
            prop = row.get_or_add_trPr()
            if keep_whole and prop.find(qn("w:cantSplit")) is None:
                prop.append(OxmlElement("w:cantSplit"))
    for p in paragraphs:
        fmt = Paragraph(p, None).paragraph_format
        fmt.keep_together = keep_whole
        fmt.keep_with_next = keep_whole and p is not paragraphs[-1]
    # WPS 以末行各单元格的首段决定是否继续串到下一题。
    if nodes[-1].tag == qn("w:tbl"):
        for p in nodes[-1].xpath("./w:tr[last()]//w:p"):
            Paragraph(p, None).paragraph_format.keep_with_next = False
    start = OxmlElement("w:bookmarkStart")
    end = OxmlElement("w:bookmarkEnd")
    start.set(qn("w:name"), ("ExamSpace" if card else "ExamQ") + number)
    for tag in (start, end):
        tag.set(qn("w:id"), str((30000 if card else 10000) + int(number)))
    paragraphs[0].get_or_add_pPr().addnext(start)
    paragraphs[-1].append(end)


def add_answer(doc, value, size, images=None):
    lines = value.strip().splitlines()
    for i, line in enumerate(lines):
        standalone = ANSWER_IMAGE.fullmatch(line.strip())
        if standalone:
            if not i:
                heading = doc.add_paragraph()
                add_marked_text(heading, "【参考答案】", size, bold=True)
                add_keep_next(heading)
            add_free_pic(doc, images[standalone[0]], size, keep_next=False)
            continue
        par = doc.add_paragraph()
        par.paragraph_format.keep_together = False
        # 选择题首行随第一项解析，独行答图随引导文字，不绑定下一题。
        par.paragraph_format.keep_with_next = i + 1 < len(lines) and bool(
            (not i and re.fullmatch(r"[A-D]+", line)) or ANSWER_IMAGE.fullmatch(lines[i+1].strip()))
        par.paragraph_format.space_after = Pt(2)
        if not i:
            add_marked_text(par, "【参考答案】", size, bold=True)
        start = 0
        for ref in ANSWER_IMAGE.finditer(line):
            add_marked_text(par, line[start:ref.start()], size)
            path = images[ref[0]]
            add_picture_sized(par, path, clamp_figure_width(path, 6.5, FREE_PIC_HEIGHT_MAX_CM))
            start = ref.end()
        add_marked_text(par, line[start:], size)
