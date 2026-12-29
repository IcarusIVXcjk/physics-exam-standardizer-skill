"""解析标注、卷头、题型和选项。"""
import re
from pathlib import Path
from shared.markers import marker_errors


# ---------- 常量 ----------
SECTION_RE = re.compile(r"^[一二三四五六七八九十]+[、．.]")          # 分节说明：一、/二、/三、
QUESTION_RE = re.compile(r"^(\d{1,2})\.(?!\d)(?:\s*[（(]\d+(?:\.\d+)?\s*分[）)])?")
SUBQ_RE = re.compile(r"^[（(][0-9一二三四五六七八九十]+[）)]")
VOLUME_RE = re.compile(r"^第[ⅠⅡⅢⅣIV一二三四1234]+卷")
OPT_RE = re.compile(r"^[A-D][．.、]")                                 # 选项行：A．A. A、
# 散文枚举（题干里的"A、B两种燃料"）：A、 后紧跟另一个 A-D 字母且其后不是标号
# 分隔符，说明是中文枚举不是选项；只认顿号开头，避免误伤"A.M接a"这类真选项
PROSE_ENUM_RE = re.compile(r"^[A-D]、\s*[A-D](?![、．.])")
FIG_TAG_RE = re.compile(r"^\[\[题图\]\](.+?)\[\[/题图\]\]$")         # [[题图]]path[[/题图]]
TABLE_TAG_RE = re.compile(r"^\[\[表格\]\](.+?)\[\[/表格\]\]$")       # [[表格]]snippet[[/表格]]
FORMULA_RE = re.compile(r"\[\[公式\]\](.*?)\[\[/公式\]\]")           # 公式标记
# 单个下划线连接物理量和脚标。连续横线是答题区，不能把 ab、min 猜成下标。
# 数字与字母分开取，避免吞掉 v_1v_2 中的第二个变量。
BARE_SUBSCRIPT_RE = re.compile(
    r"(?<![A-Za-z])(?:Δ?[A-Za-zΑ-Ωα-ω])_"
    r"(?:\{[A-Za-z0-9Α-Ωα-ω一-鿿]+\}|[0-9]+|[A-Za-zΑ-Ωα-ω]+[0-9]*|[一-鿿])"
)
PENDING_RE = re.compile(r"\[\[待确认\]\](.*?)\[\[/待确认\]\]")       # 占位标记
# 填空答题线：连续全角空格达到该长度即判定为答题线，单独成 run 并加下划线。
# 单个全角空格可能只是正常排版间隔，不判答题线；选择题答案括号 (　　)/（　　）
# 内的空格原卷不带下划线，用 lookaround 排除。
BLANK_SPACE = "\u3000"
BLANK_MIN_LEN = 2
BLANK_RUN_RE = re.compile(rf"(?<![(（]){BLANK_SPACE}{{{BLANK_MIN_LEN},}}(?![)）])")
BLANK_SPLIT_RE = re.compile(rf"((?<![(（]){BLANK_SPACE}{{{BLANK_MIN_LEN},}}(?![)）]))")

HEADER_END_MARK = "[[卷头结束]]"   # 卷头区结束标记（单独一行，之后按题块正常解析）
# 卷头正文行特征词：命中的卷头行走正文字号（不数行数——行数规则每份卷子都不一样，
# 靠内容特征分层任何卷子都自适应；标题行（绝密/校名/考试名等）走 HEADER_SIZE）
HEADER_BODY_MARK_RE = re.compile(
    r"注意事项|命题|审核|满分|考试时间|考试时长|本试卷共|共\s*\d+\s*题|"
    r"班级|姓名|考号|准考证|座位号")


class Question:
    """一道题的解析结果：kind=choice|plain|big，行按类别归组。

    plain = 无选项、无小问的填空题：题干按普通段落直出，不建选项表格、不占大题槽位。
    """

    def __init__(self, num: str, kind: str):
        self.num = num
        self.kind = kind
        self.section_before = None   # 该题前的分节说明（一、/二、/三、），输出时先打印
        self.stem = []
        self.opts = []
        self.tail = []          # 选择题选项表格之后的答题线/说明理由段
        self.option_images = {}
        self.figs = []
        self.figure_count = None  # 选择题共用图中的独立子图数，可由逐题清单核定
        self.subq = []          # 大题小问：[(行号, 文本或None-插图)]

    def choice_figure_count(self):
        """只统计共用题图。图中的物体名称和选项配图不作为子图标签。"""
        if self.figure_count is not None:
            return self.figure_count
        if len(self.figs) != 1:
            return len(self.figs)
        stem = "\n".join(s for s in self.stem if isinstance(s, str))
        labels = re.findall(r"图\s*([甲乙丙丁戊己庚辛壬癸])|图\s*[（(]([a-zA-Z0-9])[）)]", stem)
        return max(1, len(set(labels)))

    def add(self, line: str, figures_dir: Path) -> None:
        table_m = TABLE_TAG_RE.match(line)
        if table_m:
            table_path = Path(figures_dir) / Path(table_m.group(1)).name
            if self.kind == "big":
                self.subq.append(("TBL", table_path))
            elif self.opts:
                self.tail.append(("TBL", table_path))
            else:
                self.stem.append(("TBL", table_path))
            return
        m = FIG_TAG_RE.match(line)
        if m:
            path = Path(figures_dir) / Path(m.group(1)).name
            if self.opts:
                self.option_images.setdefault(len(self.opts) - 1, []).append(path)
                return
            self.figs.append(path)
            if self.kind == "big":
                self.subq.append(("IMG", path))
            return
        if self.kind == "big":
            self.subq.append((line, None))
            return
        if OPT_RE.match(line) and not PROSE_ENUM_RE.match(line):
            self.opts.append(line)  # 保留选项字母和标点。
        elif self.opts:
            # 选项之后的非选项行（如"说明理由：____"答题线）归入 tail，表格后输出
            self.tail.append(line)
        else:
            self.stem.append(line)


