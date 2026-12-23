@echo off
rem ============================================
rem   Atropine - Flutter Run Helper
rem   (pure ASCII to avoid codepage issues)
rem ============================================
setlocal
cd /d "%~dp0"

echo ============================================
echo    Atropine Flutter Launcher
echo ============================================
echo.

rem ---- 0. check Python backend (:5000) ----
echo [0/4] Checking Python backend (flask :5000)...
curl -s -m 3 http://localhost:5000/api/health >nul 2>&1
if %errorlevel% neq 0 (
    echo   WARNING: backend is NOT running.
    echo   Option A: run  "python backend.py"  in project root
    echo   Option B: double-click  start_all.bat
    set /p START_BACKEND="Start backend automatically now? (y/n): "
    if /i "%START_BACKEND%"=="y" (
        cd /d "%~dp0.."
        start "Atropine Backend" cmd /k "python backend.py"
        timeout /t 3 /nobreak >nul
        cd /d "%~dp0"
    ) else (
        echo   Continuing without backend (Ollama will not connect).
    )
) else (
    echo   OK: backend is ready.
)
echo.

rem ---- 1. locate flutter ----
echo [1/4] Locating Flutter...
where flutter >nul 2>&1
if %errorlevel% neq 0 (
    echo   Flutter not in PATH, appending E:\flutter\bin ...
    set "PATH=%PATH%;E:\flutter\bin"
)
where flutter >nul 2>&1
if %errorlevel% neq 0 (
    echo   ERROR: flutter not found.
    echo   Please install Flutter SDK or fix your PATH.
    pause
    exit /b 1
)
echo   OK: flutter found.
echo.

rem ---- 2. pub get ----
echo [2/4] Fetching dependencies (flutter pub get)...
call flutter pub get
if %errorlevel% neq 0 (
    echo   ERROR: dependency fetch failed.
    pause
    exit /b 1
)
echo   OK: dependencies ready.
echo.

rem ---- 3. run ----
echo [3/4] Starting Flutter Web in Chrome...
echo.
echo   Press Ctrl+C to stop the app.
echo.
flutter run -d chrome

endlocal
pause