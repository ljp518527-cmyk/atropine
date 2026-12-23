#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
跨平台硬件扫描器 v4.1 (Windows / Linux / macOS Apple Silicon)
GPU 读取策略：
  1) macOS (Darwin): Apple Silicon Metal / Unified Memory + system_profiler
  2) NVIDIA: pynvml (直接读驱动内存) -> 回退 nvidia-smi 子进程
CPU / 内存 / 系统：psutil + platform + sysctl (macOS)
"""

from dataclasses import dataclass
import json
import os
import platform
import shutil
import subprocess
import psutil


def _run_sysctl(key: str) -> str:
    """在 macOS 上安全读取 sysctl 键值"""
    try:
        res = subprocess.run(
            ["sysctl", "-n", key],
            capture_output=True, text=True, timeout=3
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def _get_macos_gpu_info():
    """在 macOS (Apple Silicon / Intel) 上采集 GPU 与 Metal 统一内存信息"""
    vm = psutil.virtual_memory()
    total_ram_mb = round(vm.total / (1024 ** 2))
    used_ram_mb = round((vm.total - vm.available) / (1024 ** 2))
    mem_used_pct = round(vm.percent, 1)

    chip = _run_sysctl("machdep.cpu.brand_string") or platform.processor() or "Apple Silicon"
    mac_ver = platform.mac_ver()[0] or platform.release()
    arch = platform.machine()

    gpu_model = f"{chip} Integrated GPU (Metal)"
    vendor = "Apple"
    vram_mb = round(total_ram_mb * 0.75) if "Apple" in chip or arch == "arm64" else 0
    note = "via Apple Metal (Unified Memory, ~75% RAM)"

    # 尝试补充 system_profiler SPDisplaysDataType 信息
    try:
        res = subprocess.run(
            ["system_profiler", "SPDisplaysDataType", "-json"],
            capture_output=True, text=True, timeout=5
        )
        if res.returncode == 0 and res.stdout.strip():
            sp_data = json.loads(res.stdout)
            displays = sp_data.get("SPDisplaysDataType", [])
            if displays:
                d0 = displays[0]
                sp_model = d0.get("sppci_model") or d0.get("_name")
                if sp_model and sp_model != "spdisplays_display":
                    gpu_model = sp_model
                sp_cores = d0.get("sppci_cores")
                if sp_cores:
                    gpu_model = f"{gpu_model} ({sp_cores}-core)"
                sp_vram = d0.get("spdisplays_vram") or d0.get("sppci_vram")
                if sp_vram and isinstance(sp_vram, str) and "GB" in sp_vram:
                    try:
                        gb_val = float(sp_vram.split()[0])
                        vram_mb = round(gb_val * 1024)
                        note = "via system_profiler"
                    except ValueError:
                        pass
    except Exception:
        pass

    return {
        'model': gpu_model,
        'vendor': vendor,
        'total_memory_mb': vram_mb,
        'current_memory_mb': used_ram_mb if vram_mb > 0 else 0,
        'memory_used_percent': mem_used_pct if vram_mb > 0 else 0.0,
        'temperature_c': 0.0,
        'gpu_load_percent': 0.0,
        'driver_version': f"macOS {mac_ver} Metal",
        'cuda': 'Metal (MPS)',
        'accelerated': True,
        'detect_note': note,
    }


def _try_pynvml():
    """使用 pynvml 库读取 GPU 信息。成功返回 dict，失败返回 None。"""
    try:
        from pynvml import (
            nvmlInit, nvmlShutdown, nvmlDeviceGetCount,
            nvmlDeviceGetHandleByIndex, nvmlDeviceGetName,
            nvmlDeviceGetTemperature, nvmlDeviceGetMemoryInfo,
            nvmlDeviceGetUtilizationRates, NVML_TEMPERATURE_GPU,
            nvmlSystemGetDriverVersion,
        )
    except ImportError:
        return None

    try:
        nvmlInit()
        try:
            count = nvmlDeviceGetCount()
            if count <= 0:
                return None

            handle = nvmlDeviceGetHandleByIndex(0)

            name = nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode('utf-8', 'replace')

            try:
                temp = float(nvmlDeviceGetTemperature(handle, NVML_TEMPERATURE_GPU))
            except Exception:
                temp = 0.0

            mem = nvmlDeviceGetMemoryInfo(handle)
            mem_total_mb = round(mem.total / (1024 ** 2))
            mem_used_mb = round(mem.used / (1024 ** 2))
            mem_used_pct = round(mem.used / mem.total * 100, 1) if mem.total > 0 else 0.0

            util = nvmlDeviceGetUtilizationRates(handle)
            gpu_load = float(util.gpu)

            try:
                driver = nvmlSystemGetDriverVersion()
                if isinstance(driver, bytes):
                    driver = driver.decode('utf-8', 'replace')
            except Exception:
                driver = 'N/A'

            return {
                'model': name,
                'vendor': 'NVIDIA',
                'total_memory_mb': mem_total_mb,
                'current_memory_mb': mem_used_mb,
                'memory_used_percent': mem_used_pct,
                'temperature_c': temp,
                'gpu_load_percent': gpu_load,
                'driver_version': driver or 'N/A',
                'cuda': 'N/A',
                'accelerated': True,
                'detect_note': 'via pynvml',
            }
        finally:
            try:
                nvmlShutdown()
            except Exception:
                pass
    except Exception as e:
        return {
            'model': 'N/A', 'vendor': 'N/A', 'total_memory_mb': 0,
            'current_memory_mb': 0, 'memory_used_percent': 0.0,
            'temperature_c': 0.0, 'gpu_load_percent': 0.0,
            'driver_version': 'N/A', 'cuda': 'N/A', 'accelerated': False,
            'detect_note': f'pynvml 初始化失败: {e}',
        }


def _find_nvidia_smi():
    """多路探测 nvidia-smi 可执行文件"""
    if platform.system() == 'Windows':
        sysnative = r"C:\Windows\Sysnative\nvidia-smi.exe"
        if os.path.isfile(sysnative):
            return sysnative

    found = shutil.which("nvidia-smi")
    if found:
        return found

    candidates = [
        r"C:\Windows\System32\nvidia-smi.exe",
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c

    if platform.system() == 'Windows':
        try:
            base = r"C:\Windows\System32\DriverStore\FileRepository"
            if os.path.isdir(base):
                for root, _dirs, files in os.walk(base):
                    if "nvidia-smi.exe" in files:
                        return os.path.join(root, "nvidia-smi.exe")
        except Exception:
            pass

    return None


def get_gpu_info():
    """获取 GPU 信息：macOS 走 Metal 检测；其余平台优先 pynvml，回退 nvidia-smi"""
    if platform.system() == 'Darwin':
        return _get_macos_gpu_info()

    gpu = _try_pynvml()
    if gpu is not None and gpu.get('model', 'N/A') != 'N/A':
        return gpu

    gpu = {
        'model': 'N/A',
        'vendor': 'N/A',
        'total_memory_mb': 0,
        'current_memory_mb': 0,
        'memory_used_percent': 0.0,
        'temperature_c': 0.0,
        'gpu_load_percent': 0.0,
        'driver_version': 'N/A',
        'cuda': 'N/A',
        'accelerated': False,
        'detect_note': '',
    }

    exe = _find_nvidia_smi()
    if not exe:
        gpu['detect_note'] = 'nvidia-smi 未找到（已探测 PATH / System32 / Sysnative / DriverStore）'
        return gpu

    try:
        result = subprocess.run(
            [
                exe,
                "--query-gpu=index,name,temperature.gpu,memory.total,memory.used,memory.free,utilization.gpu,driver_version,cuda_version",
                "--format=csv,noheader,nounits"
            ],
            capture_output=True,
            text=True,
            timeout=10
        )

        if result.returncode != 0:
            gpu['detect_note'] = f'nvidia-smi 执行失败 (code={result.returncode}): {result.stderr.strip()[:120]}'
            return gpu

        if not result.stdout.strip():
            gpu['detect_note'] = 'nvidia-smi 输出为空（可能无 NVIDIA GPU 或无权限）'
            return gpu

        lines = result.stdout.strip().split('\n')
        for line in lines:
            parts = [p.strip() for p in line.split(',')]
            if len(parts) < 9:
                continue

            try:
                cuda_raw = parts[-1]
                driver_raw = parts[-2]
                util_raw = parts[-3]
                used_raw = parts[-5]
                total_raw = parts[-6]
                temp_raw = parts[-7]
                idx_raw = parts[0]
                name_raw = ' '.join(p for p in parts[1:-7] if p)

                idx = int(idx_raw)
                if idx != 0:
                    continue
                model = name_raw or 'N/A'
                mem_total = int(total_raw)
                mem_used = int(used_raw)
                temp = float(temp_raw) if temp_raw not in ('N/A', '') else 0.0
                util = float(util_raw) if util_raw not in ('N/A', '') else 0.0

                gpu['model'] = model
                gpu['vendor'] = 'NVIDIA'
                gpu['total_memory_mb'] = mem_total
                gpu['current_memory_mb'] = mem_used
                gpu['memory_used_percent'] = round(mem_used / mem_total * 100, 1) if mem_total > 0 else 0.0
                gpu['temperature_c'] = temp
                gpu['gpu_load_percent'] = util
                gpu['driver_version'] = driver_raw or 'N/A'
                gpu['cuda'] = cuda_raw if cuda_raw not in ('N/A', '') else 'N/A'
                gpu['accelerated'] = True
                gpu['detect_note'] = 'via nvidia-smi'
            except (ValueError, IndexError):
                continue
    except Exception as e:
        gpu['detect_note'] = f'nvidia-smi 探测异常: {e}'

    return gpu


def get_cpu_info():
    """获取 CPU 信息（兼容 Windows / Linux / macOS）"""
    cpu = {
        'model': 'N/A',
        'cores': 0,
        'threads': 0,
        'frequency_mhz': 0.0,
    }

    try:
        try:
            freq = psutil.cpu_freq()
            if freq and freq.current:
                cpu['frequency_mhz'] = round(freq.current, 1)
        except Exception:
            cpu['frequency_mhz'] = 0.0

        cpu['cores'] = psutil.cpu_count(logical=False) or 0
        cpu['threads'] = psutil.cpu_count(logical=True) or 0

        system = platform.system()
        if system == 'Darwin':
            brand = _run_sysctl("machdep.cpu.brand_string")
            cpu['model'] = brand or platform.processor() or platform.machine() or 'Apple Silicon'
            if cpu['frequency_mhz'] == 0.0:
                hz = _run_sysctl("hw.cpufrequency")
                if hz and hz.isdigit():
                    cpu['frequency_mhz'] = round(int(hz) / 1_000_000, 1)
        elif system == 'Windows':
            try:
                result = subprocess.run(
                    ["wmic", "cpu", "get", "name"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    lines = result.stdout.strip().split('\n')
                    if len(lines) >= 2:
                        cpu['model'] = lines[1].strip()
            except Exception:
                cpu['model'] = platform.processor() or 'N/A'
        else:
            try:
                with open('/proc/cpuinfo', 'r') as f:
                    for line in f:
                        if line.startswith('model name'):
                            cpu['model'] = line.split(':')[1].strip()
                            break
            except Exception:
                cpu['model'] = platform.machine() or 'N/A'

        if not cpu['model'] or cpu['model'] == 'N/A':
            cpu['model'] = platform.processor() or platform.machine() or 'N/A'

    except Exception:
        cpu['model'] = platform.processor() or 'N/A'

    return cpu


def get_memory_info():
    """获取内存信息"""
    memory = {
        'total_gb': 0.0,
        'available_gb': 0.0,
        'used_percent': 0.0,
    }

    try:
        vm = psutil.virtual_memory()
        memory['total_gb'] = round(vm.total / (1024 ** 3), 1)
        memory['available_gb'] = round(vm.available / (1024 ** 3), 1)
        memory['used_percent'] = round(vm.percent, 1)
    except Exception:
        pass

    return memory


def get_os_info():
    """获取操作系统信息"""
    os_info = {
        'name': 'Unknown',
        'version': 'Unknown',
        'architecture': 'Unknown',
        'is_64bit': True,
    }

    try:
        system = platform.system()
        os_info['name'] = 'macOS' if system == 'Darwin' else system
        os_info['is_64bit'] = platform.architecture()[0] == '64bit'

        if system == 'Windows':
            os_info['version'] = platform.win32_ver()[1] or platform.release()
        elif system == 'Linux':
            os_info['version'] = platform.freedesktop_os_release().get('PRETTY_NAME', '') or platform.release()
        elif system == 'Darwin':
            os_info['version'] = platform.mac_ver()[0] or platform.release()

        os_info['architecture'] = platform.machine()
    except Exception:
        pass

    return os_info


@dataclass
class _CPUInfoView:
    model: str = "N/A"
    cores: int = 0
    threads: int = 0
    current_frequency_mhz: float = 0.0


@dataclass
class _MemoryInfoView:
    total_gb: float = 0.0
    available_gb: float = 0.0
    percent_used: float = 0.0


@dataclass
class _GPUInfoView:
    model: str = "N/A"
    vendor: str = "N/A"
    total_memory_mb: int = 0
    current_memory_mb: int = 0
    driver_version: str = "N/A"
    cuda_version: str = "N/A"
    is_accelerated: bool = False


@dataclass
class _OSInfoView:
    name: str = "Unknown"
    version: str = "Unknown"
    architecture: str = "Unknown"
    is_64bit: bool = True


class HardwareInfo(dict):
    """混合返回类型：既可作为 dict（backend.py），也可通过属性访问（gui_app.py / cli.py / test_phase1.py）"""

    @property
    def cpu_info(self) -> _CPUInfoView:
        c = self.get('data', {}).get('cpu', {})
        return _CPUInfoView(
            model=c.get('model', 'N/A'),
            cores=c.get('cores', 0),
            threads=c.get('threads', 0),
            current_frequency_mhz=c.get('frequency_mhz', 0.0),
        )

    @property
    def memory_info(self) -> _MemoryInfoView:
        m = self.get('data', {}).get('memory', {})
        return _MemoryInfoView(
            total_gb=m.get('total_gb', 0.0),
            available_gb=m.get('available_gb', 0.0),
            percent_used=m.get('used_percent', 0.0),
        )

    @property
    def gpu_info(self) -> _GPUInfoView:
        g = self.get('data', {}).get('gpu', {})
        return _GPUInfoView(
            model=g.get('model', 'N/A'),
            vendor=g.get('vendor', 'N/A'),
            total_memory_mb=g.get('total_memory_mb', 0),
            current_memory_mb=g.get('current_memory_mb', 0),
            driver_version=g.get('driver_version', 'N/A'),
            cuda_version=g.get('cuda', 'N/A'),
            is_accelerated=g.get('accelerated', False),
        )

    @property
    def os_info(self) -> _OSInfoView:
        o = self.get('data', {}).get('os', {})
        return _OSInfoView(
            name=o.get('name', 'Unknown'),
            version=o.get('version', 'Unknown'),
            architecture=o.get('architecture', 'Unknown'),
            is_64bit=o.get('is_64bit', True),
        )

    def to_dict(self):
        return dict(self)

    def __str__(self) -> str:
        return (
            f"OS: {self.os_info.name} {self.os_info.version} ({self.os_info.architecture})\n"
            f"CPU: {self.cpu_info.model} ({self.cpu_info.cores}C/{self.cpu_info.threads}T)\n"
            f"RAM: {self.memory_info.total_gb:.1f} GB (可用 {self.memory_info.available_gb:.1f} GB)\n"
            f"GPU: {self.gpu_info.model} ({self.gpu_info.total_memory_mb} MB, {self.gpu_info.cuda_version})"
        )


def scan_hardware():
    """主扫描函数：返回完整硬件信息"""
    try:
        return HardwareInfo({
            'success': True,
            'is_mock': False,
            'data': {
                'gpu': get_gpu_info(),
                'cpu': get_cpu_info(),
                'memory': get_memory_info(),
                'os': get_os_info(),
            },
        })
    except Exception as e:
        print(f"[scan_hardware] 扫描失败：{e}")
        return HardwareInfo({
            'success': False,
            'is_mock': True,
            'error': str(e),
            'data': {
                'cpu': {'model': 'N/A', 'cores': 0, 'threads': 0, 'frequency_mhz': 0.0},
                'memory': {'total_gb': 0.0, 'available_gb': 0.0, 'used_percent': 0.0},
                'gpu': {
                    'model': 'Generic GPU', 'vendor': 'N/A', 'total_memory_mb': 0,
                    'current_memory_mb': 0, 'memory_used_percent': 0.0,
                    'temperature_c': 0.0, 'gpu_load_percent': 0.0,
                    'driver_version': 'N/A', 'cuda': 'N/A', 'accelerated': False,
                },
                'os': {'name': 'Unknown', 'version': 'Unknown', 'architecture': 'Unknown', 'is_64bit': True},
            }
        })


def get_hardware_info():
    """返回扁平化硬件字典（供 monitor_service.py 使用）"""
    return scan_hardware().get('data', {})


class HardwareScanner:
    """硬件扫描器类（兼容旧接口）"""

    PLATFORM_NAME = platform.system()

    def __init__(self):
        self._info = None
        self._is_mock = False

    @property
    def hardware_info(self):
        return self._info

    @property
    def is_mock(self):
        return self._is_mock

    def scan(self):
        self._info = scan_hardware()
        self._is_mock = self._info.get('is_mock', False)
        return self._info


BaseHardwareScanner = HardwareScanner


def get_hardware_scanner():
    """工厂函数"""
    return HardwareScanner()
