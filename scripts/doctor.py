"""只读核对本机生产依赖。无需创建作业或启动 Office。"""
import argparse
from importlib.metadata import PackageNotFoundError, version
import os
from pathlib import Path
import shutil
import sys

from run import COMMANDS, SCRIPTS, TOOLS


def files(root, names):
    missing = [str(root / name) for name in names if not (root / name).is_file()]
    if missing:
        raise FileNotFoundError("缺少 " + "、".join(missing))
    return root


def packages():
    issues = []
    for line in (SCRIPTS / "requirements.txt").read_text(encoding="utf8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, expected = line.split("==")
        try:
            actual = version(name)
        except PackageNotFoundError:
            actual = "未安装"
        if actual != expected:
            issues.append(f"{line}（当前 {actual}）")
    if issues:
        raise ValueError("、".join(issues))
    return sys.executable


def office():
    import winreg
    for prog in PROGRAMS:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\CLSID") as key:
                if winreg.QueryValue(key, ""):
                    return prog
        except FileNotFoundError:
            continue
    raise FileNotFoundError("未注册 " + " / ".join(PROGRAMS))


PROGRAMS = ("KWPS.Application",)


def layout():
    from shared.paper_rules import RULE_FILE, RULES
    from layout.plan_pagination import _find_pwsh
    from build_editions import build
    files(SCRIPTS, ["layout/render_wps.ps1"])
    if not shutil.which(_find_pwsh()):
        raise FileNotFoundError(f"找不到 PowerShell，请检查 {TOOLS / 'runtimes/pwsh'}")
    if not callable(build):
        raise ValueError("制卷入口 build_editions.build 不可用")
    if not RULES["pagination"]["keep_question_together"]:
        raise ValueError(f"缺少分页规则 {RULE_FILE}")
    return RULE_FILE


def models():
    root = Path(os.getenv("PADDLE_PDX_CACHE_HOME") or TOOLS / "models/paddlex") / "official_models"
    # 对应固定版本的全页 OCR、裁图及工作页识别配置。
    names = ("PP-DocLayoutV2", "PP-LCNet_x1_0_doc_ori", "UVDoc",
             "PP-OCRv4_server_det", "PP-OCRv4_server_rec",
             "PP-OCRv6_medium_det", "PP-OCRv6_medium_rec")
    return files(root, (f"{name}/inference.{ext}" for name in names
                        for ext in ("yml", "json", "pdiparams")))


CHECKS = [
    ("命令入口", lambda: files(SCRIPTS, COMMANDS.values())),
    ("DocumentKit 依赖", packages),
    ("排版规则与导出脚本", layout),
    ("Office 注册", office),
    ("OCR 与版面模型 PADDLE_PDX_CACHE_HOME", models),
]


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    failed = 0
    for label, check in CHECKS:
        try:
            print(f"[通过] {label}  {check()}")
        except Exception as exc:
            failed += 1
            print(f"[失败] {label}  {exc}", file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
