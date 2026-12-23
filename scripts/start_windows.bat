@echo off
setlocal
cd /d "%~dp0"
if exist "..\backend\app.py" cd /d "%~dp0.."

echo ============================================================
echo   ATROPINE 1.0 - Local AI Benchmarking Workstation (Windows)
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [Setup] Running install_windows.ps1 first...
    powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\install_windows.ps1"
)

if not exist "frontend\dist\index.html" (
    echo [Build] Building Vue 3 SPA...
    pushd frontend
    call npm run build
    popd
)

set "PORT=5178"
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:%PORT%'"

echo [Server] Listening strictly on http://127.0.0.1:%PORT%
echo          Note: Start LibreHardwareMonitor as Administrator if AMD CPU package sensors are needed.
".venv\Scripts\python.exe" -m backend.app
endlocal
