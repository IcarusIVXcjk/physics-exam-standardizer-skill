"""组合整卷正文与教师答案，并提供单卷生成命令。"""
import argparse
import re
import sys
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt
from layout.annotation import HEADER_BODY_MARK_RE, parse_annotation
from layout.elements import add_answer, add_keep_next, add_marked_text, mark_question
from layout.questions import add_big_question, add_choice, add_plain_question
from layout.style import (
    BODY_FONT, BODY_W_CM, FIG_ROW_MIN_COUNT, HEADER_SIZE, BODY_SIZE, MARGINS_MM, TYPE, PAGE_H_CM, PAGE_W_CM,
)
from pathlib import Path
from shared.markers import ANSWER_IMAGE
from shared.paper_rules import keep_questions_together


def add_section_par(doc, sec_text: str, page_break: bool = False) -> None:
    """分节说明段（加粗）。page_break=True 时用段前分页（不用 add_section——
    python-docx 分节符在表格后会产生额外空段，且分节符易在 WPS 渲染出怪页）。"""
    par = doc.add_paragraph()
    if page_break:
        par.paragraph_format.page_break_before = True
    par.paragraph_format.space_before = Pt(6)
    par.paragraph_format.space_after = Pt(4)
    add_keep_next(par)   # 分节标题与紧随的首题同页，防标题孤行留在上一页
    add_marked_text(par, sec_text, TYPE["section_pt"], bold=TYPE["section_bold"])


def build_doc(data: dict, figures_dir: Path, out_path: Path,
              pad_lines: dict, size: float, fig_widths: dict = None,
              no_big_page_break: bool = True, answers=None,
              page_break_set: set = None,
              table_right_cm: float = None,
              fig_row_min: int = FIG_ROW_MIN_COUNT) -> None:
    if pad_lines:
        raise ValueError("正文不再预留答题空间")
    doc = Document()
    if answers is not None:
        doc.core_properties.category = "教师版"
    keep_whole = keep_questions_together(doc)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(PAGE_W_CM), Cm(PAGE_H_CM)
    for side in ("top", "bottom", "left", "right"):
        setattr(sec, side + "_margin", Mm(MARGINS_MM[side]))
    style = doc.styles["Normal"]
    style.font.name = BODY_FONT
    style.font.size = Pt(size)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    # 卷头全部输出（不数行数截断）：[[卷头结束]] 前的行全在此，居中输出。
    # 字号按内容特征分层（不按行数——每份卷子卷头行数不一样）：
    #   标题行（绝密/校名/考试名等）→ HEADER_SIZE（unify_fonts 依"字号>正文"归 title）；
    #   正文行（注意事项/命题/审核/满分/本试卷共 等特征词）→ 正文字号（归 body），
    #   且从命中特征词的行起**连同后续所有卷头行**都按正文处理（"注意事项："后面的
    #   "2.答案写在答题卡上"这类无特征词内容行跟着走正文，不逐条枚举）。
    # 纯规则零 AI，任何卷子不用改脚本。
    header_as_body = False
    for line in data["header"]:
        par = doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.space_after = Pt(2)
        if HEADER_BODY_MARK_RE.search(line):
            header_as_body = True
        add_marked_text(par, line, size if header_as_body else HEADER_SIZE)

    # 大题区（17+）段前分页（page_break_before）：首个大题的分节说明段分页；
    # 无分节说明则大题题号段自身分页。不用 add_section，防 python-docx 产生空段/怪页。
    big_started = False
    for q in data["questions"]:
        qno_num = re.match(r"^\d{1,2}", q.num).group(0)  # 指定分页 以纯数字题号作 key
        is_first_big = q.kind == "big" and not big_started
        if q.kind == "big":
            big_started = True
        # 分页判定：显式 --page-break-before 指定（最高优先，AI 验收兜底）>
        # 默认大题紧排；调用方可显式要求分页。
        break_page = (qno_num in (page_break_set or set())) \
            or (is_first_big and not no_big_page_break)
        if q.section_before:
            for title in q.section_before.splitlines():
                add_section_par(doc, title, page_break=break_page)
                break_page = False
        start = len(doc.element.body) - 1
        if q.kind == "big":
            add_big_question(doc, q, size,
                             page_break=break_page and not q.section_before,
                             fig_widths=fig_widths,
                             fig_row_min=fig_row_min)
        elif q.kind == "plain":
            add_plain_question(doc, q, size, page_break=break_page, fig_widths=fig_widths)
        else:
            add_choice(doc, q, size, fig_widths=fig_widths, page_break=break_page,
                       table_right_cm=table_right_cm, fig_row_min=fig_row_min)

        mark_question(list(doc.element.body)[start:-1], qno_num, keep_whole=keep_whole)
        if answers is not None:
            value = answers[qno_num]
            last = doc.element.body[-2]
            # 仅在共用图左侧本来就有一行余量时插入短答案，长答案独立随文流动。
            if (q.kind == "big" and last.tag == qn("w:tbl") and len(value) <= 22
                    and "\n" not in value and "[[" not in value and not ANSWER_IMAGE.search(value)
                    and last.xpath("./w:tr/w:tc[2]//a:blip")):
                table = doc.tables[-1]
                cell = table.cell(0, 0)
                width = cell.width.pt - 12
                lines = sum(max(1, int(len(p.text)*size/width)+1) for p in cell.paragraphs)
                height = doc.inline_shapes[-1].height.pt
                if (len(value)+6)*size < width and (lines+1)*(size*1.6+3) < height:
                    p = cell.add_paragraph()
                    p.paragraph_format.space_after = Pt(0)
                    add_marked_text(p, "【参考答案】", size, bold=True)
                    add_marked_text(p, value, size)
                    continue
            add_answer(doc, value, size, data.get("answer_images"))
    doc.save(str(out_path))
    print(f"已生成: {out_path}  （{len(data['questions'])} 题）")


