@echo off
chcp 65001 >nul 2>&1

echo.
echo ============================================================
echo   Atropine v0.4.0 - GitHub Upload Assistant
echo ============================================================
echo.

cd /d "%~dp0"

echo [1/4] Checking Git environment...
where git >nul 2>&1
if %errorlevel% neq 0 (
    echo FAILED: Git not installed or not in PATH
    echo   Please visit https://git-scm.com/download/win to install
    pause
    exit /b 1
)
echo OK: Git available

echo.
[2/4] Initializing Git repository...
if not exist ".git" (
    git init --initial-branch=main
    echo OK: Local repository created
) else (
    echo WARNING: .git directory already exists
    set /p overwrite="Overwrite existing repository? (Y/N): "
    if /i not "!overwrite!"=="Y" (
        echo   Operation cancelled
        pause
        exit /b 0
    )
    rmdir /s /q ".git"
    git init --initial-branch=main
    echo OK: Repository rebuilt
)

echo.
[3/4] Adding files to staging area...
git add README.md
git add .gitignore
git add backend.py
git add hardware_scanner.py
git add model_manager/
git add flutter_atropine/
git add data/
git add benchmark/
git add gpu_diag.bat
git add start_all.bat
git add upload_to_github.bat

echo OK: Files staged

echo.
[4/4] Preparing commit...
git commit -m "feat: Atropine v0.4.0 stable release with pynvml GPU monitoring"

echo.
echo ============================================================
echo   Local repository ready! Next steps:
echo ============================================================
echo.
echo   1. Create new repository on GitHub (name suggestion: atropine)
echo      https://github.com/new
echo.
echo   2. Execute the following commands after replacing YOUR_USERNAME:
echo.
echo      git remote add origin https://github.com/YOUR_USERNAME/atropine.git
echo      git branch -M main
echo      git push -u origin main
echo.
echo   3. If pushing to private repo, just change username
echo.
echo ============================================================
echo.
pause
