@echo off
rem ============================================
rem   Atropine - One-Click Start
rem   (pure ASCII to avoid codepage issues)
rem ============================================
setlocal
cd /d "%~dp0"

echo ============================================
echo    Atropine AI Model Benchmark Studio
echo ============================================
echo.

rem ---- 0. check Ollama (port 11434) ----
echo [0/3] Checking Ollama service...
netstat -an | findstr ":11434" | findstr "LISTENING" >nul 2>&1
if %errorlevel% neq 0 (
    echo   WARNING: Ollama is NOT running.
    echo   Starting ollama serve ...
    start "Ollama Server" cmd /k "ollama serve"
    timeout /t 3 /nobreak >nul
) else (
    echo   OK: Ollama is running.
)
echo.

rem ---- 1. start Python backend (:5000) ----
rem (new window inherits this script's working directory, which is the project root)
echo [1/3] Starting Python backend (flask :5000)...
start "Atropine Backend" cmd /k "python backend.py"
timeout /t 4 /nobreak >nul

rem verify backend
curl -s -m 3 http://localhost:5000/api/health >nul 2>&1
if %errorlevel% neq 0 (
    echo   WARNING: backend not ready yet, it may need a few more seconds.
) else (
    echo   OK: backend is up at http://localhost:5000
)
echo.

rem ---- 2. locate flutter ----
echo [2/3] Locating Flutter...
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

rem ---- 3. run flutter web ----
echo [3/3] Starting Flutter Web (Chrome)...
echo.
echo   First launch may be slow. Press Ctrl+C to stop.
echo.
cd /d "%~dp0flutter_atropine"
call flutter pub get
call flutter run -d chrome

endlocal
pause