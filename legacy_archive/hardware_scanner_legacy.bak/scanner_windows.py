# Atropine 阿托品 - Windows 硬件扫描器

"""
scanner_windows.py - Windows 平台专用硬件扫描器

利用 WMI（Windows Management Instrumentation）和 pywin32 进行深度系统信息采集
特别优化了 NVIDIA GPU 信息的获取
"""

import platform
import psutil
from typing import List, Optional
from datetime import datetime

try:
    import wmi
    import win32api
    import win32con
    import win32com.client
    from win32com.client import Dispatch
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False
    print("[警告] pywin32 未安装，部分 Windows 功能将受限")


from .base_scanner import (
    BaseHardwareScanner,
    HardwareInfo,
    OsInfo,
    CpuInfo,
    MemoryInfo,
    GpuInfo,
    StorageInfo
)


class WindowsHardwareScanner(BaseHardwareScanner):
    """Windows 平台硬件扫描器

    使用 WMI 查询和 Win32 API 进行深度信息采集
    """

    PLATFORM_NAME = "windows"

    def __init__(self):
        self.cmi = None
        self._init_wmi()

    def _init_wmi(self):
        """初始化 WMI 连接"""
        if not WIN32_AVAILABLE:
            return

        try:
            self.cmi = wmi.WMI()
        except Exception as e:
            print(f"[警告] 无法初始化 WMI 连接：{e}")
            self.cmi = None

    def quick_check(self) -> bool:
        """检查 Windows 扫描器是否可用"""
        if not WIN32_AVAILABLE:
            return False

        try:
            self._init_wmi()
            return self.cmi is not None or super().quick_check()
        except Exception:
            return False

    def _scan_os_info(self) -> OsInfo:
        """扫描操作系统信息"""
        os_info = OsInfo()

        # 使用 platform 模块获取基本信息
        os_info.architecture = platform.machine()
        os_info.is_64bit = platform.architecture()[0] == '64bit'

        # 尝试通过 WMI 获取详细信息
        if self.cmi:
            try:
                os_list = self.cmi.Win32_OperatingSystem()
                for os_item in os_list:
                    os_info.name = os_item.Caption or ""
                    os_info.version = os_item.Version or ""
                    os_info.build = os_item.BuildNumber or ""

                    # 解析版本号
                    if "Windows 11" in os_info.name:
                        os_info.name = "Windows 11"
                    elif "Windows 10" in os_info.name:
                        os_info.name = "Windows 10"
            except Exception as e:
                print(f"[OS 扫描警告] {e}")

        # fallback 使用 platform 信息
        if not os_info.name:
            os_info.name = platform.system()
            os_info.version = platform.release()

        return os_info

    def _scan_cpu_info(self) -> CpuInfo:
        """扫描 CPU 信息"""
        cpu_info = CpuInfo()

        # 核心数与线程数
        cpu_info.cores = psutil.cpu_count(logical=False) or 0
        cpu_info.threads = psutil.cpu_count(logical=True) or 0

        # 当前频率
        try:
            frequencies = psutil.cpu_freq(percpu=False)
            if frequencies:
                cpu_info.current_frequency_mhz = frequencies.current or 0
        except Exception:
            pass

        # CPU 型号
        if self.cmi and WIN32_AVAILABLE:
            try:
                processors = self.cmi.Win32_Processor()
                if processors:
                    # 取第一个处理器作为代表（多 CPU 情况极少）
                    cpu_info.model = processors[0].Name or ""
            except Exception as e:
                print(f"[CPU 扫描警告] {e}")

        # fallback 使用 platform 信息
        if not cpu_info.model:
            cpu_info.model = platform.processor() or "Unknown"

        # 架构映射
        arch_map = {
            "x86_64": "x64",
            "AMD64": "x64",
            "x64": "x64",
            "ARM64": "arm64",
            "aarch64": "arm64",
        }
        cpu_info.architecture = arch_map.get(
            platform.machine(),
            platform.machine()
        )

        return cpu_info

    def _scan_memory_info(self) -> MemoryInfo:
        """扫描内存信息"""
        memory_info = MemoryInfo()

        try:
            vmem = psutil.virtual_memory()

            # 转换为 GB
            memory_info.total_gb = round(vmem.total / (1024 ** 3), 1)
            memory_info.available_gb = round(vmem.available / (1024 ** 3), 1)
            memory_info.percent_used = round(vmem.percent, 1)

        except Exception as e:
            print(f"[内存扫描警告] {e}")
            memory_info.error = str(e)

        return memory_info

    def _scan_gpu_info(self) -> GpuInfo:
        """扫描 GPU 信息（重点：NVIDIA GPU 优化）"""
        gpu_info = GpuInfo()

        # 方法 1：通过 WMI 获取 GPU 基本信息
        if self.cmi and WIN32_AVAILABLE:
            try:
                adapters = self.cmi.Win32_VideoController()
                if adapters:
                    # 取第一个显卡作为主 GPU
                    adapter = adapters[0]

                    gpu_info.model = adapter.Name or ""
                    gpu_info.vendor = self._detect_vendor(gpu_info.model)

                    # 显存（转换为 MB）
                    if hasattr(adapter, 'AdapterRAM') and adapter.AdapterRAM:
                        gpu_info.total_memory_mb = round(adapter.AdapterRAM / (1024 * 1024))

                    # 驱动版本
                    if hasattr(adapter, 'DriverVersion'):
                        gpu_info.driver_version = adapter.DriverVersion or ""

                    # 检测是否为 NVIDIA
                    if "NVIDIA" in gpu_info.model or "GeForce" in gpu_info.model:
                        gpu_info.vendor = "NVIDIA"
                        # 尝试获取 CUDA 版本
                        gpu_info.cuda_version = self._get_cuda_version()
                        gpu_info.is_accelerated = True

            except Exception as e:
                print(f"[GPU 扫描警告 - WMI]: {e}")

        # 方法 2：如果 WMI 失败，尝试 pynvml（NVIDIA 专用）
        if not gpu_info.model or not gpu_info.is_accelerated:
            gpu_info = self._scan_gpu_with_pynvml()

        # fallback
        if not gpu_info.model:
            gpu_info.model = "Unknown GPU"

        return gpu_info

    def _detect_vendor(self, model_string: str) -> str:
        """根据型号字符串推断厂商"""
        model_lower = model_string.lower()

        if "nvidia" in model_lower or "geforce" in model_lower or "rtx" in model_lower:
            return "NVIDIA"
        elif "amd" in model_lower or "radeon" in model_lower:
            return "AMD"
        elif "intel" in model_lower or "hd graphics" in model_lower:
            return "Intel"
        else:
            return "Unknown"

    def _get_cuda_version(self) -> Optional[str]:
        """获取 CUDA 版本（仅适用于 NVIDIA GPU）"""
        cuda_versions = [
            "12.2", "12.1", "12.0", "11.8", "11.7", "11.6", "11.4", "11.3", "11.2", "11.1", "11.0"
        ]

        # 尝试从系统路径读取 CUDA 版本
        import os

        # 常见 CUDA 安装路径
        cuda_paths = [
            r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA",
            r"C:\CUDA",
            r"C:\ProgramData\Choco\CUDA"
        ]

        for base_path in cuda_paths:
            if os.path.exists(base_path):
                try:
                    versions = os.listdir(base_path)
                    for version in sorted(versions, reverse=True):
                        if any(v in version for v in cuda_versions):
                            return version
                except Exception:
                    continue

        # 尝试通过 nvidia-smi 获取
        try:
            import subprocess
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return "detected_from_nvidia-smi"
        except Exception:
            pass

        return None

    def _scan_gpu_with_pynvml(self) -> GpuInfo:
        """使用 pynvml 扫描 NVIDIA GPU（备用方案）"""
        gpu_info = GpuInfo()

        try:
            import pynvml

            # 初始化
            pynvml.nvmlInit()

            # 获取设备数量
            device_count = pynvml.nvmlDeviceGetCount()

            if device_count > 0:
                # 获取第一个 GPU
                handle = pynvml.nvmlDeviceGetHandleByIndex(0)

                # 型号
                gpu_info.model = pynvml.nvmlDeviceGetName(handle).decode('utf-8')
                gpu_info.vendor = "NVIDIA"

                # 显存
                mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
                gpu_info.total_memory_mb = mem_info.total // (1024 * 1024)

                # 驱动版本
                driver_version = pynvml.nvmlDeviceGetDriverVersion(handle).decode('utf-8')
                gpu_info.driver_version = driver_version

                # CUDA 支持
                gpu_info.is_accelerated = True
                gpu_info.cuda_version = "configured"  # 假设已配置

                # 清理
                pynvml.nvmlShutdown()

        except pynvml.NVMLError:
            # pynvml 未安装或无 NVIDIA GPU
            pass
        except Exception as e:
            print(f"[pynvml 扫描警告] {e}")

        return gpu_info

    def _scan_storage_info(self) -> List[StorageInfo]:
        """扫描存储设备信息"""
        storage_list = []

        try:
            import psutil

            # 获取所有挂载点
            partitions = psutil.disk_partitions()

            for partition in partitions:
                # 只关注本地硬盘（排除网络盘、光驱等）
                if partition.device.startswith('\\\\') or \
                   'CD-ROM' in partition.fstype:
                    continue

                try:
                    usage = psutil.disk_usage(partition.mountpoint)

                    storage = StorageInfo(
                        drive_letter=partition.device.replace('\\', ''),
                        total_gb=round(usage.total / (1024 ** 3), 1),
                        free_gb=round(usage.free / (1024 ** 3), 1),
                        percent_used=round(usage.percent, 1)
                    )

                    storage_list.append(storage)

                except Exception:
                    continue

        except Exception as e:
            print(f"[存储扫描警告] {e}")

        return storage_list

    def scan(self) -> HardwareInfo:
        """执行完整硬件扫描（覆盖基类方法添加错误处理）"""
        info = super().scan()

        # 添加额外 Windows 特定信息
        info.platform_details = {
            "win32_available": WIN32_AVAILABLE,
            "wmi_initialized": self.cmi is not None
        }

        return info


def get_hardware_scanner() -> Optional[BaseHardwareScanner]:
    """工厂函数：根据当前平台返回合适的扫描器实例

    Returns:
        BaseHardwareScanner: 硬件扫描器实例，或 None（如果无法初始化）
    """
    system = platform.system()

    if system == "Windows":
        scanner = WindowsHardwareScanner()
        if scanner.quick_check():
            return scanner
        else:
            print("[错误] Windows 扫描器初始化失败")
            return None

    elif system == "Linux":
        from .scanner_linux import LinuxHardwareScanner
        scanner = LinuxHardwareScanner()
        if scanner.quick_check():
            return scanner
        else:
            print("[错误] Linux 扫描器初始化失败")
            return None

    else:
        print(f"[警告] 未知平台：{system}，尝试使用基础扫描器")
        return None


if __name__ == "__main__":
    # 本地测试入口
    print("Atropine - Windows 硬件扫描器测试")
    print("=" * 50)

    scanner = get_hardware_scanner()

    if scanner:
        info = scanner.scan()
        print(info)
        print("\nJSON 格式输出:")
        print(info.to_dict())
    else:
        print("[错误] 无法初始化硬件扫描器")
