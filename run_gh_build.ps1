param([string]$Rhino = 'D:\Rhino 8\System\Rhino.exe', [int]$TimeoutSec = 300, [switch]$Capture)
# Launch Rhino 8, run build_gh_definition.py through an ASCII-path bootstrap,
# wait for a fresh gh_build_report.json (or a bootstrap error), then close Rhino.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$report = Join-Path $here 'gh_build_report.json'
$errFile = Join-Path $here 'gh_bootstrap_error.txt'
$tmp = Join-Path $env:LOCALAPPDATA 'Temp\opencode\gh_build'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$boot = Join-Path $tmp 'gh_build_bootstrap.py'
Copy-Item (Join-Path $here 'gh_build_bootstrap.py') $boot -Force
$env:LIUSHANG_DIR = $here
$env:GH_CAPTURE = if ($Capture) { '1' } else { '0' }
if (Test-Path $errFile) { Remove-Item $errFile -Force }
$before = if (Test-Path $report) { (Get-Item $report).LastWriteTimeUtc } else { [datetime]::MinValue }
$cmd = '/runscript="-_RunPythonScript ' + $boot + ' _-Exit _No"'
$proc = Start-Process -FilePath $Rhino -PassThru -ArgumentList '/nosplash', '/notemplate', $cmd
$deadline = (Get-Date).AddSeconds($TimeoutSec)
$fresh = $false
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    if (Test-Path $errFile) { break }
    if ((Test-Path $report) -and (Get-Item $report).LastWriteTimeUtc -gt $before) { $fresh = $true; break }
}
Start-Sleep -Seconds 2
if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
if (Test-Path $errFile) { Get-Content $errFile -Encoding UTF8; exit 2 }
if (-not $fresh) { Write-Output 'gh_build_report.json was not refreshed'; exit 1 }
$r = Get-Content $report -Raw -Encoding UTF8 | ConvertFrom-Json
Write-Output ('success=' + $r.success)
if ($r.success) { exit 0 } else { exit 1 }
