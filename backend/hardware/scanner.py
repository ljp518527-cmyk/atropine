"""Platform hardware adapter selector and device persistence."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import platform
import re
import socket
import subprocess
import threading
import time
from typing import Any, Dict, Optional
import psutil

from backend.hardware.base import (
    BaseHardwareAdapter,
    DeviceProfile,
    HardwareSnapshot,
    SensorReading,
    SensorStatus,
)
from backend.storage.database import get_db


def _sysctl_str(key: str) -> str:
    try:
        res = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True, timeout=2)
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def _detect_mac_model_identifier() -> tuple[Optional[str], str]:
    """Detect Mac model identifier (e.g. Mac16,12) and cooling type."""
    model_id: Optional[str] = None
    try:
        res = subprocess.run(
            ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode == 0:
            m = re.search(r'"model"\s*=\s*<"([^"]+)">', res.stdout)
            if m:
                model_id = m.group(1)
    except Exception:
        pass

    if not model_id:
        model_id = _sysctl_str("hw.model") or None

    # MacBook Air models (including Mac16,12 / Mac16,13 M4 Air, Mac15,12/13 M3 Air, Mac14,2/15 M2 Air, MacBookAir10,1) are passive cooled
    passive_ids = {"Mac16,12", "Mac16,13", "Mac15,12", "Mac15,13", "Mac14,2", "Mac14,15", "MacBookAir10,1"}
    cooling = "passive" if (model_id in passive_ids or (model_id and "MacBookAir" in model_id)) else "active"
    return model_id, cooling


class FallbackPsutilAdapter(BaseHardwareAdapter):
    """Cross-platform baseline adapter (overridden by MacOSNativeAdapter / WindowsAdapter)."""

    def __init__(self) -> None:
        self._profile: Optional[DeviceProfile] = None

    @property
    def collector_status(self) -> Dict[str, Any]:
        return {
            "active": True,
            "backend": "psutil_baseline",
            "native_binary_ready": False,
        }

    def get_device_profile(self) -> DeviceProfile:
        if self._profile is not None:
            return self._profile

        sys_name = platform.system()
        hostname = socket.gethostname()
        arch = platform.machine()
        vm = psutil.virtual_memory()

        if sys_name == "Darwin":
            os_name = "macOS"
            os_ver = platform.mac_ver()[0] or platform.release()
            cpu_model = _sysctl_str("machdep.cpu.brand_string") or "Apple Silicon"
            p_cores = int(_sysctl_str("hw.perflevel0.physicalcpu") or 0)
            e_cores = int(_sysctl_str("hw.perflevel1.physicalcpu") or 0)
            total_cores = psutil.cpu_count(logical=True) or (p_cores + e_cores)
            model_id, cooling = _detect_mac_model_identifier()
            display = f"{cpu_model} ({model_id})" if model_id else cpu_model
            gpu_model = f"{cpu_model} Integrated GPU"
            gpu_vendor = "Apple"
            accel = "Metal"
            mem_arch = "unified"
            metal_ws = int(vm.total * 0.75)
            vram = None
        else:
            os_name = sys_name
            os_ver = platform.release()
            cpu_model = platform.processor() or arch
            total_cores = psutil.cpu_count(logical=True) or 1
            p_cores = psutil.cpu_count(logical=False) or total_cores
            e_cores = 0
            model_id = None
            cooling = "active"
            display = f"{hostname} ({os_name})"
            gpu_model = "Unprobed GPU"
            gpu_vendor = "Unknown"
            accel = "CPU"
            mem_arch = "discrete"
            metal_ws = None
            vram = None

        raw_key = f"{hostname}:{os_name}:{arch}:{cpu_model}:{vm.total}"
        dev_id = f"dev_{hashlib.sha1(raw_key.encode('utf-8')).hexdigest()[:12]}"

        self._profile = DeviceProfile(
            device_id=dev_id,
            hostname=hostname,
            display_name=display,
            model_identifier=model_id,
            platform=os_name,
            os_version=os_ver,
            arch=arch,
            cpu_model=cpu_model,
            cpu_total_cores=total_cores,
            cpu_p_cores=p_cores,
            cpu_e_cores=e_cores,
            gpu_model=gpu_model,
            gpu_vendor=gpu_vendor,
            gpu_cores=None,
            acceleration_backend=accel,
            memory_architecture=mem_arch,
            total_memory_bytes=int(vm.total),
            vram_bytes=vram,
            metal_max_working_set_bytes=metal_ws,
            cooling_type=cooling,
        )
        persist_device_profile(self._profile)
        return self._profile

    def collect_snapshot(self) -> HardwareSnapshot:
        dev = self.get_device_profile()
        now_dt = datetime.now(timezone.utc).astimezone()
        now_iso = now_dt.isoformat()
        now_ms = int(time.time() * 1000)

        per_core = psutil.cpu_percent(interval=None, percpu=True)
        cpu_total = round(sum(per_core) / len(per_core), 2) if per_core else psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()

        sensors = [
            SensorReading(
                sensor_id="cpu_total_utilization",
                sensor_name="CPU Total Utilization",
                category="utilization",
                sensor_source="psutil",
                unit="%",
                status=SensorStatus.VALID,
                value=float(cpu_total),
                timestamp=now_iso,
            ),
            SensorReading(
                sensor_id="memory_utilization",
                sensor_name="Memory Utilization",
                category="memory",
                sensor_source="psutil",
                unit="%",
                status=SensorStatus.VALID,
                value=float(vm.percent),
                timestamp=now_iso,
            ),
            SensorReading(
                sensor_id="soc_temperature_avg",
                sensor_name="SoC Temperature",
                category="temperature",
                sensor_source="psutil",
                unit="C",
                status=SensorStatus.UNAVAILABLE,
                value=None,
                timestamp=now_iso,
                note="Requires native collector",
            ),
            SensorReading(
                sensor_id="soc_package_power",
                sensor_name="SoC Package Power",
                category="power",
                sensor_source="psutil",
                unit="W",
                status=SensorStatus.UNAVAILABLE,
                value=None,
                timestamp=now_iso,
                note="Requires native collector",
            ),
        ]

        mem_breakdown = {
            "total_bytes": int(vm.total),
            "used_bytes": int(vm.total - vm.available),
            "available_bytes": int(vm.available),
            "wired_bytes": int(getattr(vm, "wired", 0)) or None,
            "compressed_bytes": None,
            "swap_total_bytes": int(sw.total),
            "swap_used_bytes": int(sw.used),
            "ollama_process_bytes": None,
            "metal_max_working_set_bytes": dev.metal_max_working_set_bytes,
        }

        summary = {
            "cpu_utilization_pct": float(cpu_total),
            "gpu_utilization_pct": None,
            "memory_used_bytes": int(vm.total - vm.available),
            "memory_total_bytes": int(vm.total),
            "memory_used_pct": float(vm.percent),
            "soc_temp_c": None,
            "cpu_temp_c": None,
            "gpu_temp_c": None,
            "package_power_w": None,
            "cpu_power_w": None,
            "gpu_power_w": None,
            "thermal_pressure": "nominal",
        }

        return HardwareSnapshot(
            device=dev,
            timestamp=now_iso,
            timestamp_ms=now_ms,
            collector_backend="psutil_baseline",
            memory_breakdown=mem_breakdown,
            summary=summary,
            sensors=sensors,
            per_core_cpu_pct=per_core,
        )


def persist_device_profile(profile: DeviceProfile) -> None:
    now = datetime.now(timezone.utc).astimezone().isoformat()
    db = get_db()
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO devices(
                device_id, hostname, display_name, model_identifier, platform, os_version, arch,
                cpu_model, cpu_total_cores, cpu_p_cores, cpu_e_cores,
                gpu_model, gpu_vendor, gpu_cores, acceleration_backend,
                memory_architecture, total_memory_bytes, vram_bytes, metal_max_working_set_bytes,
                cooling_type, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                display_name = excluded.display_name,
                os_version = excluded.os_version,
                gpu_model = excluded.gpu_model,
                gpu_cores = COALESCE(excluded.gpu_cores, devices.gpu_cores),
                vram_bytes = COALESCE(excluded.vram_bytes, devices.vram_bytes),
                metal_max_working_set_bytes = COALESCE(excluded.metal_max_working_set_bytes, devices.metal_max_working_set_bytes),
                cooling_type = excluded.cooling_type,
                updated_at = excluded.updated_at
            """,
            (
                profile.device_id,
                profile.hostname,
                profile.display_name,
                profile.model_identifier,
                profile.platform,
                profile.os_version,
                profile.arch,
                profile.cpu_model,
                profile.cpu_total_cores,
                profile.cpu_p_cores,
                profile.cpu_e_cores,
                profile.gpu_model,
                profile.gpu_vendor,
                profile.gpu_cores,
                profile.acceleration_backend,
                profile.memory_architecture,
                profile.total_memory_bytes,
                profile.vram_bytes,
                profile.metal_max_working_set_bytes,
                profile.cooling_type,
                now,
                now,
            ),
        )


_adapter_lock = threading.Lock()
_active_adapter: Optional[BaseHardwareAdapter] = None


def get_hardware_adapter() -> BaseHardwareAdapter:
    global _active_adapter
    with _adapter_lock:
        if _active_adapter is not None:
            return _active_adapter

        sys_name = platform.system()
        if sys_name == "Darwin":
            try:
                from backend.hardware.adapters.macos import MacOSHardwareAdapter
                _active_adapter = MacOSHardwareAdapter()
                return _active_adapter
            except Exception:
                pass
        elif sys_name == "Windows":
            try:
                from backend.hardware.adapters.windows import WindowsHardwareAdapter
                _active_adapter = WindowsHardwareAdapter()
                return _active_adapter
            except Exception:
                pass

        _active_adapter = FallbackPsutilAdapter()
        return _active_adapter


def reset_hardware_adapter() -> None:
    global _active_adapter
    with _adapter_lock:
        if _active_adapter is not None:
            try:
                _active_adapter.shutdown()
            except Exception:
                pass
        _active_adapter = None
