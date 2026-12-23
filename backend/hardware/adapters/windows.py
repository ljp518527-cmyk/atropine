"""Windows Hardware Adapter: NVIDIA NVML (pynvml / Sysnative nvidia-smi) + LibreHardwareMonitor WMI + psutil (Spec §3.3)."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import time
from typing import Any, Dict, List, Optional
import psutil

from backend.core.config import PROJECT_ROOT, get_config
from backend.hardware.base import (
    BaseHardwareAdapter,
    DeviceProfile,
    HardwareSnapshot,
    SensorReading,
    SensorStatus,
)
from backend.hardware.scanner import persist_device_profile


def find_windows_nvidia_smi() -> Optional[str]:
    """WOW64-safe multi-path locator for nvidia-smi.exe on Windows."""
    sysnative = r"C:\Windows\Sysnative\nvidia-smi.exe"
    if os.path.isfile(sysnative):
        return sysnative
    found = shutil.which("nvidia-smi")
    if found:
        return found
    for candidate in (
        r"C:\Windows\System32\nvidia-smi.exe",
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def collect_nvml_gpu_telemetry() -> Optional[Dict[str, Any]]:
    """Read deep NVIDIA GPU sensors directly from NVML (temp, power, power limit, util, VRAM, core/mem clocks, fan, throttle)."""
    try:
        import pynvml as nvml
    except ImportError:
        return None

    try:
        nvml.nvmlInit()
        try:
            if nvml.nvmlDeviceGetCount() <= 0:
                return None
            h = nvml.nvmlDeviceGetHandleByIndex(0)
            name = nvml.nvmlDeviceGetName(h)
            if isinstance(name, bytes):
                name = name.decode("utf-8", "replace")

            driver = nvml.nvmlSystemGetDriverVersion()
            if isinstance(driver, bytes):
                driver = driver.decode("utf-8", "replace")

            mem = nvml.nvmlDeviceGetMemoryInfo(h)
            util = nvml.nvmlDeviceGetUtilizationRates(h)

            def _safe(fn, *args):
                try:
                    return fn(*args)
                except Exception:
                    return None

            temp_c = _safe(nvml.nvmlDeviceGetTemperature, h, nvml.NVML_TEMPERATURE_GPU)
            power_mw = _safe(nvml.nvmlDeviceGetPowerUsage, h)
            limit_mw = _safe(nvml.nvmlDeviceGetEnforcedPowerLimit, h)
            gfx_mhz = _safe(nvml.nvmlDeviceGetClockInfo, h, nvml.NVML_CLOCK_GRAPHICS)
            mem_mhz = _safe(nvml.nvmlDeviceGetClockInfo, h, nvml.NVML_CLOCK_MEM)
            fan_pct = _safe(nvml.nvmlDeviceGetFanSpeed, h)
            throttle_mask = _safe(nvml.nvmlDeviceGetCurrentClocksThrottleReasons, h)

            thermal_throttling = False
            if isinstance(throttle_mask, int):
                sw_therm = getattr(nvml, "nvmlClocksThrottleReasonSwThermalSlowdown", 0x20)
                hw_therm = getattr(nvml, "nvmlClocksThrottleReasonHwThermalSlowdown", 0x40)
                thermal_throttling = bool(throttle_mask & (sw_therm | hw_therm))

            return {
                "source": "nvml",
                "model": str(name),
                "driver_version": str(driver or ""),
                "vram_total_bytes": int(mem.total),
                "vram_used_bytes": int(mem.used),
                "gpu_util_pct": float(util.gpu),
                "mem_ctrl_util_pct": float(util.memory),
                "temp_c": float(temp_c) if temp_c is not None else None,
                "power_w": round(power_mw / 1000.0, 2) if power_mw is not None else None,
                "power_limit_w": round(limit_mw / 1000.0, 2) if limit_mw is not None else None,
                "core_clock_mhz": float(gfx_mhz) if gfx_mhz is not None else None,
                "mem_clock_mhz": float(mem_mhz) if mem_mhz is not None else None,
                "fan_speed_pct": float(fan_pct) if fan_pct is not None else None,
                "thermal_throttling": thermal_throttling,
            }
        finally:
            try:
                nvml.nvmlShutdown()
            except Exception:
                pass
    except Exception:
        return None


def collect_nvidia_smi_fallback() -> Optional[Dict[str, Any]]:
    """Fallback NVIDIA GPU collector via WOW64-safe nvidia-smi CSV query."""
    exe = find_windows_nvidia_smi()
    if not exe:
        return None
    try:
        res = subprocess.run(
            [
                exe,
                "--query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw,power.limit,clocks.current.graphics,clocks.current.memory,fan.speed",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return None
        parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
        if len(parts) < 11:
            return None

        def _num(s: str) -> Optional[float]:
            if s in ("", "N/A", "[N/A]", "[Not Supported]"):
                return None
            try:
                return float(s)
            except ValueError:
                return None

        tot_mb = _num(parts[2]) or 0.0
        used_mb = _num(parts[3]) or 0.0
        return {
            "source": "nvidia_smi",
            "model": parts[0],
            "driver_version": parts[1],
            "vram_total_bytes": int(tot_mb * (1024 ** 2)),
            "vram_used_bytes": int(used_mb * (1024 ** 2)),
            "gpu_util_pct": _num(parts[4]),
            "mem_ctrl_util_pct": None,
            "temp_c": _num(parts[5]),
            "power_w": _num(parts[6]),
            "power_limit_w": _num(parts[7]),
            "core_clock_mhz": _num(parts[8]),
            "mem_clock_mhz": _num(parts[9]),
            "fan_speed_pct": _num(parts[10]),
            "thermal_throttling": False,
        }
    except Exception:
        return None


def collect_lhm_cpu_sensors() -> Dict[str, Optional[float]]:
    """Query LibreHardwareMonitor WMI helper script on Windows for AMD Ryzen / Intel CPU temp, power, voltage."""
    out: Dict[str, Optional[float]] = {
        "lhm_available": None,
        "cpu_temp_c": None,
        "cpu_power_w": None,
        "cpu_voltage_v": None,
        "cpu_fan_rpm": None,
    }
    if platform.system() != "Windows":
        return out

    ps_script = PROJECT_ROOT / "backend" / "native_collectors" / "windows" / "lhm_collector.ps1"
    if not ps_script.exists():
        return out

    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script)],
            capture_output=True,
            text=True,
            timeout=4,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return out
        data = json.loads(res.stdout)
        if not data.get("lhm_available"):
            return out
        out["lhm_available"] = 1.0
        for s in data.get("sensors", []):
            ident = str(s.get("identifier", "")).lower()
            stype = str(s.get("type", "")).lower()
            name = str(s.get("name", "")).lower()
            val = s.get("value")
            if not isinstance(val, (int, float)):
                continue
            if "cpu" in ident and stype == "temperature" and ("tctl" in name or "tdie" in name or "package" in name or out["cpu_temp_c"] is None):
                out["cpu_temp_c"] = float(val)
            elif "cpu" in ident and stype == "power" and ("package" in name or out["cpu_power_w"] is None):
                out["cpu_power_w"] = float(val)
            elif "cpu" in ident and stype == "voltage" and ("core" in name or "svi2" in name or out["cpu_voltage_v"] is None):
                out["cpu_voltage_v"] = float(val)
            elif stype == "fan" and out["cpu_fan_rpm"] is None:
                out["cpu_fan_rpm"] = float(val)
    except Exception:
        pass
    return out


def collect_windows_ollama_process_bytes() -> Optional[int]:
    total = 0
    matched = False
    for proc in psutil.process_iter(["name", "memory_info"]):
        try:
            nm = (proc.info.get("name") or "").lower()
            if "ollama" in nm or "llama-server" in nm:
                mi = proc.info.get("memory_info")
                if mi and getattr(mi, "rss", 0) > 0:
                    total += int(mi.rss)
                    matched = True
        except Exception:
            continue
    return total if matched else None


class WindowsHardwareAdapter(BaseHardwareAdapter):
    """Unified Windows adapter targeting AMD Ryzen 9 7945HX + NVIDIA RTX 4060 Laptop 8GB (and general Win64 PCs)."""

    def __init__(self) -> None:
        self._profile: Optional[DeviceProfile] = None

    @property
    def collector_status(self) -> Dict[str, Any]:
        gpu = collect_nvml_gpu_telemetry() or collect_nvidia_smi_fallback()
        return {
            "active": True,
            "backend": f"windows_{gpu['source']}" if gpu else "windows_psutil_wmi",
            "native_binary_ready": gpu is not None,
            "sample_interval_ms": int(get_config().get("hardware_monitor", "sample_interval_ms", 1000)),
        }

    def _detect_cpu_brand(self) -> str:
        if platform.system() == "Windows":
            try:
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"],
                    capture_output=True,
                    text=True,
                    timeout=4,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception:
                pass
        return platform.processor() or "x86_64 Processor"

    def get_device_profile(self) -> DeviceProfile:
        if self._profile is not None:
            return self._profile

        hostname = socket.gethostname()
        os_ver = platform.win32_ver()[1] or platform.release()
        arch = platform.machine() or "AMD64"
        vm = psutil.virtual_memory()
        cpu_model = self._detect_cpu_brand()
        phys_cores = psutil.cpu_count(logical=False) or 1
        log_cores = psutil.cpu_count(logical=True) or phys_cores

        gpu = collect_nvml_gpu_telemetry() or collect_nvidia_smi_fallback()
        if gpu:
            gpu_model = gpu["model"]
            gpu_vendor = "NVIDIA"
            accel = "CUDA"
            vram_bytes = gpu["vram_total_bytes"]
        else:
            gpu_model = "Integrated / Non-NVIDIA GPU"
            gpu_vendor = "Unknown"
            accel = "CPU"
            vram_bytes = None

        raw_key = f"{hostname}:Windows:{arch}:{cpu_model}:{gpu_model}:{vm.total}"
        dev_id = f"dev_{hashlib.sha1(raw_key.encode('utf-8')).hexdigest()[:12]}"

        self._profile = DeviceProfile(
            device_id=dev_id,
            hostname=hostname,
            display_name=f"{hostname} ({gpu_model})",
            model_identifier=hostname,
            platform="Windows",
            os_version=os_ver,
            arch=arch,
            cpu_model=cpu_model,
            cpu_total_cores=log_cores,
            cpu_p_cores=phys_cores,
            cpu_e_cores=0,
            gpu_model=gpu_model,
            gpu_vendor=gpu_vendor,
            gpu_cores=None,
            acceleration_backend=accel,
            memory_architecture="discrete",
            total_memory_bytes=int(vm.total),
            vram_bytes=vram_bytes,
            metal_max_working_set_bytes=None,
            cooling_type="active",
        )
        persist_device_profile(self._profile)
        return self._profile

    def collect_snapshot(self) -> HardwareSnapshot:
        dev = self.get_device_profile()
        now_dt = datetime.now(timezone.utc).astimezone()
        now_iso = now_dt.isoformat()
        now_ms = int(time.time() * 1000)

        per_core = psutil.cpu_percent(interval=None, percpu=True)
        cpu_total = round(sum(per_core) / len(per_core), 2) if per_core else float(psutil.cpu_percent(interval=None))
        freq = psutil.cpu_freq()
        cpu_mhz = round(float(freq.current), 1) if (freq and freq.current) else None

        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        batt = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None

        gpu = collect_nvml_gpu_telemetry() or collect_nvidia_smi_fallback()
        lhm = collect_lhm_cpu_sensors()
        ollama_bytes = collect_windows_ollama_process_bytes()

        sensors: List[SensorReading] = []

        def add_s(sid: str, name: str, cat: str, src: str, val: Optional[float], unit: str, note: Optional[str] = None):
            st = SensorStatus.VALID if val is not None else SensorStatus.UNAVAILABLE
            sensors.append(
                SensorReading(
                    sensor_id=sid,
                    sensor_name=name,
                    category=cat,
                    sensor_source=src,
                    unit=unit,
                    status=st,
                    value=val,
                    timestamp=now_iso,
                    note=None if val is not None else (note or "Sensor unavailable on current driver/interface"),
                )
            )

        # CPU & Memory sensors
        add_s("cpu_total_utilization", "CPU Total Utilization", "utilization", "psutil", cpu_total, "%")
        add_s("cpu_p_cluster_freq", "CPU Core Frequency", "frequency", "psutil", cpu_mhz, "MHz")
        add_s(
            "cpu_temperature",
            "CPU Package Temperature (Tctl/Tdie)",
            "temperature",
            "libre_hardware_monitor",
            lhm["cpu_temp_c"],
            "C",
            note="Requires LibreHardwareMonitor WMI provider for AMD Ryzen CPU temperature",
        )
        add_s(
            "cpu_package_power",
            "CPU Package Power",
            "power",
            "libre_hardware_monitor",
            lhm["cpu_power_w"],
            "W",
            note="Requires LibreHardwareMonitor WMI provider for CPU package power",
        )
        add_s(
            "cpu_core_voltage",
            "CPU Core Voltage",
            "voltage",
            "libre_hardware_monitor",
            lhm["cpu_voltage_v"],
            "V",
            note="Requires LibreHardwareMonitor WMI provider",
        )
        add_s("memory_utilization", "System RAM Utilization", "memory", "psutil", float(vm.percent), "%")
        add_s("system_memory_used_gb", "System RAM Used", "memory", "psutil", round((vm.total - vm.available) / (1024 ** 3), 3), "GB")
        add_s("swap_memory_used_gb", "Pagefile / Swap Used", "memory", "psutil", round(sw.used / (1024 ** 3), 3), "GB")
        add_s(
            "ollama_process_memory_gb",
            "Ollama Process RSS Memory",
            "memory",
            "psutil_process",
            round(ollama_bytes / (1024 ** 3), 3) if ollama_bytes else None,
            "GB",
            note="No active Ollama process",
        )

        # GPU sensors (NVIDIA NVML / nvidia-smi)
        g_src = gpu["source"] if gpu else "nvml"
        vram_pct = None
        if gpu and gpu["vram_total_bytes"] > 0:
            vram_pct = round(gpu["vram_used_bytes"] / gpu["vram_total_bytes"] * 100.0, 2)

        add_s("gpu_active_utilization", "GPU Core Utilization", "utilization", g_src, gpu["gpu_util_pct"] if gpu else None, "%")
        add_s("gpu_vram_utilization", "GPU VRAM Utilization", "memory", g_src, vram_pct, "%")
        add_s("gpu_vram_used_mb", "GPU VRAM Used", "memory", g_src, round(gpu["vram_used_bytes"] / (1024 ** 2), 1) if gpu else None, "MB")
        add_s("gpu_temperature", "GPU Core Temperature", "temperature", g_src, gpu["temp_c"] if gpu else None, "C")
        add_s("soc_temperature_avg", "Primary Compute Die Temp", "temperature", g_src, (gpu["temp_c"] if gpu else None) or lhm["cpu_temp_c"], "C")
        add_s("soc_temperature_max", "Hotspot Compute Temp", "temperature", g_src, max([x for x in [gpu["temp_c"] if gpu else None, lhm["cpu_temp_c"]] if x is not None], default=None), "C")
        add_s("gpu_package_power", "GPU Board Power", "power", g_src, gpu["power_w"] if gpu else None, "W")
        add_s("gpu_power_limit", "GPU Enforced Power Limit", "power", g_src, gpu["power_limit_w"] if gpu else None, "W")

        total_pwr = None
        if gpu and gpu["power_w"] is not None and lhm["cpu_power_w"] is not None:
            total_pwr = round(gpu["power_w"] + lhm["cpu_power_w"], 2)
        elif gpu and gpu["power_w"] is not None:
            total_pwr = gpu["power_w"]
        add_s("system_total_power", "Measured Compute Power", "power", g_src, total_pwr, "W")

        add_s("gpu_clock_freq", "GPU Graphics Clock", "frequency", g_src, gpu["core_clock_mhz"] if gpu else None, "MHz")
        add_s("gpu_mem_clock_freq", "GPU Memory Clock", "frequency", g_src, gpu["mem_clock_mhz"] if gpu else None, "MHz")
        add_s("gpu_fan_speed_pct", "GPU Fan Speed (%)", "fan", g_src, gpu["fan_speed_pct"] if gpu else None, "%", note="Laptop EC-controlled fan not exposed via NVML")
        add_s("cooling_fan_0_rpm", "System Cooling Fan", "fan", "libre_hardware_monitor", lhm["cpu_fan_rpm"], "RPM", note="Fan RPM requires LibreHardwareMonitor EC access")

        if batt is not None:
            add_s("battery_charge_pct", "Battery Charge", "battery", "psutil", float(batt.percent), "%")

        throttling = bool(gpu and gpu.get("thermal_throttling"))
        thermal_str = "serious" if throttling else "nominal"

        mem_breakdown = {
            "total_bytes": int(vm.total),
            "used_bytes": int(vm.total - vm.available),
            "available_bytes": int(vm.available),
            "wired_bytes": None,
            "compressed_bytes": None,
            "swap_total_bytes": int(sw.total),
            "swap_used_bytes": int(sw.used),
            "ollama_process_bytes": ollama_bytes,
            "vram_total_bytes": gpu["vram_total_bytes"] if gpu else None,
            "vram_used_bytes": gpu["vram_used_bytes"] if gpu else None,
            "metal_max_working_set_bytes": None,
        }

        summary = {
            "cpu_utilization_pct": cpu_total,
            "gpu_utilization_pct": gpu["gpu_util_pct"] if gpu else None,
            "memory_used_bytes": int(vm.total - vm.available),
            "memory_total_bytes": int(vm.total),
            "memory_used_pct": float(vm.percent),
            "soc_temp_c": (gpu["temp_c"] if gpu else None) or lhm["cpu_temp_c"],
            "cpu_temp_c": lhm["cpu_temp_c"],
            "gpu_temp_c": gpu["temp_c"] if gpu else None,
            "package_power_w": total_pwr,
            "cpu_power_w": lhm["cpu_power_w"],
            "gpu_power_w": gpu["power_w"] if gpu else None,
            "p_core_freq_mhz": cpu_mhz,
            "e_core_freq_mhz": None,
            "gpu_freq_mhz": gpu["core_clock_mhz"] if gpu else None,
            "thermal_pressure": thermal_str,
        }

        return HardwareSnapshot(
            device=dev,
            timestamp=now_iso,
            timestamp_ms=now_ms,
            collector_backend=f"windows_{g_src}" if gpu else "windows_psutil",
            memory_breakdown=mem_breakdown,
            summary=summary,
            sensors=sensors,
            per_core_cpu_pct=[float(x) for x in per_core],
        )
