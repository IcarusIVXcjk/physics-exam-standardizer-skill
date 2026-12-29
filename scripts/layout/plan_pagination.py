"""WPS 实测题首和题尾。教师版自然续排，学生版及干净题面遇到跨页题时整题移页并复测。"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from checks.check_pagination import check, digest, marks
from shared.paper_rules import keep_questions_together


def _find_pwsh():
    tools = Path(os.environ.get("TOOLS_HOME") or os.environ.get("AI_TOOLS_HOME") or r"D:\Tools")
    candidate = tools / "runtimes" / "pwsh" / "pwsh.exe"
    if candidate.is_file():
        return str(candidate)
    return shutil.which("pwsh") or shutil.which("powershell.exe") or "powershell.exe"


def render(file, pdf):
    script = Path(__file__).with_name("render_wps.ps1")
    with tempfile.TemporaryDirectory(dir=pdf.parent) as temp:
        target = Path(temp) / "proof.pdf"
        run = subprocess.run([_find_pwsh(), "-NoProfile", "-NonInteractive", "-STA",
                              "-File", str(script), str(file.resolve()), str(target)],
                             capture_output=True, encoding="utf-8", errors="replace", timeout=150)
        if run.returncode or not target.exists():
            raise RuntimeError("WPS 导出失败 " + (run.stderr or run.stdout)[-900:])
        target.replace(pdf)
    return {name: [int(a), int(b)] for name, a, b in
            re.findall(r"^(Exam\w+) (\d+) (\d+)\s*$", run.stdout, re.M)}


def paginate(file, *, adjust=False):
    file = Path(file)
    doc = Document(file)
    expected = marks(doc)
    keep_whole = keep_questions_together(doc)
    if not expected or len(set(expected)) != len(expected):
        raise ValueError("需要生成器写入的整题书签，不能凭行数猜分页")
    pdf = file.with_suffix(".pdf")
    proof = file.with_suffix(".pages.json")
    forced = set()
    while True:
        pages = render(file, pdf)
        if set(expected) != set(pages):
            raise ValueError("WPS 未返回全部书签页码")
        split = next((k for k in expected if (keep_whole or not k.startswith("ExamQ"))
                      and pages[k][0] != pages[k][1]), None)
        if not split:
            break
        if not adjust or split in forced:
            a, b = pages[split]
            raise ValueError(f"{split} 在第 {a}–{b} 页。请检查超高图表、长题干和小问，禁止拆题交付")
        # 一次只处理首个断点，后续题可能随之前移或后移。
        mark = next(x for x in doc.element.body.iter(qn("w:bookmarkStart"))
                    if x.get(qn("w:name")) == split)
        p = mark.getparent()
        prev = p.getprevious()
        while prev is not None and prev.tag == qn("w:p") and Paragraph(prev, doc).paragraph_format.keep_with_next:
            p = prev
            prev = p.getprevious()
        Paragraph(p, doc).paragraph_format.page_break_before = True
        forced.add(split)
        doc.save(file)
    proof.write_text(json.dumps({"docx": digest(file), "pdf": digest(pdf), "pages": pages},
                                indent=2), encoding="utf8")
    check(pdf, file, proof)
    return pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--adjust", action="store_true", help="调整学生版或干净题面的整题分页。教师版始终自然续排")
    paginate(**vars(parser.parse_args()))
