@echo off
rem GPU diagnosis - pure ASCII, robust
title Atropine GPU Diagnosis
echo ============================================
echo   Atropine GPU Diagnosis
echo ============================================
echo.
echo [1] Checking nvidia-smi in PATH...
where nvidia-smi
echo.
echo [2] Checking common locations...
if exist "C:\Windows\System32\nvidia-smi.exe" echo FOUND: C:\Windows\System32\nvidia-smi.exe
if exist "C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe" echo FOUND: C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe
echo.
echo [3] Running nvidia-smi...
nvidia-smi --query-gpu=index,name,temperature.gpu,memory.total,memory.used,utilization.gpu --format=csv,noheader,nounits
echo.
echo [4] Saving full output to gpu_diag.txt...
nvidia-smi --query-gpu=index,name,temperature.gpu,memory.total,memory.used,memory.free,utilization.gpu,driver_version,cuda_version --format=csv,noheader,nounits > gpu_diag.txt 2>&1
echo Done.
echo.
echo Press any key to exit...
pause >nul
