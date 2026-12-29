#Requires -Version 7.0
# Build only the bundled three-question demo. Do not open or archive user documents.
[CmdletBinding()]
param([string]$Python = $env:DOCUMENT_PYTHON)
$ErrorActionPreference = 'Stop'

$root = (Get-Item -LiteralPath $PSScriptRoot).Parent.Parent.FullName
if (!$Python) {
    $Python = Join-Path $root '.venv/Scripts/python.exe'
}
if (!(Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw '未找到 Python。请按环境.md 配置 .venv，或用 -Python 指定已安装依赖的解释器。'
}
if (!$IsWindows) {
    throw '本示例需要 Windows 和 WPS 文字 COM。'
}
$entry = Join-Path $root 'scripts/run.py'
$paper = Join-Path $PSScriptRoot 'paper.txt'
$answers = Join-Path $PSScriptRoot 'answers.json'
$demo = Join-Path ([IO.Path]::GetTempPath()) ('exam-demo-' + [guid]::NewGuid().ToString('N'))
$figures = Join-Path $demo 'figures'
$job = Join-Path $demo 'proof'
New-Item -ItemType Directory -Path $figures | Out-Null
Write-Host "工作目录  $demo"
& $Python -B -u -X utf8 $entry build_editions $paper $figures $answers $job
if ($LASTEXITCODE -ne 0) {
    throw "示例生成失败。请检查上方报错，工作目录保留在 $demo"
}
$report = Get-Content -LiteralPath (Join-Path $job 'verify_report.json') -Raw -Encoding utf8 | ConvertFrom-Json
if ($report.overall -ne 'PASS' -or $report.all_passed -ne $true) {
    throw '检查未通过，请检查 verify_report.json。'
}
$report.gates | Format-List
Write-Host '请先对照示例说明核查这两份校样，再决定是否交付。'
foreach ($edition in '教师版','学生版') {
    Get-Item -LiteralPath (Join-Path $job "物理小练习（$edition）.pdf") | Select-Object -ExpandProperty FullName
}
Write-Host "校样目录  $job"
