"""验收完成后，仅把同一批次的教师版和学生版 DOCX 复制到新的存档目录。"""
import argparse
from docx import Document
from checks.check_pagination import digest
from checks.check_units_style import scan_units
from checks.verify_docx_structure import check_residual_markers
from verify_all import GATES
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile


def deliver(job: Path, title: str, output: Path) -> None:
    if not title.strip() or any(ch in title for ch in '/\\:') or title in ('.', '..'):
        raise ValueError('请使用不带目录的卷名')
    report = json.loads((job / 'verify_report.json').read_text(encoding='utf-8-sig'))
    if report.get('overall') != 'PASS' or report.get('all_passed') is not True:
        raise ValueError('双版总门禁未通过，不能归档')
    if report.get("gates") != dict.fromkeys(GATES, "PASS"):
        raise ValueError("缺少完整四关记录，不能凭旧版题面报告交付")
    if output.exists():
        raise FileExistsError(f'已有存档，保留原样。请使用新目录 {output}')
    sources = [job / f'{title}（{role}版）.docx' for role in ('教师', '学生')]
    editions = report.get("editions", {})
    if set(editions) != {file.name for file in sources}:
        raise ValueError("缺少本卷双版验收记录，请重新生成并验收")
    if report.get("crop_ocr") is False:
        raise ValueError("跳过裁图 OCR 的测试批次不归档")
    for source in sources:
        if not source.is_file() or source.is_symlink():
            raise ValueError(f'未找到本批次的正式文件 {source.name}')
        with ZipFile(source) as document:
            if 'word/document.xml' not in document.namelist():
                raise ValueError(f'DOCX 缺少正文 {source.name}')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / 'archive'
        stage.mkdir()
        for source in sources:
            target = stage / source.name
            shutil.copyfile(source, target)
            if digest(target) != editions[source.name]:
                raise ValueError(f"文件在验收后已变动 {source.name}")
            # 历史批次可能用旧规则通过验收。复查将被归档的同一份文件。
            doc = Document(target)
            _, issues = scan_units(doc)
            check_residual_markers(doc, issues)
            if issues:
                raise ValueError(f"{source.name} 归档前复查失败\n" + "\n".join(issues))
        stage.rename(output)
    for source in sources:
        print(output / source.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path, help='含两份成品及 verify_report.json 的本批次工作目录')
    parser.add_argument('title', help='不含版本后缀和扩展名的卷名')
    parser.add_argument('output', type=Path, help='新建的存档版目录')
    deliver(**vars(parser.parse_args()))