def check_annotation_format(path: Path) -> list:
    """返回行号、题号和具体标记错误。草稿允许完整的待确认标记。"""
    bad = []
    location = "卷头"
    header_seen = False
    for ln, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if match := QUESTION_RE.match(line.strip()):
            location = f"第 {match[1]} 题"
        if line.strip() == HEADER_END_MARK:
            if header_seen:
                bad.append((ln, "卷头结束标记重复"))
            header_seen = True
        for error in marker_errors(line, allowed=("公式", "表格", "题图", "待确认", "卷头结束")):
            bad.append((ln, f"{location} {error}"))
    return bad


def subscript_errors(text, location, first_line=1):
    """只查公式标记外的文字。遮住公式时保留原列号和两侧边界。"""
    errors = []
    for line_no, line in enumerate(text.splitlines(), first_line):
        plain = FORMULA_RE.sub(lambda m: "\ufffc" * len(m[0]), line)
        for match in BARE_SUBSCRIPT_RE.finditer(plain):
            errors.append(f"{location} 第{line_no}行第{match.start()+1}列 {match[0]!r}")
    return errors


def require_marked_subscripts(errors):
    if errors:
        raise ValueError(f"共 {len(errors)} 处裸下标，请用原生公式标记（如 [[公式]]t_a[[/公式]]）\n"
                         + "\n".join(errors))


def parse_annotation(path: Path, figures_dir: Path) -> dict:
    """先识别边界，再用整题内容判型。行首小数属于正文，数字开头的题干须与题号隔空格。"""
    bad = check_annotation_format(path)
    if bad:
        raise ValueError("\n".join(f"标注 第{ln}行 {detail}" for ln, detail in bad))
    raw_lines = path.read_text(encoding="utf-8-sig").splitlines()
    cut = next((i for i, s in enumerate(raw_lines, 1) if s.strip(" \t") == HEADER_END_MARK), 0)
    header, sections, blocks, questions = [], [], [], []
    seen = set()
    errors = []
    location = "卷头"
    for ln, original in enumerate(raw_lines, 1):
        line = original.strip(" \t\r")
        if not line.strip() or ln == cut:
            continue
        if ln < cut:
            header.append(line)
            errors.extend(subscript_errors(original, location, ln))
            continue
        match = QUESTION_RE.match(line)
        if SECTION_RE.match(line) or VOLUME_RE.match(line):
            location = "分节标题"
            sections.append(line)
        elif match:
            number = match[1]
            location = f"第 {number} 题"
            if number in seen:
                raise ValueError(f"题号 {number} 重复，请核对题目边界")
            seen.add(number)
            content = line[match.end():].lstrip(" \t")
            blocks.append((match[0], sections, [content] if content else []))
            sections = []
        elif sections:
            sections.append(line)
        elif blocks:
            blocks[-1][2].append(line)
        else:
            header.append(line)
        if not (FIG_TAG_RE.match(line) or TABLE_TAG_RE.match(line)):
            errors.extend(subscript_errors(original, f"{location} 标注", ln))
    require_marked_subscripts(errors)
    if sections:
        raise ValueError("分节标题后没有题目")
    for num, headings, lines in blocks:
        if not lines:
            raise ValueError(f"{num} 缺题面")
        labels = [s[0] for s in lines if OPT_RE.match(s) and not PROSE_ENUM_RE.match(s)]
        if any(SUBQ_RE.match(s) for s in lines):
            kind = "big"
        elif labels:
            if labels != list("ABCD"):
                raise ValueError(f"{num} 选项顺序或数量需复核 {labels}")
            kind = "choice"
        else:
            kind = "big" if "分" in num else "plain"
        q = Question(num, kind)
        q.section_before = "\n".join(headings)
        q.raw_lines = lines
        for line in lines:
            # 图和后续题干交错时，先前题图就在原处排，只有紧靠选项的图进侧栏。
            if (kind != "big" and q.figs and not FIG_TAG_RE.match(line)
                    and not OPT_RE.match(line) and not q.opts):
                q.stem.extend(("IMG", path) for path in q.figs)
                q.figs.clear()
            q.add(line, figures_dir)
        questions.append(q)
    return {"header": header, "questions": questions}
