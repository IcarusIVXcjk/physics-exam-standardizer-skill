"""把已核准的逐问答案换算成手写尺寸。只传递档位、行数和高度。"""
from collections import defaultdict
import math
import re
import unicodedata

from layout.style import BODY_SIZE, BODY_W_CM, CARD
from shared.markers import ANSWER_IMAGE

RULE = CARD["handwriting"]
DEFAULT = CARD["trial_defaults"]
EM_MM = BODY_SIZE * 25.4 / 72
PITCH = RULE["character_mm"] * RULE["reserve_factor"]
PART = re.compile(r"[（(]([0-9一二三四五六七八九十]+)[）)]")
FORMULA = re.compile(r"\[\[公式\]\](.*?)\[\[/公式\]\]", re.S)


def _parts(text, labels):
    text = ANSWER_IMAGE.sub("", text)
    if not labels:
        return {"": text.strip()}
    # 避免把公式中的 (1)/(2) 当作小问。按出现顺序严格核对，不能错配。
    clean = FORMULA.sub(lambda m: " " * len(m[0]), text)
    matches = list(PART.finditer(clean))
    if [f"（{m[1]}）" for m in matches] != labels:
        return {}
    return {label: text[m.end():matches[i+1].start() if i+1 < len(matches) else len(text)].strip()
            for i, (label, m) in enumerate(zip(labels, matches))}


def _width(text):
    visible = FORMULA.sub(lambda m: re.sub(r"[_^]", "", m[1]), text)
    return sum(1 if unicodedata.east_asian_width(c) in "WF" else 0.6
               for c in visible if not c.isspace())


def _blank(text):
    step, row = RULE["blank_step_em"], RULE["blank_row_em"]
    need = max(step, math.ceil(_width(text) * PITCH / EM_MM / step) * step)
    return min(need, row), math.ceil(need / row)


def _split_blanks(text, count):
    if count == 1:
        return [text]
    # 普通空格可能是数值和单位之间的空格。仅按明确的分隔符配对。
    for sep in (r"[\t　\n]+", r"[；;]+", r" {2,}"):
        fields = [s.strip() for s in re.split(sep, text) if s.strip()]
        if len(fields) == count:
            return fields
    return []


def _lines(text):
    usable = BODY_W_CM * 10 - 10
    total = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        total += math.ceil(_width(line) * PITCH / usable)
        # 上下分式多留一行，普通单位斜杠不加高。
        total += sum(")/(" in expr for expr in FORMULA.findall(line))
    return total


def _height(answer, process, reason, numbered):
    minimum = DEFAULT["reason_mm"] if reason else RULE["work_min_mm"]
    if not process and (not answer or (not reason and _width(answer) < 10)):
        minimum = DEFAULT["reason_mm" if reason else
                          "subquestion_mm" if numbered else "whole_question_mm"]
    # 解析往往已经包含结果，取两者较长者并预留一行收尾。
    lines = max(_lines(answer), _lines(process))
    return max(minimum, (lines + 1) * RULE["line_mm"])


def size_tasks(number, tasks, spec, labels, choice):
    """保留人工高度。无法逐空或逐问对齐时不猜答案归属，标记复核。"""
    answers = _parts(spec.get("answer", ""), labels)
    explanations = _parts(spec.get("explanation") or "", labels)
    result = [dict(task) for task in tasks]
    grouped = defaultdict(list)
    for task in result:
        grouped[task.get("label", "")].append(task)
    for label, group in grouped.items():
        answer = answers.get(label, "")
        process = explanations.get(label, "")
        count = sum(len(t["units"]) for t in group if t["type"] == "blank")
        if count:
            fields = _split_blanks(answer, count)
            sizes = iter(_blank(s) for s in fields)
        for task in group:
            kind = task["type"]
            if kind == "blank":
                if not fields or not answer:
                    task["review_size"] = True
                    task["blank_sizes"] = [_blank("")] * len(task["units"])
                else:
                    task["blank_sizes"] = [next(sizes) for _ in task["units"]]
            elif kind in ("reason", "work") and "mm" not in task:
                if choice:
                    # 不把全部干扰项分析算作学生的说理任务。
                    selected = spec.get("option_analysis", {})
                    process = process or "\n".join(ANSWER_IMAGE.sub("", selected.get(c, "")) for c in answer)
                if not answer or (not process and labels and spec.get("explanation")):
                    task["review_size"] = True
                task["mm"] = _height(answer, process, kind == "reason", bool(label))
                if task["mm"] > 230:
                    raise ValueError(f"第{number}题{label}估算书写区超过 230 mm，请复核作答任务或指定高度")
    return result
