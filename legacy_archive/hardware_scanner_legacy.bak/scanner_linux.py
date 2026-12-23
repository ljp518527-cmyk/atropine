# Atropine 阿托品 - Linux 硬件扫描器

"""
scanner_linux.py - Linux 平台专用硬件扫描器

使用 lshw、nvidia-smi、/proc 文件系统等进行信息采集
"""

import platform
import psutil
from typing import List, Optional
import subprocess
import re

from .base_scanner import (
    BaseHardwareScanner,
    OsInfo,
    CpuInfo,
    MemoryInfo,
    GpuInfo,
    StorageInfo
)


class LinuxHardwareScanner(BaseHardwareScanner):
    """Linux 平台硬件扫描器"""

    PLATFORM_NAME = "linux"

    def quick_check(self) -> bool:
        """检查 Linux 扫描器是否可用"""
        try:
            _ = psutil.cpu_count()
            return True
        except Exception:
            return False

    def _scan_os_info(self) -> OsInfo:
        """扫描操作系统信息"""
        os_info = OsInfo()

        # 尝试读取 /etc/os-release
        try:
            with open('/etc/os-release', 'r') as f:
                content = f.read()

                for line in content.split('\n'):
                    if line.startswith('NAME='):
                        os_info.name = line.split('=')[1].strip('"')
                    elif line.startswith('VERSION='):
                        version_str = line.split('=')[1].strip('"')
                        # 提取版本号
                        match = re.search(r'\(([^)]+)\)', version_str)
                        os_info.version = match.group(1) if match else version_str
                    elif line.startswith('ID='):
                        pass  # 可选的 ID 字段
        except FileNotFoundError:
            # fallback 使用 platform
            os_info.name = platform.system()
            os_info.version = platform.release()

        # 架构与位数
        machine = platform.machine()
        os_info.architecture = machine
        os_info.is_64bit = machine in ['x86_64', 'aarch64']

        # 内核版本
        try:
            os_info.build = platform.version()
        except Exception:
            pass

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
            if frequencies and frequencies.current:
                cpu_info.current_frequency_mhz = round(frequencies.current, 1)
        except Exception:
            pass

        # CPU 型号
        try:
            with open('/proc/cpuinfo', 'r') as f:
                for line in f:
                    if line.startswith('model name'):
                        cpu_info.model = line.split(':')[1].strip()
                        break
        except FileNotFoundError:
            cpu_info.model = platform.processor() or "Unknown"

        return cpu_info

    def _scan_memory_info(self) -> MemoryInfo:
        """扫描内存信息"""
        memory_info = MemoryInfo()

        try:
            vmem = psutil.virtual_memory()

            memory_info.total_gb = round(vmem.total / (1024 ** 3), 1)
            memory_info.available_gb = round(vmem.available / (1024 ** 3), 1)
            memory_info.percent_used = round(vmem.percent, 1)

        except Exception as e:
            print(f"[内存扫描警告] {e}")

        return memory_info

    def _scan_gpu_info(self) -> GpuInfo:
        """扫描 GPU 信息"""
        gpu_info = GpuInfo()

        # 优先尝试 nvidia-smi
        gpu_info = self._scan_nvidia_gpu(gpu_info)

        # 如果不是 NVIDIA，尝试其他 GPU
        if not gpu_info.vendor or gpu_info.vendor == "Unknown":
            gpu_info = self._scan_amd_gpu(gpu_info)
            gpu_info = self._scan_intel_gpu(gpu_info)

        # fallback
        if not gpu_info.model:
            gpu_info.model = "Unknown GPU"

        return gpu_info

    def _scan_nvidia_gpu(self, gpu_info: GpuInfo) -> GpuInfo:
        """使用 nvidia-smi 扫描 NVIDIA GPU"""
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=index,name,memory.total,driver_version,cuda_version",
                 "--format=csv,noheader"],
                capture_output=True,
                text=True,
                timeout=10
            )

            if result.returncode == 0 and result.stdout.strip():
                lines = result.stdout.strip().split('\n')
                if lines:
                    parts = [p.strip() for p in lines[0].split(',')]

                    if len(parts) >= 2:
                        gpu_info.model = parts[1]
                        gpu_info.vendor = "NVIDIA"
                        gpu_info.is_accelerated = True

                        # 显存转换为 MB
                        if len(parts) >= 3 and parts[2]:
                            mem_str = parts[2].replace(' MiB', '').strip()
                            gpu_info.total_memory_mb = int(mem_str)

                        # 驱动版本
                        if len(parts) >= 4:
                            gpu_info.driver_version = parts[3]

                        # CUDA 版本
                        if len(parts) >= 5 and parts[4]:
                            gpu_info.cuda_version = parts[4].strip()

        except FileNotFoundError:
            # nvidia-smi 未安装
            pass
        except subprocess.TimeoutExpired:
            pass
        except Exception as e:
            print(f"[NVIDIA 扫描警告] {e}")

        return gpu_info

    def _scan_amd_gpu(self, gpu_info: GpuInfo) -> GpuInfo:
        """尝试扫描 AMD GPU（rocminfo 或 lspci）"""
        try:
            # 尝试 rocminfo
            result = subprocess.run(
                ["rocminfo"],
                capture_output=True,
                text=True,
                timeout=10
            )

            if result.returncode == 0:
                match = re.search(r'Name:\s*(.+)', result.stdout)
                if match:
                    gpu_info.model = match.group(1).strip()
                    gpu_info.vendor = "AMD"

        except FileNotFoundError:
            # 尝试 lspci
            try:
                result = subprocess.run(
                    ["lspci"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )

                if result.returncode == 0:
                    # 查找 VGA 或 3D 控制器
                    lines = result.stdout.split('\n')
                    for line in lines[:20]:  # 只扫描前 20 行
                        if ('VGA' in line or '3D' in line) and 'AMD' in line:
                            gpu_info.vendor = "AMD"
                            gpu_info.model = line.split('(')[-1].rstrip(']').strip()
                            break

            except Exception:
                pass

        return gpu_info

    def _scan_intel_gpu(self, gpu_info: GpuInfo) -> GpuInfo:
        """尝试扫描 Intel GPU"""
        try:
            result = subprocess.run(
                ["lspci"],
                capture_output=True,
                text=True,
                timeout=5
            )

            if result.returncode == 0:
                lines = result.stdout.split('\n')
                for line in lines[:20]:
                    if 'VGA' in line and 'Intel' in line:
                        gpu_info.vendor = "Intel"
                        gpu_info.model = line.split('(')[-1].rstrip(']').strip()
                        break

        except Exception:
            pass

        return gpu_info

    def _scan_storage_info(self) -> List[StorageInfo]:
        """扫描存储设备信息"""
        storage_list = []

        try:
            partitions = psutil.disk_partitions()

            for partition in partitions:
                # 排除网络盘和特殊文件系统
                if partition.device.startswith('/') and \
                   partition.fstype in ['ext4', 'xfs', 'btrfs', 'vfat', 'ntfs']:
                    try:
                        usage = psutil.disk_usage(partition.mountpoint)

                        storage = StorageInfo(
                            drive_letter=partition.mountpoint.rstrip('/'),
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


def get_hardware_scanner() -> Optional[BaseHardwareScanner]:
    """工厂函数：返回 Linux 扫描器实例"""
    scanner = LinuxHardwareScanner()
    if scanner.quick_check():
        return scanner
    else:
        print("[错误] Linux 扫描器初始化失败")
        return None


if __name__ == "__main__":
    print("Atropine - Linux 硬件扫描器测试")
    print("=" * 50)

    scanner = get_hardware_scanner()

    if scanner:
        info = scanner.scan()
        print(info)
    else:
        print("[错误] 无法初始化硬件扫描器")
