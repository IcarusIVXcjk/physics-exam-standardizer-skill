# PowerShell 7. All configuration is local to the child process.
$ErrorActionPreference = 'Stop'
$tools = if ($env:TOOLS_HOME) { $env:TOOLS_HOME } elseif ($env:AI_TOOLS_HOME) { $env:AI_TOOLS_HOME } else { 'D:\Tools' }
$python = if ($env:DOCUMENT_PYTHON) { $env:DOCUMENT_PYTHON } else { Join-Path $tools 'runtimes\document-kit\.venv\Scripts\python.exe' }
if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "找不到 DocumentKit 解释器 [$python]。请核对 DOCUMENT_PYTHON 或 TOOLS_HOME。"
}
& $python -B -u -X utf8 (Join-Path $PSScriptRoot 'run.py') @args
exit $LASTEXITCODE
