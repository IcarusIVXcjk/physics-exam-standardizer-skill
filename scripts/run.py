"""Run one local skill script. Resolve relative arguments from the caller's directory."""
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent.parent
TOOLS = Path(os.environ.get('TOOLS_HOME') or os.environ.get('AI_TOOLS_HOME') or r'D:\Tools').resolve()
SCRIPTS = HERE / 'scripts'


COMMANDS = {
    'doctor': 'doctor.py',
    'build_editions': 'build_editions.py',
    'deliver_docx': 'deliver_docx.py',
    'verify_all': 'verify_all.py',
    'crop_figures': 'intake/crop_figures.py',
    'crop_zoom': 'intake/crop_zoom.py',
    'locate_figures': 'intake/locate_figures.py',
    'ocr_extract': 'intake/ocr_extract.py',
    'pdf_extract': 'intake/pdf_extract.py',
    'docx_extract': 'intake/docx_extract.py',
    'pdf_type_probe': 'intake/pdf_type_probe.py',
    'prepare_pages': 'intake/prepare_pages.py',
    'review_crop': 'intake/review_crop.py',
    'fix_plain_formulas': 'layout/fix_plain_formulas.py',
    'gen_docx': 'layout/gen_docx.py',
    'plan_pagination': 'layout/plan_pagination.py',
    'unify_fonts': 'layout/unify_fonts.py',
    'check_crop_manifest': 'checks/check_crop_manifest.py',
    'check_crops': 'checks/check_crops.py',
    'check_formulas_all': 'checks/check_formulas_all.py',
    'check_formulas_match': 'checks/check_formulas_match.py',
    'check_pagination': 'checks/check_pagination.py',
    'check_plain_formulas': 'checks/check_plain_formulas.py',
    'check_simplified': 'checks/check_simplified.py',
    'check_units': 'checks/check_units.py',
    'check_units_style': 'checks/check_units_style.py',
    'regress_compare': 'checks/regress_compare.py',
    'verify_docx': 'checks/verify_docx.py',
    'verify_docx_structure': 'checks/verify_docx_structure.py',
}


def main():
    name = sys.argv[1].removesuffix('.py') if len(sys.argv) > 1 else ''
    if name in ('--help', '--list'):
        print('Usage: ./scripts/run.ps1 COMMAND [args...]')
        print("test [unittest names...]")
        for command in COMMANDS:
            print(command)
        return
    if name == "test":
        import unittest
        os.environ.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        sys.path.insert(0, str(HERE / "tests"))
        sys.path.insert(0, str(SCRIPTS))
        if len(sys.argv) == 2:
            unittest.main(module=None, argv=["test", "discover", "-s", str(HERE / "tests"), "-v"])
        else:
            unittest.main(module=None, argv=["test", "-v", *sys.argv[2:]])
        return
    if name not in COMMANDS:
        raise SystemExit('Unknown command. Use --list to see available commands.')
    script = SCRIPTS / COMMANDS[name]
    os.environ.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    sys.path.insert(0, str(SCRIPTS))
    sys.argv = [str(script), *sys.argv[2:]]
    os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')
    os.environ.setdefault('PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT', 'False')
    paddlex = TOOLS / 'models/paddlex'
    if (paddlex / 'official_models').is_dir():
        os.environ.setdefault('PADDLE_PDX_CACHE_HOME', str(paddlex))
    runpy.run_path(str(script), run_name='__main__')


if __name__ == '__main__':
    main()
