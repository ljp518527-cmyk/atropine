# Atropine 阿托品 - 硬件扫描器模块

"""
hardware_scanner/ - 硬件信息采集模块

负责自动采集系统的硬件信息，包括：
- CPU 型号、核心数、架构
- 内存总量与可用量
- GPU 型号、显存大小、驱动版本
- 操作系统信息
"""

from .base_scanner import BaseHardwareScanner, HardwareInfo
from .scanner_windows import WindowsHardwareScanner, get_hardware_scanner as _get_windows_scanner
from .scanner_linux import LinuxHardwareScanner, get_hardware_scanner as _get_linux_scanner

__all__ = [
    "BaseHardwareScanner",
    "HardwareInfo",
    "WindowsHardwareScanner",
    "LinuxHardwareScanner",
    "get_hardware_scanner"
]

def get_hardware_scanner():
    """工厂函数：根据当前平台返回合适的扫描器实例"""
    try:
        import platform
        system = platform.system()

        if system == "Windows":
            scanner = _get_windows_scanner()
            if scanner and scanner.quick_check():
                return scanner
        elif system == "Linux":
            scanner = _get_linux_scanner()
            if scanner and scanner.quick_check():
                return scanner

        # 如果专用扫描器失败，尝试使用通用检测
        from .base_scanner import BaseHardwareScanner
        class FallbackScanner(BaseHardwareScanner):
            PLATFORM_NAME = "fallback"

            def _scan_os_info(self):
                import platform
                info = type('OsInfo', (), {
                    'name': platform.system(),
                    'version': platform.release(),
                    'build': '',
                    'architecture': platform.machine(),
                    'is_64bit': platform.architecture()[0] == '64bit'
                })()
                return info

            def _scan_cpu_info(self):
                import psutil
                info = type('CpuInfo', (), {
                    'model': platform.processor() or 'Unknown',
                    'cores': psutil.cpu_count(logical=False) or 0,
                    'threads': psutil.cpu_count(logical=True) or 0,
                    'current_frequency_mhz': 0.0,
                    'architecture': platform.machine()
                })()
                return info

            def _scan_memory_info(self):
                import psutil
                vmem = psutil.virtual_memory()
                info = type('MemoryInfo', (), {
                    'total_gb': round(vmem.total / (1024 ** 3), 1),
                    'available_gb': round(vmem.available / (1024 ** 3), 1),
                    'percent_used': round(vmem.percent, 1)
                })()
                return info

            def _scan_gpu_info(self):
                info = type('GpuInfo', (), {
                    'vendor': 'Unknown',
                    'model': 'Generic GPU',
                    'total_memory_mb': 0,
                    'driver_version': '',
                    'cuda_version': None,
                    'is_accelerated': False
                })()
                return info

        return FallbackScanner()

    except Exception as e:
        print(f"[硬件扫描器警告] 初始化失败：{e}")
        return None
