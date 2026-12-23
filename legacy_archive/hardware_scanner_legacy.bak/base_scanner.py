# Atropine 阿托品 - 硬件扫描器模块

"""
base_scanner.py - 硬件扫描基础接口

定义了所有平台扫描器必须实现的抽象基类和数据结构
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
import platform
import psutil


@dataclass
class GpuInfo:
    """GPU 信息数据结构"""
    vendor: str = ""                    # GPU 厂商 (NVIDIA/AMD/Intel)
    model: str = ""                     # GPU 型号
    total_memory_mb: int = 0            # 总显存（MB）
    driver_version: str = ""            # 驱动版本
    cuda_version: Optional[str] = None  # CUDA 版本（NVIDIA 专用）
    is_accelerated: bool = False        # 是否支持加速

    def to_dict(self) -> Dict[str, Any]:
        return {
            "vendor": self.vendor,
            "model": self.model,
            "total_memory_mb": self.total_memory_mb,
            "driver_version": self.driver_version,
            "cuda_version": self.cuda_version,
            "is_accelerated": self.is_accelerated
        }


@dataclass
class CpuInfo:
    """CPU 信息数据结构"""
    model: str = ""                     # CPU 型号
    cores: int = 0                      # 物理核心数
    threads: int = 0                    # 逻辑线程数
    current_frequency_mhz: float = 0.0  # 当前频率（MHz）
    architecture: str = ""              # 架构（x64/x86/arm64）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "cores": self.cores,
            "threads": self.threads,
            "current_frequency_mhz": self.current_frequency_mhz,
            "architecture": self.architecture
        }


@dataclass
class MemoryInfo:
    """内存信息数据结构"""
    total_gb: float = 0.0               # 总内存（GB）
    available_gb: float = 0.0           # 可用内存（GB）
    percent_used: float = 0.0           # 使用百分比

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_gb": self.total_gb,
            "available_gb": self.available_gb,
            "percent_used": self.percent_used
        }


@dataclass
class StorageInfo:
    """存储设备信息"""
    drive_letter: str = ""              # 盘符（如 C:）
    total_gb: float = 0.0               # 总容量（GB）
    free_gb: float = 0.0                # 可用空间（GB）
    percent_used: float = 0.0           # 使用百分比

    def to_dict(self) -> Dict[str, Any]:
        return {
            "drive_letter": self.drive_letter,
            "total_gb": self.total_gb,
            "free_gb": self.free_gb,
            "percent_used": self.percent_used
        }


@dataclass
class OsInfo:
    """操作系统信息"""
    name: str = ""                      # 系统名称
    version: str = ""                   # 版本号
    build: str = ""                     # 构建号
    architecture: str = ""              # 架构
    is_64bit: bool = True               # 是否为 64 位系统

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "build": self.build,
            "architecture": self.architecture,
            "is_64bit": self.is_64bit
        }


@dataclass
class HardwareInfo:
    """完整硬件信息数据包"""
    timestamp: datetime = field(default_factory=datetime.now)

    os_info: OsInfo = field(default_factory=OsInfo)
    cpu_info: CpuInfo = field(default_factory=CpuInfo)
    memory_info: MemoryInfo = field(default_factory=MemoryInfo)
    gpu_info: GpuInfo = field(default_factory=GpuInfo)
    storage_info: List[StorageInfo] = field(default_factory=list)

    # 其他元数据
    scan_duration_ms: float = 0.0       # 扫描耗时（毫秒）
    platform: str = ""                  # 当前平台标识

    def to_dict(self, include_storage: bool = True) -> Dict[str, Any]:
        """转换为字典格式（用于 JSON 序列化）"""
        result = {
            "timestamp": self.timestamp.isoformat(),
            "platform": self.platform,
            "scan_duration_ms": self.scan_duration_ms,
            "os": self.os_info.to_dict(),
            "cpu": self.cpu_info.to_dict(),
            "memory": self.memory_info.to_dict(),
            "gpu": self.gpu_info.to_dict()
        }

        if include_storage and self.storage_info:
            result["storage"] = [s.to_dict() for s in self.storage_info]

        return result

    def __str__(self) -> str:
        """格式化输出用于显示"""
        lines = [
            "=" * 50,
            "硬件信息采集报告",
            "=" * 50,
            f"\n【操作系统】",
            f"  名称：{self.os_info.name}",
            f"  版本：{self.os_info.version} ({self.os_info.build})",
            f"  架构：{self.os_info.architecture} ({'64 位' if self.os_info.is_64bit else '32 位'})",

            f"\n【处理器 (CPU)】",
            f"  型号：{self.cpu_info.model}",
            f"  核心/线程：{self.cpu_info.cores}/{self.cpu_info.threads}",
            f"  当前频率：{self.cpu_info.current_frequency_mhz:.1f} MHz",

            f"\n【内存】",
            f"  总量：{self.memory_info.total_gb:.1f} GB",
            f"  可用：{self.memory_info.available_gb:.1f} GB",
            f"  已用：{self.memory_info.percent_used:.1f}%",

            f"\n【显卡 (GPU)】",
            f"  厂商：{self.gpu_info.vendor}",
            f"  型号：{self.gpu_info.model}",
            f"  显存：{self.gpu_info.total_memory_mb} MB",
            f"  驱动版本：{self.gpu_info.driver_version}",
            f"  CUDA 版本：{self.gpu_info.cuda_version or 'N/A'}",
            f"  加速支持：{'是' if self.gpu_info.is_accelerated else '否'}",
        ]

        if self.storage_info:
            lines.extend([
                f"\n【存储设备】"
            ])
            for storage in self.storage_info:
                lines.extend([
                    f"  {storage.drive_letter}: {storage.total_gb:.1f} GB / 已用 {(100-storage.percent_used):.1f}% 可用"
                ])

        lines.extend(["=" * 50])

        return "\n".join(lines)


class BaseHardwareScanner(ABC):
    """硬件扫描器抽象基类

    所有平台专用的扫描器都必须继承此类并实现以下方法：
    - _scan_os_info()
    - _scan_cpu_info()
    - _scan_memory_info()
    - _scan_gpu_info()
    - _scan_storage_info() (可选)
    """

    PLATFORM_NAME: str = "unknown"       # 子类需定义平台标识

    @abstractmethod
    def _scan_os_info(self) -> OsInfo:
        """扫描操作系统信息"""
        pass

    @abstractmethod
    def _scan_cpu_info(self) -> CpuInfo:
        """扫描 CPU 信息"""
        pass

    @abstractmethod
    def _scan_memory_info(self) -> MemoryInfo:
        """扫描内存信息"""
        pass

    @abstractmethod
    def _scan_gpu_info(self) -> GpuInfo:
        """扫描 GPU 信息"""
        pass

    def _scan_storage_info(self) -> List[StorageInfo]:
        """扫描存储设备信息（可选，默认不实现）"""
        return []

    def scan(self) -> HardwareInfo:
        """执行完整硬件扫描

        Returns:
            HardwareInfo: 完整的硬件信息数据包
        """
        import time
        start_time = time.time()

        info = HardwareInfo()
        info.platform = self.PLATFORM_NAME

        try:
            # 分步采集各类信息
            info.os_info = self._scan_os_info()
            info.cpu_info = self._scan_cpu_info()
            info.memory_info = self._scan_memory_info()
            info.gpu_info = self._scan_gpu_info()
            info.storage_info = self._scan_storage_info()

        except Exception as e:
            # 记录错误但不中断整个流程
            print(f"[硬件扫描警告] 扫描过程中出现异常：{e}")
            info.error = str(e)

        # 计算耗时
        end_time = time.time()
        info.scan_duration_ms = (end_time - start_time) * 1000

        return info

    def quick_check(self) -> bool:
        """快速检查扫描器是否可用

        Returns:
            bool: 如果扫描器可用返回 True
        """
        try:
            # 尝试进行最基础的检测
            _ = psutil.cpu_count()
            _ = psutil.virtual_memory()
            return True
        except Exception:
            return False
