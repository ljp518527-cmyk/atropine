"""Hardware sensor and device contracts (Spec Chapter 3)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class SensorStatus(str, Enum):
    VALID = "valid"
    UNAVAILABLE = "unavailable"
    PERMISSION_DENIED = "permission_denied"
    READ_ERROR = "read_error"
    SIMULATED = "simulated"


@dataclass
class SensorReading:
    sensor_id: str
    sensor_name: str
    category: str
    sensor_source: str
    unit: str
    status: SensorStatus
    value: Optional[float] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).astimezone().isoformat())
    note: Optional[str] = None

    def __post_init__(self) -> None:
        # Strict Spec §3.4 enforcement: non-valid readings must NEVER masquerade as 0
        if self.status != SensorStatus.VALID and self.status != SensorStatus.SIMULATED:
            self.value = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sensor_id": self.sensor_id,
            "sensor_name": self.sensor_name,
            "category": self.category,
            "sensor_source": self.sensor_source,
            "value": round(self.value, 3) if isinstance(self.value, (int, float)) else None,
            "unit": self.unit,
            "timestamp": self.timestamp,
            "status": self.status.value if isinstance(self.status, SensorStatus) else str(self.status),
            "note": self.note,
        }


@dataclass
class DeviceProfile:
    device_id: str
    hostname: str
    display_name: str
    model_identifier: Optional[str]
    platform: str
    os_version: str
    arch: str
    cpu_model: str
    cpu_total_cores: int
    cpu_p_cores: int
    cpu_e_cores: int
    gpu_model: str
    gpu_vendor: str
    gpu_cores: Optional[int]
    acceleration_backend: str
    memory_architecture: str  # "unified" | "discrete"
    total_memory_bytes: int
    vram_bytes: Optional[int] = None
    metal_max_working_set_bytes: Optional[int] = None
    cooling_type: str = "active"  # "active" | "passive"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "hostname": self.hostname,
            "display_name": self.display_name,
            "model_identifier": self.model_identifier,
            "platform": self.platform,
            "os_version": self.os_version,
            "architecture": self.arch,
            "cpu": {
                "model": self.cpu_model,
                "total_cores": self.cpu_total_cores,
                "p_cores": self.cpu_p_cores,
                "e_cores": self.cpu_e_cores,
            },
            "gpu": {
                "model": self.gpu_model,
                "vendor": self.gpu_vendor,
                "cores": self.gpu_cores,
                "acceleration": self.acceleration_backend,
                "vram_bytes": self.vram_bytes,
                "metal_max_working_set_bytes": self.metal_max_working_set_bytes,
            },
            "memory_architecture": self.memory_architecture,
            "total_memory_bytes": self.total_memory_bytes,
            "cooling_type": self.cooling_type,
        }


@dataclass
class HardwareSnapshot:
    device: DeviceProfile
    timestamp: str
    timestamp_ms: int
    collector_backend: str
    memory_breakdown: Dict[str, Optional[int]]
    summary: Dict[str, Any]
    sensors: List[SensorReading]
    per_core_cpu_pct: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device": self.device.to_dict(),
            "timestamp": self.timestamp,
            "timestamp_ms": self.timestamp_ms,
            "collector_backend": self.collector_backend,
            "memory_breakdown": self.memory_breakdown,
            "summary": self.summary,
            "per_core_cpu_pct": [round(x, 1) for x in self.per_core_cpu_pct],
            "sensors": [s.to_dict() for s in self.sensors],
        }


class BaseHardwareAdapter(ABC):
    """Platform-specific hardware discovery and telemetry adapter."""

    @abstractmethod
    def get_device_profile(self) -> DeviceProfile:
        raise NotImplementedError

    @abstractmethod
    def collect_snapshot(self) -> HardwareSnapshot:
        raise NotImplementedError

    @property
    @abstractmethod
    def collector_status(self) -> Dict[str, Any]:
        raise NotImplementedError

    def shutdown(self) -> None:
        pass
