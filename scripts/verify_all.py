#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""复查单份干净题面。双版制卷复用检查函数，在 build_editions 汇总四关。

退出码：0=全部 PASS；1=存在未豁免失败；2=仅存在 WAIVED（禁止宣称全部通过）。
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from checks.check_crop_manifest import final_figures

SCRIPT_DIR = Path(__file__).resolve().parent
FAILURE_MARKERS = ("[失败]", "[错误]", "[不一致]")
WAIVABLE_CHECKS = {"crop_risks"}
GATES = ("输入裁图", "OMML 公式", "排版", "总门禁")


def check(name, script, arguments, reference=False):
    return {"name": name, "script": script, "arguments": arguments, "reference": reference}


def input_checks(figures, crop_manifest=None, no_ocr=False, cache=None):
    checks = []
    if crop_manifest:
        checks.append(check("crop_manifest", "check_crop_manifest.py", [str(figures), str(crop_manifest)]))
    crop_args = [str(figures)]
    if no_ocr:
        crop_args.append("--no-ocr")
    elif cache:
        crop_args.extend(["--ocr-cache", str(cache)])
    if final_figures(Path(figures)):
        checks.append(check("crop_risks", "check_crops.py", crop_args))
    return checks


def build_checks(args) -> list:
    # 独立运行只验题面。双版制卷在各自阶段复用这些检查，不重复跑题图和分页。
    checks = input_checks(args.figures, args.crop_manifest, args.no_ocr)
    checks.extend([
        check("formulas", "check_formulas_all.py", [args.docx]),
        check("formula_match", "check_formulas_match.py", [args.annotation, args.docx, "--figures", args.figures]),
        check("embedded_images", "verify_docx.py", [args.docx, args.figures, "--annotation", args.annotation]),
    ])
    # Full verification always binds the rendered PDF to the exact DOCX.
    proof = Path(args.docx).with_suffix(".pages.json")
    pagination = [args.pdf, "--docx", args.docx, "--proof", str(proof)]
    checks.extend([
        check("pagination", "check_pagination.py", pagination),
        check("units_reference", "check_units.py", [args.docx], reference=True),
    ])
    if args.baseline:
        checks.append(check("regression", "regress_compare.py", [args.baseline, args.docx]))
    return checks


def load_waivers(path) -> list:
    if not path:
        return []
    with open(path, encoding="utf-8") as file_obj:
        data = json.load(file_obj)
    if not isinstance(data, list):
        raise ValueError("waivers 必须是 JSON 数组")
    return data


def valid_waiver(waiver, check_name, failure_line) -> bool:
    evidence = waiver.get("evidence", "")
    return (waiver.get("check") in WAIVABLE_CHECKS
            and waiver.get("check") == check_name
            and bool(waiver.get("target"))
            and waiver["target"] in failure_line
            and bool(waiver.get("reason"))
            and bool(evidence)
            and Path(evidence).is_file())


def classify_result(spec, returncode, output, waivers):
    if returncode == 0:
        return ("REFERENCE" if spec["reference"] else "PASS"), [], []
    failure_lines = [line for line in output.splitlines()
                     if any(marker in line for marker in FAILURE_MARKERS)]
    if not failure_lines:
        return "FAIL", ["进程非零但没有可豁免的结构化失败行"], []
    unmatched = []
    used = []
    for line in failure_lines:
        matches = [waiver for waiver in waivers if valid_waiver(waiver, spec["name"], line)]
        if matches:
            used.extend(matches)
        else:
            unmatched.append(line)
    if unmatched:
        return "FAIL", unmatched, used
    return "WAIVED", [], used


def run_check(spec, waivers) -> dict:
    command = [sys.executable, str(SCRIPT_DIR / "run.py"), spec["script"], *spec["arguments"]]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(command, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, check=False)
    output = (completed.stdout or "") + (completed.stderr or "")
    status, unmatched, used = classify_result(spec, completed.returncode, output, waivers)
    print(f"\n===== {spec['name']} ({spec['script']}) =====\n{output.rstrip()}")
    return {
        **spec,
        "returncode": completed.returncode,
        "status": status,
        "unmatched_failures": unmatched,
        "waivers": used,
        "output": output,
    }


def write_report(path: Path, results: list, overall: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "overall": overall,
        "all_passed": overall == "PASS",
        "results": results,
    }
    with open(path, "w", encoding="utf-8", newline="\n") as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)
        file_obj.write("\n")


def parse_args():
    parser = argparse.ArgumentParser(description="单独复查干净题面，双版总门禁由 build_editions 执行")
    parser.add_argument("docx")
    parser.add_argument("--annotation", required=True)
    parser.add_argument("--figures", required=True)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--report", required=True, help="机器可读 JSON 验收报告")
    parser.add_argument("--crop-manifest", help="review_crop 生成的 figures_manifest.json")
    parser.add_argument("--require-review", action="store_true",
                        help="扫描卷必须提供并验证 crop manifest")
    parser.add_argument("--waivers", help="人工豁免 JSON；每条须含 check/target/reason/evidence")
    parser.add_argument("--baseline", help="可选：旧 docx，启用文本流+图片精确回归")
    parser.add_argument("--no-ocr", action="store_true", help="裁图风险扫描不跑 OCR")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report_path = Path(args.report).resolve()
    if args.require_review and not args.crop_manifest:
        message = "--require-review 必须同时提供 --crop-manifest"
        result = {"name": "crop_review_policy", "status": "FAIL", "returncode": 1,
                  "output": f"[错误] {message}", "unmatched_failures": [message], "waivers": []}
        write_report(report_path, [result], "FAIL")
        print(f"[错误] {message}\n报告: {report_path}", file=sys.stderr)
        return 1
    try:
        waivers = load_waivers(args.waivers)
        results = [run_check(spec, waivers) for spec in build_checks(args)]
    except Exception as exc:
        print(f"[错误] 单份题面复查失败: {exc}", file=sys.stderr)
        return 1

    statuses = {result["status"] for result in results}
    overall = "FAIL" if "FAIL" in statuses else ("WAIVED" if "WAIVED" in statuses else "PASS")
    write_report(report_path, results, overall)
    print("\n===== 单份题面复查 =====")
    for result in results:
        print(f"{result['status']:9s} {result['name']:20s} 子进程退出码={result['returncode']}")
    print(f"报告: {report_path}")
    if overall == "PASS":
        print("结果: 全部 PASS")
        return 0
    if overall == "WAIVED":
        print("结果: WAIVED——存在人工豁免，禁止宣称全部通过；无人值守流程仍应停止")
        return 2
    print("结果: FAIL——存在未豁免失败，禁止交付")
    return 1


if __name__ == "__main__":
    sys.exit(main())
