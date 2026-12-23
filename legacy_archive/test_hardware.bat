@echo off
chcp 65001 >nul
echo.
echo ===============================
echo Testing Hardware Scanner (Win)
echo ===============================
echo.

python -c "
import subprocess
import platform
import psutil

print('Python version:', platform.python_version())
print('Platform:', platform.system())

# Test CPU
print('\n--- CPU Info ---')
try:
    freq = psutil.cpu_freq()
    print(f'Frequency: {freq.current if freq else \"N/A\"} MHz')
    print(f'Cores (physical): {psutil.cpu_count(logical=False)}')
    print(f'Threads (logical): {psutil.cpu_count(logical=True)}')
except Exception as e:
    print(f'Error: {e}')

# Test Memory
print('\n--- Memory Info ---')
try:
    vm = psutil.virtual_memory()
    print(f'Total: {vm.total / (1024**3):.1f} GB')
    print(f'Available: {vm.available / (1024**3):.1f} GB')
    print(f'Used: {vm.percent}%')
except Exception as e:
    print(f'Error: {e}')

# Test nvidia-smi
print('\n--- GPU Info (via nvidia-smi) ---')
try:
    result = subprocess.run(
        ['nvidia-smi', '--query-gpu=index,name,temperature.gpu,memory.total,memory.used,utilization.gpu', '--format=csv,noheader,nounits'],
        capture_output=True, text=True, timeout=5
    )
    print(f'Return code: {result.returncode}')
    if result.stdout.strip():
        print('Output:')
        print(result.stdout)
    else:
        print('No output')
except FileNotFoundError:
    print('ERROR: nvidia-smi not found!')
except Exception as e:
    print(f'Error: {e}')
"

pause