# ---------- 主流程 ----------

def main() -> int:
    ap = argparse.ArgumentParser(description="标注.txt → docx 通用生成器（公式转换）")
    ap.add_argument("annotation", help="AI 标注落盘的标注.txt 路径")
    ap.add_argument("--out", required=True, help="输出 docx 路径")
    ap.add_argument("--figures", required=True, help="题图目录（[[题图]] 相对该目录解析）")
    ap.add_argument("--font-size", type=float, default=BODY_SIZE, help="正文/公式字号 pt（默认 %(default)s）")
    ap.add_argument("--no-big-page-break", action="store_true", default=True,
                    help="保留已有调用方式。默认紧排，大题不再强制另起页。")
    ap.add_argument("--fig-width-cm", default="",
                    help="单图宽度覆盖，逗号分隔 图名:厘米（如 3_fig01.png:12.5；替代 picsize 临时脚本；"
                         "带图选择题超右列自动钳制）")
    ap.add_argument("--fig-table-right-cm", type=float, default=None,
                    help="单图选择题右栏宽度 cm，默认按图文估算。放不下时单独排图。")
    ap.add_argument("--fig-row-min", type=int, default=FIG_ROW_MIN_COUNT,
                    help=f"连续题图数达到此值即横排一行：选择题放题干下、选项按无图版式排在其后，"
                         f"大题插在原连续图位置（默认 {FIG_ROW_MIN_COUNT}；设成大于题图数的值即恢复旧版式）")
    ap.add_argument("--page-break-before", default="",
                    help="指定这些题整题从新页开始（逗号分隔题号，如 6；卷头压缩/改版后选择题表格被拆页的验收兜底，替代临时写脚本）")
    args = ap.parse_args()
    if args.fig_table_right_cm is not None and not 1 < args.fig_table_right_cm < BODY_W_CM - 2:
        ap.error("--fig-table-right-cm 须为左右两栏留出有效空间")
    if args.fig_row_min < 1:
        ap.error("--fig-row-min 必须 ≥1（0 会产生空图行）")

    ann_path = Path(args.annotation)
    try:
        data = parse_annotation(ann_path, Path(args.figures))
    except ValueError as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1

    if not data["questions"]:
        print("[错误] 标注.txt 里没解析出任何题块，检查题号行格式（单独一行 1. / 17.（12分）/"
              "13.题块内含（1）小问）", file=sys.stderr)
        return 1

    fig_widths = {}
    if args.fig_width_cm:
        for item in args.fig_width_cm.split(","):
            name, _, w = item.partition(":")
            fig_widths[name.strip()] = float(w)
    page_break_set = {s.strip() for s in args.page_break_before.split(",")} if args.page_break_before else set()

    build_doc(data, Path(args.figures), Path(args.out),
              {}, args.font_size,
              fig_widths=fig_widths, no_big_page_break=args.no_big_page_break,
              page_break_set=page_break_set,
              table_right_cm=args.fig_table_right_cm, fig_row_min=args.fig_row_min)
    return 0


if __name__ == "__main__":
    sys.exit(main())
