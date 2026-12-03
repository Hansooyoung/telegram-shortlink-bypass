$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error "Virtual environment belum ada. Jalankan setup dulu."
}
$env:PYTHONPATH = Join-Path $Root "src"
& $Py -m bypasslink.server
