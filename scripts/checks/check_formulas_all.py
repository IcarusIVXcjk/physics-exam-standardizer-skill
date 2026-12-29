#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
check_formulas_all.py —— 公式检查：一条命令跑完公式关卡全部机器硬校验

按顺序运行公式验收四件套：
  1) check_plain_formulas  公式必须 OMML（禁裸下标、Unicode 上下标和斜杠分式）
  2) check_units_style     单位斜杠写法（禁上下分式单位）
  3) check_simplified      全文简体
  4) verify_docx_structure oMath 结构/空 run/选项 ABCD 完整性
输出汇总表：每个子校验的退出码 + 违规摘要 + 总退出码（任一不过整体不过）。

用法:
    ./scripts/run.ps1 check_formulas_all <docx路径>

退出码:
    0 = 四件套全部通过，公式检查完成
    1 = 至少一个子校验未过（汇总表逐项列出，定位到环节针对性修，改完重跑本总闸）
"""
import argparse
import subprocess
import sys
from pathlib import Path

# 公式验收核心四件套（顺序固定：格式 → 单位写法 → 简体 → 结构）
GATE_SCRIPTS = [
    "check_plain_formulas.py",
    "check_units_style.py",
    "check_simplified.py",
    "verify_docx_structure.py",
]


def run_one(script: str, docx: str) -> tuple:
    """运行单个验收脚本，返回 (脚本名, 退出码, 输出尾部摘要)。"""
    proc = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "run.py"), script, docx],
                          capture_output=True)
    raw = proc.stdout + proc.stderr
    try:
        out = raw.decode("utf-8")
    except UnicodeDecodeError:
        out = raw.decode("gbk", errors="replace")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    # 保留全部违规位置，尤其是同一套卷子中多道题重复出现的标记错误。
    tail = (lines if proc.returncode else lines[-4:]) or ["(无输出)"]
    return script, proc.returncode, "\n".join(tail)


def main() -> int:
    ap = argparse.ArgumentParser(description="公式验收总闸（全部机器硬校验一次跑完）")
    ap.add_argument("docx", help="待验收 docx 路径")
    args = ap.parse_args()

    results = [run_one(s, args.docx) for s in GATE_SCRIPTS]

    print(f"公式验收总闸 | {args.docx}")
    print("-" * 60)
    failed = 0
    for name, code, tail in results:
        mark = "通过" if code == 0 else f"违规({code})"
        failed += 1 if code != 0 else 0
        print(f"[{mark}] {name}")
        for ln in tail.splitlines():
            print(f"    {ln}")
    print("-" * 60)
    if failed == 0:
        print("公式验收四件套全部通过。")
        return 0
    print(f"共 {failed} 项未过：定位到对应环节针对性修改后重跑本总闸（不整卷重来）。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
