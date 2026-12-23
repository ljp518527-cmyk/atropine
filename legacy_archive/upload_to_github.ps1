# Atropine v0.4.0 - GitHub Upload Script (UTF-8, no BOM)
# Run this in PowerShell: powershell -ExecutionPolicy Bypass -File .\upload_to_github.ps1

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Atropine v0.4.0 - GitHub Version Control Setup" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$repoDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "[1/5] Checking Git environment..." -ForegroundColor Yellow

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "FAILED: Git not installed or not in PATH" -ForegroundColor Red
    Write-Host "  Please visit https://git-scm.com/download/win to install" -ForegroundColor Gray
    pause
    exit 1
}
Write-Host "OK: Git available" -ForegroundColor Green

Write-Host ""
[2/5] Initializing Git repository...

if (Test-Path ".git") {
    Write-Host "WARNING: .git directory already exists" -ForegroundColor Yellow
    $overwrite = Read-Host "Overwrite existing repository? (Y/N)"
    if ($overwrite -ne 'Y') {
        Write-Host "  Operation cancelled" -ForegroundColor Gray
        pause
        exit 0
    }
    Remove-Item ".git" -Recurse -Force
}

git init --initial-branch=main
Write-Host "OK: Local repository created" -ForegroundColor Green

Write-Host ""
[3/5] Adding files to staging area...

$files = @(
    "README.md",
    "backend.py",
    "hardware_scanner.py",
    "model_manager/",
    "flutter_atropine/",
    "data/",
    "benchmark/",
    "gpu_diag.bat",
    "start_all.bat",
    "upload_to_github.bat",
    "upload_to_github.ps1"
)

foreach ($f in $files) {
    if (Test-Path $f) {
        git add $f
        Write-Host "  + Added: $f" -ForegroundColor Gray
    } else {
        Write-Host "  ! Skipped (not found): $f" -ForegroundColor DarkGray
    }
}

Write-Host ""
[4/5] Preparing commit...

git config user.name "Atropine Dev"
git config user.email "dev@example.com"

git commit -m "feat: Atropine v0.4.0 stable release with pynvml GPU monitoring"

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Local repository ready!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host ""
Write-Host "  1. Create new repository on GitHub:" -ForegroundColor White
Write-Host "     https://github.com/new" -ForegroundColor Blue
Write-Host ""
Write-Host "  2. After creating repo, run these commands (replace YOUR_USER):" -ForegroundColor White
Write-Host ""
Write-Host "      git remote add origin https://github.com/YOUR_USER/atropine.git" -ForegroundColor Cyan
Write-Host "      git branch -M main" -ForegroundColor Cyan
Write-Host "      git push -u origin main" -ForegroundColor Cyan
Write-Host ""
Write-Host "  3. Tag the stable release:" -ForegroundColor White
Write-Host ""
Write-Host "      git tag -a v0.4.0 -m 'Stable release with pynvml GPU support'" -ForegroundColor Cyan
Write-Host "      git push origin v0.4.0" -ForegroundColor Cyan
Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

pause
