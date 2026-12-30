"""Read only files in the Git index. Run before publishing, as well as in CI."""
import ast
import struct
from html.parser import HTMLParser
import json
from pathlib import PurePosixPath
import posixpath
import re
import subprocess
from urllib.parse import unquote
import xml.etree.ElementTree as ET


def git(*args):
    return subprocess.check_output(["git", *args])


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def tracked_files():
    files = {}
    for entry in git("ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, oid, stage = meta.split()
        require(mode in (b"100644", b"100755") and stage == b"0",
                "Check file types and merge state before publishing")
        files[name.decode("utf-8")] = oid.decode("ascii")
    return files


class PublicReport(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        require(tag not in {"script", "img", "image", "iframe", "object", "embed",
                            "video", "audio", "form", "foreignobject", "base"},
                "Use only inline explanatory graphics in the public report")
        for key, value in attrs:
            require(not key.startswith("on") and key not in {"src", "srcset", "poster"},
                    "Unexpected active or external content")
            if key == "id":
                require(value and value not in self.ids, "Duplicate or empty report id")
                self.ids.add(value)
            if key.endswith("href"):
                require(value and value.startswith("#"), "Report link is not local")
                self.links.append(value[1:])


files = tracked_files()
previews = {"assets/icon.png", "assets/teacher.png", "assets/student.png", "assets/answer-sheet.png"}
required = {"agents/openai.yaml", "assets/logo.svg", "assets/cover.svg",
            "examples/first-run/try.ps1", "docs/privacy.md", "THIRD_PARTY_NOTICES.md",
            "SKILL.md", "LICENSE", "README.md", "examples/first-run/paper.txt",
            "examples/first-run/answers.json", "docs/benchmark/index.html"} | previews
require(required <= files.keys(), "Missing a public entry point or preview")
private = {"test-references", "测试参考", "待测试", "input", "output", "private",
           ".venv", "__pycache__", "official_models"}
texts = {}
for name, oid in files.items():
    path = PurePosixPath(name)
    require(not private.intersection(part.casefold() for part in path.parts), "Unstage private working directories")
    require(path.suffix.lower() not in {
        ".pdf", ".doc", ".docx", ".zip", ".7z", ".pptx", ".xlsx", ".log",
        ".jpg", ".jpeg", ".heic", ".webp", ".bmp", ".tiff", ".tif", ".gif"
    } and not path.name.startswith(".env"), "Unexpected document or private file")
    raw = git("cat-file", "blob", oid)
    if name in previews:
        require(raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) < 2_000_000,
                "Review generated preview")
        if name == "assets/icon.png":
            require(struct.unpack(">II", raw[16:24]) == (400, 400), "Check small icon size")
        require(all(tag not in raw for tag in (b"eXIf", b"iTXt", b"tEXt", b"zTXt")),
                "Review preview metadata")
        continue
    require(b"\0" not in raw and len(raw) < 1_000_000, "Review binary or large file")
    data = raw.decode("utf-8-sig")
    texts[name] = data
    if path.suffix == ".py":
        ast.parse(data, filename=name)
    if path.suffix == ".json":
        json.loads(data)
    if path.suffix in (".drawio", ".svg"):
        ET.fromstring(raw)
    if path.suffix == ".md":
        for ref in re.findall(r"\]\(([^)\s]+)\)", data):
            if ref.startswith(("https://", "http://", "#")):
                continue
            parts = list(path.parent.parts)
            for part in PurePosixPath(unquote(ref.split("#", 1)[0])).parts:
                if part == "..":
                    require(parts, f"Link escapes repository in {name}")
                    parts.pop()
                else:
                    parts.append(part)
            target = "/".join(parts)
            require(target in files or any(p.startswith(target + "/") for p in files),
                    f"Missing link target in {name}: {target}")

# Keep the English reader guides paired with the original Chinese sources.
pairs = {
    "README.zh-CN.md": "README.md",
    "环境.md": "docs/en/installation.md",
    "examples/first-run/README.md": "docs/en/quick-start.md",
    "docs/privacy.md": "docs/en/privacy.md",
    "docs/benchmark/README.md": "docs/en/benchmark.md",
    "THIRD_PARTY_NOTICES.md": "docs/en/third-party.md",
    "layout/README.md": "docs/en/layout.md",
    "layout/排版标准.md": "docs/en/typesetting.md",
    "references/原卷识别和裁图.md": "docs/en/figures.md",
    "references/标注与公式.md": "docs/en/annotation.md",
    "references/双版作业清单.md": "docs/en/answers.md",
    "SKILL.md": "docs/en/workflow.md"
}
for zh, en in pairs.items():
    for source, target in ((zh, en), (en, zh)):
        require(source in texts, f"Missing language edition: {source}")
        link = posixpath.relpath(target, posixpath.dirname(source) or ".")
        require(f"]({link})" in texts[source], f"Missing language switch from {source} to {target}")


def examples(path, language):
    return re.findall(r"~~~" + language + r"\n(.*?)\n~~~", texts[path], re.S)


for source, language in (("环境.md", "powershell"), ("references/双版作业清单.md", "json")):
    original = examples(source, language)
    require(original and original == examples(pairs[source], language),
            f"Keep {language} examples in sync with {source}")
    if language == "json":
        for block in original:
            json.loads(block)


# The repository uses single-line values and one nested metadata block.
parts = texts["SKILL.md"].split("---", 2)
require(len(parts) == 3 and not parts[0].strip(), "Missing skill frontmatter")
fields = dict(re.findall(r"(?m)^([a-z-]+):[ \t]*(.*)$", parts[1]))
skill = "physics-exam-standardizer"
require([path for path in files if PurePosixPath(path).name == "SKILL.md"] == ["SKILL.md"],
        "Keep a single skill entry point")
description = fields.get("description", "")
require(re.search(r"[\u4e00-\u9fff]", description) and re.search(r"[A-Za-z]{5,}", description),
        "Keep Chinese and English discovery text")
require(fields.get("name") == skill, "Skill name must match the installation directory")
require(0 < len(fields.get("description", "").strip()) <= 1024, "Check skill description")
require(fields.get("license") == "AGPL-3.0-only", "Check skill license metadata")
require(fields.keys() <= {"name", "description", "license", "metadata", "allowed-tools"},
        "Check compatibility with the local skill validator")
ui = dict(re.findall(r'(?m)^  (\w+): "(.+)"$', texts["agents/openai.yaml"]))
require(bool(ui.get("display_name")) and 25 <= len(ui.get("short_description", "")) <= 64,
        "Check display name and UI description")
require("$" + skill in ui.get("default_prompt", ""), "Default prompt must name this skill")
for size in ("icon_small", "icon_large"):
    ref = ui.get(size, "")
    require(ref.startswith("./assets/") and ref[2:] in files, "Missing UI icon")

paper = texts["examples/first-run/paper.txt"]
answers = json.loads(texts["examples/first-run/answers.json"])
require(paper.splitlines()[0] == answers["title"], "Demo titles differ")
require(re.findall(r"(?m)^([0-9]+)\.$", paper) == list(answers["questions"]),
        "Demo question IDs differ")
report = texts["docs/benchmark/index.html"]
require(not re.search(r"base64|data:|file:|@import|test-references|\.docx\b|\.pdf\b",
                      report, re.I), "Check report for embedded or linked source material")
parser = PublicReport()
parser.feed(report)
parser.close()
require(set(parser.links) <= parser.ids, "Broken report anchors")
print(f"Public checks passed for {len(files)} tracked files. Inspect visuals manually.")
