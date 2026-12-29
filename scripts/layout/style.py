"""将共用规则中的毫米、磅和倍数转换为 DOCX 生成器所用的参数。"""
from shared.paper_rules import RULES

PAGE = RULES["page"]
TYPE = RULES["type"]
FIGURES = RULES["figures"]
CARD = RULES["answer_sheet"]
PAGE_W_CM = PAGE["width_mm"] / 10
PAGE_H_CM = PAGE["height_mm"] / 10
MARGINS_MM = PAGE["margins_mm"]
BODY_W_CM = (PAGE["width_mm"] - MARGINS_MM["left"] - MARGINS_MM["right"]) / 10
BODY_FONT = TYPE["font_zh"]
BODY_SIZE = TYPE["body_pt"]
HEADER_SIZE = TYPE["title_pt"]
OPT_TABLE_W_CM = RULES["choice"]["option_column_mm"] / 10
SIDE_LAYOUT = FIGURES["side_layout"]
FREE_PIC_WIDTH_CM = FIGURES["standalone_max_width_mm"] / 10
FREE_PIC_HEIGHT_MAX_CM = FIGURES["standalone_max_height_mm"] / 10
FIG_ROW_MIN_COUNT = FIGURES["row_min_count"]
FIG_ROW_HEIGHT_MAX_CM = FIGURES["row_max_height_mm"] / 10
NATIVE_DISPLAY_DPI = FIGURES["native_display_dpi"]
