"""标准化程序与共享排版规则的连接点。只读取规则，避免导入文档和 OCR 依赖。"""
import json
from pathlib import Path

RULE_FILE = Path(__file__).resolve().parents[2] / "layout" / "paper-layout.json"
RULES = json.loads(RULE_FILE.read_text(encoding="utf-8"))
if RULES["id"] != "physics-exam-paper" or RULES["scope"] != "print-docx":
    raise ValueError(f"请核对双版 DOCX 排版规则 {RULE_FILE}")
UNIT_SYMBOLS = frozenset(RULES["math"]["unit_symbols"])


def keep_questions_together(doc):
    """版本随文档保存。未标记的历史卷与干净题面沿用严格检查。"""
    edition = {"教师版": "teacher", "学生版": "student"}.get(doc.core_properties.category, "clean")
    return RULES["pagination"]["keep_question_together"][edition]
