# Atropine 1.0 — Official Windows Installer (PowerShell)
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if ((Split-Path -Leaf $ScriptDir) -eq "scripts") {
    $ProjectRoot = Split-Path -Parent $ScriptDir
} else {
    $ProjectRoot = $ScriptDir
}
Set-Location $ProjectRoot

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Atropine 1.0 — Windows Installation & Build Pipeline" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Python Virtual Environment
Write-Host "[1/3] Creating Python virtual environment (.venv)..."
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\pip.exe" install -r requirements\windows.txt

# 2. Frontend Build
Write-Host "[2/3] Installing and building Vue 3 workstation frontend..."
Push-Location frontend
npm install
npm run build
Pop-Location

# 3. Verify SQLite Initialization
Write-Host "[3/3] Verifying SQLite WAL database schema..."
& ".venv\Scripts\python.exe" -c "from backend.storage.database import get_db; print('Tables initialized:', len(get_db().list_tables()))"

Write-Host ""
Write-Host "Atropine 1.0 installation complete! Run start_windows.bat to start." -ForegroundColor Green
