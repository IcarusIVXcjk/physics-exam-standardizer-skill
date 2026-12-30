[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../环境.md)

# Install and check the environment

Full pagination requires Windows, PowerShell 7, Python 3.12 and desktop WPS Writer with `KWPS.Application` registered for COM automation. Word can edit the files. The pagination script uses WPS. Python, WPS and model weights are separate downloads.

## 1. Get the skill

Open PowerShell 7 in your chosen directory. Match the final folder name to [SKILL.md](../../SKILL.md).

~~~powershell
git clone https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill.git physics-exam-standardizer
Set-Location -LiteralPath ./physics-exam-standardizer
~~~

Without Git, [download the ZIP](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/archive/refs/heads/main.zip), extract it, rename the folder containing `SKILL.md` to `physics-exam-standardizer` and open a shell there. Register that folder as a local skill or ask your agent to read `SKILL.md`. Keep papers outside it. Zipping a working directory in File Explorer can include private files even when Git ignores them.

## 2. Configure Python

Check `py -3.12 --version`. If needed, install [Python for Windows](https://www.python.org/downloads/windows/) and [PowerShell 7](https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows). Check download location, network access and available space before installing the [pinned dependencies](../../scripts/requirements.txt).

~~~powershell
py -3.12 -m venv .venv
$env:DOCUMENT_PYTHON = (Resolve-Path ./.venv/Scripts/python.exe).Path
& $env:DOCUMENT_PYTHON -m pip install -r ./scripts/requirements.txt
& $env:DOCUMENT_PYTHON -m pip check
./scripts/run.ps1 --list
~~~

If `py` is unavailable, replace the first command with the following, using the actual path to your 64-bit Python 3.12 executable.

~~~powershell
& 'C:\Python312\python.exe' -m venv .venv
~~~

Continue from the line that sets `DOCUMENT_PYTHON`. Repeat that line in each new shell or set it to an existing environment's absolute `python.exe` path. You can also run `& $env:DOCUMENT_PYTHON -B -X utf8 ./scripts/run.py doctor` directly. Pagination still requires PowerShell and WPS.

## 3. Check the installation and try the demo

~~~powershell
./scripts/run.ps1 doctor
~~~

Look for five `[通过]` (passed) lines covering command entry points, package versions, layout and export support, WPS registration and the model cache. Any failure returns a nonzero exit code. This command does not start WPS, download models or create documents.

If **only the model cache check** fails, you can still try the text-only demo. Complete step 4 before working with scans or figures. Save and close your WPS documents first.

~~~powershell
./examples/first-run/try.ps1
~~~

The demo looks for Python in this order — `-Python`, `DOCUMENT_PYTHON`, then the repository's `.venv`. It leaves proofs in a new directory for review. [Check the expected results and export both editions](quick-start.md).

## 4. Prepare the local models

Select a writable cache root. If you already have the files, use the parent of `official_models`. This example sets the variable for the current shell only.

~~~powershell
$env:PADDLE_PDX_CACHE_HOME = Join-Path $HOME 'physics-exam-models'
~~~

| Purpose | Model directories |
| --- | --- |
| Layout | `PP-DocLayoutV2` |
| Orientation and unwarping | `PP-LCNet_x1_0_doc_ori`, `UVDoc` |
| Text detection and recognition | `PP-OCRv4_server_det`, `PP-OCRv4_server_rec` |
| Text detection and recognition | `PP-OCRv6_medium_det`, `PP-OCRv6_medium_rec` |

For offline use, each `<cache>/official_models/<model-name>/` needs `inference.yml`, `inference.json` and `inference.pdiparams`. Check the source and terms first.

**Optional download.** After setting the cache root, use the [PaddleX](https://github.com/PaddlePaddle/PaddleX) model manager to request missing weights. This example targets version 3.7.2. Recheck the interface and model names if you change versions. Skip the download if your cache is complete.

~~~powershell
@'
from paddlex.inference.utils.official_models import official_models
for name in (
    "PP-DocLayoutV2", "PP-LCNet_x1_0_doc_ori", "UVDoc",
    "PP-OCRv4_server_det", "PP-OCRv4_server_rec",
    "PP-OCRv6_medium_det", "PP-OCRv6_medium_rec",
):
    print(name, official_models[name])
'@ | & $env:DOCUMENT_PYTHON -B -X utf8 -
./scripts/run.ps1 doctor
~~~

Once all five checks pass, [prepare the pages](figures.md). Review text, figure numbers and formulas for each job. See the [workflow](workflow.md) for the required records.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Launcher looks for `D:\Tools` | Point `DOCUMENT_PYTHON` at a valid interpreter. Fallback roots are `TOOLS_HOME`, `AI_TOOLS_HOME` and `D:\Tools`, in order. |
| A version is unavailable | Check Python, architecture and your package index against [requirements.txt](../../scripts/requirements.txt). The diagnostic checks exact versions. Keep full logs private. |
| `cv2` conflict | Use a fresh environment with a single OpenCV distribution, `opencv-contrib-python`. |
| WPS registration fails | Confirm WPS Writer supports COM automation and opens DOCX files. |
| `Existing office session detected` | Save and close WPS documents or use an isolated session. Avoid killing processes with unsaved work. |
| Missing models | Check for a duplicate `official_models` path component and three files in each of the seven directories. |
| Fraction or unit errors | Write `[[公式]]v=(s)/(t)=3 m/s[[/公式]]` to separate the mathematical fraction from the unit. Read it back and recalculate. |
| Output directory exists | Use a new batch and delivery folder. |

[Annotation syntax](annotation.md) · [Answer file](answers.md) · [Privacy](privacy.md)
