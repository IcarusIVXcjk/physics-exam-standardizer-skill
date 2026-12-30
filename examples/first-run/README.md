[物理试卷标准化](../../README.zh-CN.md) · [English](../../docs/en/quick-start.md) | **简体中文**

# 三题试排

在[安装并配置解释器](../../环境.md)后，从仓库根目录打开 PowerShell 7。先保存并关闭当前 WPS 文档，避免与分页进程冲突。

示例使用[题面标注](paper.txt)和[答案清单](answers.json)。这三道题为 AI 辅助编写的独立示例，用于验证文档生成。它们与盲测材料无关。此流程不读取原卷，不调用解题模型，也不测试 OCR。

## 快速试排

~~~powershell
./examples/first-run/try.ps1
~~~

这条命令完成下文第 1、2 步，并显示两个 PDF 的位置。如果解释器在其他地方，可以追加 `-Python` 和解释器的完整路径。需要交付时，核对完两份校样，将终端中显示的“校样目录”赋给 `$job`，再用 `$demo = Split-Path -Parent $job` 设置工作目录，接着执行第 3 步。

要逐步了解制卷流程，可以跳过快速试排，从这里开始。

## 1. 建立独立工作目录

~~~powershell
$demo = Join-Path ([IO.Path]::GetTempPath()) ('exam-demo-' + [guid]::NewGuid().ToString('N'))
$fig = Join-Path $demo 'figures'
$job = Join-Path $demo 'proof'
New-Item -ItemType Directory -Path $fig | Out-Null
Write-Output $demo
~~~

## 2. 制卷并检查

~~~powershell
./scripts/run.ps1 build_editions ./examples/first-run/paper.txt $fig ./examples/first-run/answers.json $job
if ($LASTEXITCODE -ne 0) { throw '制卷未通过，请查看上方第一处报错' }
$report = Get-Content -Raw -Encoding utf8 (Join-Path $job 'verify_report.json') | ConvertFrom-Json
$report.gates
$report.review
Get-ChildItem -LiteralPath $job -Filter '*.pdf'
~~~

四项均应为 `PASS`。打开工作目录中的教师版和学生版 PDF，逐项复核，再执行交付。演示环境中的参考结果如下。

| 核对项 | 应看到的内容 |
| --- | --- |
| [教师版](../../assets/teacher.png) | 1 页，选择题答案 B，四个选项各有解释。填空题为 60 J。计算题两问为 150 N 和 50 W。 |
| [学生题面](../../assets/student.png) | 1 页，选择、填空均留空，无参考答案或解析。 |
| [答题卡](../../assets/answer-sheet.png) | 学生版第 2 页，有选择题格、带 J 的填空线和两块计算区。 |

不同字体和 WPS 版本可能影响分页。打开教师版 DOCX 可以直接编辑速度和功率的分式。

## 3. 交付双版

~~~powershell
$delivery = Join-Path $demo 'deliver'
./scripts/run.ps1 deliver_docx $job '物理小练习' $delivery
if ($LASTEXITCODE -ne 0) { throw '交付未通过，请检查验收记录和输出目录' }
Get-ChildItem -LiteralPath $delivery -Filter '*.docx'
~~~

交付目录应只有 `物理小练习（教师版）.docx` 和 `物理小练习（学生版）.docx`。重跑时从第一步创建新的批次。工作目录包含内部校样和绝对路径，保留在本机。
