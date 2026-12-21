param([string]$RhinoSystem = 'D:\Rhino 8\System', [switch]$CaptureViews)

$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$temporaryDirectory = Join-Path ([IO.Path]::GetTempPath()) ('rhino8-probe-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
$executable = Join-Path $temporaryDirectory 'Rhino8NativeImportProbe.exe'
$source = Join-Path $PSScriptRoot 'Rhino8NativeImportProbe.cs'
$rhinoCommon = Join-Path $RhinoSystem 'RhinoCommon.dll'
$ironPython = Join-Path $RhinoSystem 'IronPython.dll'
$scripting = Join-Path $RhinoSystem 'Microsoft.Scripting.dll'
& $compiler /nologo /target:exe "/out:$executable" "/reference:$rhinoCommon" "/reference:$ironPython" "/reference:$scripting" /reference:System.Web.Extensions.dll /reference:System.Drawing.dll $source
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$captureMode = if ($CaptureViews) { 'capture' } else { 'import-only' }
& $executable $RhinoSystem $env:RHINO_NATIVE_DWG $env:RHINO_NATIVE_REPORT $captureMode
exit $LASTEXITCODE
