$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = (Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
if (-not $Python) {
    $Python = (Get-Command py -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
}
if (-not $Python) {
    Write-Error "Python 3.10+ is required and was not found on PATH."
    exit 1
}
& $Python (Join-Path $ScriptDir "install.py") @args
exit $LASTEXITCODE
