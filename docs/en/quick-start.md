[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../examples/first-run/README.md)

# Try a three-question paper

[Set up Python and WPS](installation.md), open PowerShell 7 in the repository root and save and close your WPS documents.

The demo uses a [Chinese practice paper](../../examples/first-run/paper.txt) and [answer file](../../examples/first-run/answers.json) written for this project with AI assistance. It exercises document generation and pagination. It skips source recognition, OCR and AI solving. The blind test used a different paper.

## Make the proofs

~~~powershell
./examples/first-run/try.ps1
~~~

Append `-Python` and the full path to the configured interpreter if needed. The command performs steps 1 and 2 below. Look for `工作目录` (working directory), two PDF paths and `校样目录` (proof directory). Open both PDFs read-only.

| Where to look | What the reference run produced |
| --- | --- |
| [Teacher · 教师版](../../assets/teacher.png) | One page. Q1 explains all four options. B is correct because 24 m in 8 s gives 3 m/s. Q2 uses 5 W for 12 s, giving 60 J. Q3 lifts a 15 kg battery at constant speed. The support force is 150 N and its power is 50 W. |
| [Student · 学生版](../../assets/student.png) | One page of questions with an empty choice and blank response line. No solutions. |
| [Answer sheet · 答题卡](../../assets/answer-sheet.png) | Page 2 of the student file. Look for a choice box, a blank with J printed once and two areas for calculations. |

Font availability and your WPS version can affect pagination. In the teacher DOCX, the fractions for speed and power are editable.

**To export after the quick run**, replace the example path with the value printed after `校样目录`. Keep the quotes. Then skip to step 3 once all four gates show `PASS` and you have checked both proofs.

~~~powershell
$job = 'C:\replace-with-your-proof-directory'
$demo = Split-Path -Parent $job
~~~

## 1. Create a separate workspace (manual route only)

Use these steps instead of the quick run if you want to inspect the individual commands.

~~~powershell
$demo = Join-Path ([IO.Path]::GetTempPath()) ('exam-demo-' + [guid]::NewGuid().ToString('N'))
$fig = Join-Path $demo 'figures'
$job = Join-Path $demo 'proof'
New-Item -ItemType Directory -Path $fig | Out-Null
Write-Output $demo
~~~

## 2. Build and inspect (manual route only)

~~~powershell
./scripts/run.ps1 build_editions ./examples/first-run/paper.txt $fig ./examples/first-run/answers.json $job
if ($LASTEXITCODE -ne 0) { throw 'Build failed. Check the first error above.' }
$report = Get-Content -Raw -Encoding utf8 (Join-Path $job 'verify_report.json') | ConvertFrom-Json
$report.gates
$report.review
Get-ChildItem -LiteralPath $job -Filter '*.pdf'
~~~

Check that all four gates report `PASS`. Read the review notes and compare both PDFs with the table above before continuing.

## 3. Export the two DOCX files

Keep `物理小练习` (Physics Practice) unchanged. It matches the bundled title.

~~~powershell
$delivery = Join-Path $demo 'deliver'
./scripts/run.ps1 deliver_docx $job '物理小练习' $delivery
if ($LASTEXITCODE -ne 0) { throw 'Delivery failed. Check the report and destination.' }
Get-ChildItem -LiteralPath $delivery -Filter '*.docx'
~~~

The delivery directory should contain exactly two files.

- `物理小练习（教师版）.docx` — teacher edition
- `物理小练习（学生版）.docx` — student edition with the answer sheet

Start a fresh batch to repeat the exercise. Keep internal proofs and records with absolute paths on your machine.

[Use your own paper](workflow.md) · [Understand the markup](annotation.md) · [Read the blind test](benchmark.md)
