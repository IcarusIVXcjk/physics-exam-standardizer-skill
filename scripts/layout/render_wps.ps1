param([Parameter(Mandatory)][string]$Source,[Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$app = $null
foreach ($program in 'KWPS.Application') {
    try { $app = New-Object -ComObject $program; break }
    catch { Write-Warning $_.Exception.Message }
}
if (!$app) { throw 'Word/WPS COM unavailable' }
$owned = $false
$document = $null
try {
    if ($app.Documents.Count -ne 0) { throw 'Existing office session detected. Use an isolated instance.' }
    $owned = $true
    $app.Visible = $false
    $app.DisplayAlerts = 0
    $document = $app.Documents.Open($Source, $false, $true, $false)
    $document.ExportAsFixedFormat($Destination, 17)
    foreach ($bookmark in $document.Bookmarks) {
        if ($bookmark.Name -notmatch '^Exam(Q\d+|Card|Space\d+)$') { continue }
        $range = $bookmark.Range
        $a = $range.Start
        $z = $range.End
        if ($z -le $a) { throw "Empty bookmark $($bookmark.Name)" }
        $range.SetRange($a, $a+1)
        $start = $range.Information(3)
        $range.SetRange($z-1, $z)
        $end = $range.Information(3)
        Write-Output "$($bookmark.Name) $start $end"
    }
    if (!(Test-Path -LiteralPath $Destination -PathType Leaf)) { throw 'Missing PDF output' }
} finally {
    try {
        if ($document) { $document.Close($false) }
        if ($owned -and $app.Documents.Count -eq 0) { $app.Quit() }
    } catch {
        # WPS can exit automatically after closing its last read-only document.
        if ($_.Exception.HResult -notin @(-2147023174, -2147417848)) { throw }
    }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
