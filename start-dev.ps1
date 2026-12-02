$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$npm = (Get-Command npm.cmd -ErrorAction Stop).Source

if (-not (Test-Path $python)) {
    throw "Backend environment not found. Create it and install backend\requirements.txt first."
}

$backendCommand = "Set-Location -LiteralPath '$backend'; & '$python' -m uvicorn app.main:app --reload"
$frontendCommand = "Set-Location -LiteralPath '$frontend'; & '$npm' run dev"

Start-Process -FilePath "powershell.exe" -WorkingDirectory $backend -WindowStyle Hidden -ArgumentList @(
    "-NoExit",
    "-Command",
    $backendCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $frontend -WindowStyle Hidden -ArgumentList @(
    "-NoExit",
    "-Command",
    $frontendCommand
)
