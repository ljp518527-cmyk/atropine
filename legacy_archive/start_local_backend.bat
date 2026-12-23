@echo off
chcp 65001 >nul
:: 本地硬件扫描器专用后端
:: 这个脚本会在 Windows 上直接运行，可以访问真实的 GPU/硬件信息

echo [1/2] Starting local backend server...
python backend.py
pause
