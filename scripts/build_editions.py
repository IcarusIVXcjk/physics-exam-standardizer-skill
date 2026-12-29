"""从已核对的标注与逐题答案，在新批次中编排、实测并验收两版 DOCX。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn

from layout.style import BODY_SIZE
from layout.answer_sheet import append_card, check_choice_grid, tasks
from verify_all import GATES, check, input_checks, run_check
from intake.docx_extract import compare_inventory
from checks.check_pagination import digest, check_print_layout
from checks.check_crop_manifest import final_figures
from checks.fidelity import compare, image_token, source_text, visible
from layout import annotation as notation, answer_images, gen_docx
from layout.plan_pagination import marks, paginate
from shared.markers import ANSWER_IMAGE, marker_errors


def run(script, *args):
    result = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve().with_name("run.py")), script, *map(str, args)],
                            capture_output=True, encoding="utf8", errors="replace")
    if result.returncode:
        raise ValueError(f"{script} 检查失败\n{result.stdout[-1500:]}\n{result.stderr[-500:]}")


def choice_answer(q, item, no, mode=None):
    """从作答字母统一生成各项的取舍标记，负向设问也不能把入选等同于说法正确。"""
    letters = [opt[0] for opt in q.opts]
    selected = item["answer"].strip()
    if not selected or any(c not in letters for c in selected) or len(set(selected)) != len(selected):
        raise ValueError(f"第 {no} 题 answer 只填不重复的选项字母，解析放入 option_analysis")
    if mode == "单" and len(selected) != 1:
        raise ValueError(f"第 {no} 题为单选题，只能选一项，收到 {selected}")
    if mode == "多" and len(selected) < 2:
        raise ValueError(f"第 {no} 题为多选题，答案只有 {selected}，请核对题型与答案")
    reasons = item.get("option_analysis")
    if not isinstance(reasons, dict) or set(reasons) != set(letters):
        raise ValueError(f"第 {no} 题须逐项提供 {''.join(letters)} 的 option_analysis，含未选项")
    lines = [selected]
    for letter in letters:
        reason = reasons[letter]
        if not isinstance(reason, str) or reason.strip().strip("。！. ") in (
                "", "略", "同上", "正确", "错误", "对", "错", "应选", "不选", "见解析"):
            raise ValueError(f"第 {no} 题 {letter} 项缺少具体理由")
        verdict = "应选" if letter in selected else "不选"
        lines.append(f"{letter} 项{verdict}。{reason.strip()}")
    return "\n".join(lines)


def read_input(annotation, figures, spec, *, answer_assets=None):
    raw = annotation.read_text("utf-8-sig")
    data = notation.parse_annotation(annotation, figures)
    if notation.HEADER_END_MARK not in raw.splitlines():
        raise ValueError("标注缺卷头结束行")
    if re.search(r"待确认|待核实|【参考答案】|^\s*(参考答案|答案|解析)\s*[:：]", raw, re.M):
        raise ValueError("干净题面中含答案或待核标记")
    info = json.loads(spec.read_text("utf-8-sig"))
    title = info["title"].strip()
    if issues := marker_errors(title):
        raise ValueError("卷名 title " + "\n".join(issues))
    if not title or re.search(r'[/\\:*?"<>|\x00-\x1f]', title) or title in (".", ".."):
        raise ValueError("卷名不能为空或包含文件名禁用字符，请填写完整卷名")
    questions = info["questions"]
    numbers = [q.num.split(".")[0] for q in data["questions"]]
    if not numbers or set(numbers) != set(questions):
        raise ValueError(f"逐题答案与题号不符 {set(numbers) ^ set(questions)}")
    plan, answers = {}, {}
    errors, markers = [], []
    mode = None
    for q, no in zip(data["questions"], numbers):
        item = questions[no]
        if "figure_count" in item:
            count = item["figure_count"]
            if q.kind != "choice" or not q.figs or type(count) is not int or count < len(q.figs):
                raise ValueError(f"第 {no} 题 figure_count 须为选择题共用子图数，且不能少于共用题图文件数")
            q.figure_count = count
        # 仅信明确的分节标题。混合选择题不根据答案倒推题型。
        if q.section_before:
            heading = q.section_before.splitlines()[-1]
            match = re.match(r"^[一二三四五六七八九十]+[、．.]\s*([单多])(?:项)?选(?:择)?题", heading)
            mode = match[1] if match and not re.search("单选.*多选|单项.*多项|不定项", heading) else None
        answer = choice_answer(q, item, no, mode) if q.kind == "choice" else item["answer"].strip()
        if not answer:
            raise ValueError(f"第 {no} 题缺少答案")
        if item.get("explanation"):
            answer += "\n" + item["explanation"].strip()
        if (item["answer"].strip().rstrip("。") in ("见下图", "如图所示")
                and not ANSWER_IMAGE.search(answer)):
            raise ValueError(f"第 {no} 题缺少答案图引用，请在答案中写明〔答图{no}-1〕")
        if not item.get("source", "").strip() or re.search(r"待确认|待核|【参考答案】", answer):
            raise ValueError(f"第 {no} 题答案或出处未核准")
        plan[no] = (q.kind == "choice", tasks(q, item))
        # 保留 JSON 中的原始字段、行列与选项号，避免合并答案后丢失定位信息。
        fields = {"answer": item["answer"]}
        if q.kind == "choice":
            fields.update({f"option_analysis.{k}": v for k, v in item["option_analysis"].items()})
        if isinstance(item.get("explanation"), str):
            fields["explanation"] = item["explanation"]
        for i, task in enumerate(plan[no][1]):
            if task.get("label"):
                fields[f"responses[{i}].label"] = task["label"]
            if task["type"] == "blank":
                for j, unit in enumerate(task["units"]):
                    fields[f"responses[{i}].units[{j}]"] = unit
        for field, text in fields.items():
            allowed = ("公式", "答图")
            if field.startswith("responses["):
                allowed = () if field.endswith(".label") else ("公式",)
            for ln, line in enumerate(text.splitlines(), 1):
                markers.extend(f"第 {no} 题 {field} 第{ln}行 {error}"
                               for error in marker_errors(line, allowed=allowed))
            errors.extend(notation.subscript_errors(text, f"第 {no} 题 {field}"))
        answers[no] = answer
    if markers:
        raise ValueError("\n".join(markers))
    notation.require_marked_subscripts(errors)
    data["answer_images"] = answer_images.collect(answers, answer_assets or spec.parent / "答案图")
    return data, title, plan, answers, info.get("figure_width_cm", {})


def check_no_answer_images(file, hashes):
    """检查整份文件，包括答题卡、页眉和未引用的媒体。"""
    if not hashes:
        return
    with ZipFile(file) as package:
        for name in package.namelist():
            if name.startswith("word/media/") and sha256(package.read(name)).hexdigest() in hashes:
                raise ValueError(f"{file.name} 混入教师答案图，请核对题图和答题卡底图")


def validate_edition(file, annotation, figures, plan, title, answers=None):
    doc = Document(file)
    expected = ["ExamQ" + no for no in plan]
    if answers is None:
        expected.append("ExamCard")
        expected.extend("ExamSpace" + no for no, (_, items) in plan.items() if items)
    if marks(doc) != expected:
        raise ValueError("题号或答题卡书签不一致")
    body = doc.element.body
    if answers is None:
        card = next(i for i, node in enumerate(body)
                    if any(m.get(qn("w:name")) == "ExamCard" for m in node.iter(qn("w:bookmarkStart"))))
        sheet = "".join(visible(node, doc) for node in body[card:])
        if not sheet.startswith(title + "答题卡姓名") or re.search(
                r"【参考答案】|参考答案[:：]|【解析】|待确认", sheet):
            raise ValueError("答题卡标题、姓名栏或空白素材异常")
        check_choice_grid(body[card:], plan)
        actual = "".join(visible(node, doc) for node in body[:card])
    else:
        actual = visible(body, doc)
        if title + "答题卡" in actual or actual.count("【参考答案】") != len(plan):
            raise ValueError("教师答案数量或答题卡异常")
    compare(source_text(annotation, figures, answers), actual)


def build(annotation, figures, spec, job, *, crop_manifest=None, require_review=False,
          no_ocr=False, card_assets=None, docx_manifest=None, answer_assets=None):
    if job.exists() and any(job.iterdir()):
        raise ValueError("请指定新批次的空工作目录，避免覆盖已有作业")
    job.mkdir(parents=True, exist_ok=True)
    path = job / "verify_report.json"
    report = {"overall": "FAIL", "all_passed": False, "gates": {}, "results": [], "review": []}
    gates, results = report["gates"], report["results"]

    def execute(step):
        result = run_check(step, [])
        results.append(result)
        report["review"].extend(line for line in result["output"].splitlines() if line.startswith("[提示]"))
        if result["status"] not in ("PASS", "REFERENCE"):
            raise ValueError(f"{step['name']} 检查失败\n{result['output'][-1200:]}")

    try:
        stage = GATES[0]
        initial = (digest(annotation), digest(spec))
        answer_assets = answer_assets or spec.parent / "答案图"
        card_assets = card_assets or spec.parent
        data, title, plan, answers, widths = read_input(annotation, figures, spec, answer_assets=answer_assets)
        images = data["answer_images"]
        image_hashes = {p.name: digest(p) for p in images.values()}
        solution_digests = set(image_hashes.values())
        report["answer_images"] = image_hashes
        # 原标记供排版，验收另从原始图片生成按题、按位置比对的预期内容。
        expected_answers = {
            no: ANSWER_IMAGE.sub(lambda m: image_token(images[m[0]].read_bytes()), answer)
            for no, answer in answers.items()
        }
        for no, (_, items) in plan.items():
            if any(t["type"] == "draw" for t in items) and not ANSWER_IMAGE.search(answers[no]):
                report["review"].append(f"第{no}题有作图任务但没有教师答案图，请核实文字答案是否完整")
            for task in items:
                if solution_digests and task["type"] == "draw":
                    name = task["file"]
                    if Path(name).name == name and digest(card_assets / name) in solution_digests:
                        raise ValueError(f"第 {no} 题的答题卡底图与教师答案图相同")
                if task.get("review_size"):
                    report["review"].append(
                        f"第{no}题{task.get('label', '')}答案或解析未能逐项对齐，请复核答题卡留白")
        if require_review and not crop_manifest:
            raise ValueError("扫描卷缺题图来源核对清单")
        figures_seen = {p.name: digest(p) for p in final_figures(figures)}
        for name, checksum in figures_seen.items():
            if checksum in solution_digests:
                raise ValueError(f"题图 {name} 与教师答案图相同，请核对原卷")
        names = {Path(m[1]).name for line in annotation.read_text("utf-8-sig").splitlines()
                 if (m := notation.FIG_TAG_RE.match(line.strip()))}
        if names != set(figures_seen):
            raise ValueError(f"标注与题图目录不一致 {names ^ set(figures_seen)}")
        if docx_manifest:
            report["review"].extend(compare_inventory(docx_manifest, annotation, figures_seen))
        for step in input_checks(figures, crop_manifest, no_ocr, job.parent / "题图OCR缓存"):
            execute(step)
        testing = bool(figures_seen and no_ocr)
        report.update(annotation_sha256=initial[0], spec_sha256=initial[1], figures=figures_seen,
                      crop_ocr=not no_ocr if figures_seen else None)
        gates[stage] = "TEST" if testing else "PASS"

        stage = GATES[1]
        clean = job / "试卷.docx"
        teacher, student = (job / f"{title}（{role}版）.docx" for role in ("教师", "学生"))
        files = (clean, teacher, student)
        for file in files:
            gen_docx.build_doc(data, figures, file, {}, BODY_SIZE, fig_widths=widths,
                               answers=answers if file == teacher else None)
            run("unify_fonts.py", file)
            if file == student:
                doc = Document(file)
                append_card(doc, title, plan, card_assets)
                doc.save(file)
            execute(check("formulas", "check_formulas_all.py", [str(file)]))
        execute(check("formula_match", "check_formulas_match.py", [str(annotation), str(clean), "--figures", str(figures)]))
        execute(check("units_reference", "check_units.py", [str(clean)], reference=True))
        gates[stage] = "PASS"

        stage = GATES[2]
        pages, hashes = {}, {}
        for file in files:
            pages[file.name] = paginate(file, adjust=True)
            hashes[file.name] = digest(file)
            for note in check_print_layout(file):
                report["review"].append(f"{file.name} {note}")
        report["pages"] = pages
        gates[stage] = "PASS"

        stage = GATES[3]
        # 三份正文各自对照同一标注，教师版额外对照随题答案，卡面单独逐格检查。
        execute(check("embedded_images", "verify_docx.py", [str(clean), str(figures), "--annotation", str(annotation)]))
        validate_edition(teacher, annotation, figures, plan, title, expected_answers)
        validate_edition(student, annotation, figures, plan, title)
        for file in (clean, student):
            check_no_answer_images(file, solution_digests)
        current_images = answer_images.collect(answers, answer_assets)
        if image_hashes != {p.name: digest(p) for p in current_images.values()}:
            raise ValueError("制卷期间答案图已变化")
        if initial != (digest(annotation), digest(spec)) or figures_seen != {p.name: digest(p) for p in final_figures(figures)}:
            raise ValueError("制卷期间标注、答案或题图已变化")
        if any(digest(f) != hashes[f.name] for f in files):
            raise ValueError("分页后文档已变化")
        if not all(gates.get(k) == "PASS" for k in GATES[:3]) and not testing:
            raise ValueError("前三关检查记录不完整")
        report["editions"] = {f.name: hashes[f.name] for f in (teacher, student)}
        gates[stage] = report["overall"] = "TEST" if testing else "PASS"
        report["all_passed"] = not testing
    except Exception as exc:
        gates[stage] = "FAIL"
        report["error"] = str(exc)
        raise ValueError(f"{stage}未通过。{exc}") from exc
    finally:
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    for note in report["review"]:
        print(f"[复核] {note}")
    print("跳过题图 OCR，仅供测试。" if testing else "四关机器检查通过。核对原卷、答案和校样，报告未消除的疑点。")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("annotation", "figures", "spec", "job"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--card-assets", type=Path)
    parser.add_argument("--answer-assets", type=Path, help="教师答案图目录，默认使用答案清单同级的“答案图”")
    parser.add_argument("--docx-manifest", type=Path, help="DOCX 原卷清单，按图片出现次数对照")
    parser.add_argument("--crop-manifest", type=Path)
    parser.add_argument("--require-review", action="store_true")
    parser.add_argument("--no-ocr", action="store_true", help="仅回归测试，可跳过裁图 OCR 风险扫描")
    try:
        build(**vars(parser.parse_args()))
    except Exception as exc:
        raise SystemExit(f"[失败] {exc}")
