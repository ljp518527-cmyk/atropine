"""macOS Apple Silicon native hardware adapter backed by Swift atropine-macos-collector."""
from __future__ import annotations

import hashlib
import json
import platform
import shutil
import socket
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional

from backend.core.config import PROJECT_ROOT, get_config
from backend.hardware.base import (
    BaseHardwareAdapter,
    DeviceProfile,
    HardwareSnapshot,
    SensorReading,
    SensorStatus,
)
from backend.hardware.scanner import FallbackPsutilAdapter, persist_device_profile


class MacOSHardwareAdapter(BaseHardwareAdapter):
    """Manages the Swift native collector binary via restricted local pipe IPC."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._src_path = PROJECT_ROOT / "backend" / "native_collectors" / "macos" / "collector.swift"
        self._bin_path = PROJECT_ROOT / "backend" / "native_collectors" / "macos" / "bin" / "atropine-macos-collector"
        self._proc: Optional[subprocess.Popen] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._latest_snapshot: Optional[HardwareSnapshot] = None
        self._profile: Optional[DeviceProfile] = None
        self._running = False
        self._fallback = FallbackPsutilAdapter()

        self._ensure_binary_compiled()
        if self._bin_path.exists():
            self._start_stream_daemon()

    def _ensure_binary_compiled(self) -> bool:
        if not self._src_path.exists():
            return False
        if self._bin_path.exists() and self._bin_path.stat().st_mtime >= self._src_path.stat().st_mtime:
            return True
        swiftc = shutil.which("swiftc") or "/usr/bin/swiftc"
        if not swiftc:
            return False
        try:
            self._bin_path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    swiftc,
                    "-O",
                    str(self._src_path),
                    "-framework",
                    "Foundation",
                    "-framework",
                    "IOKit",
                    "-framework",
                    "Metal",
                    "-o",
                    str(self._bin_path),
                ],
                check=True,
                capture_output=True,
                timeout=45,
            )
            return True
        except Exception:
            return self._bin_path.exists()

    def _start_stream_daemon(self) -> None:
        interval_ms = int(get_config().get("hardware_monitor", "sample_interval_ms", 1000))
        try:
            self._proc = subprocess.Popen(
                [str(self._bin_path), "--stream", "--interval-ms", str(interval_ms)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            self._running = True
            self._reader_thread = threading.Thread(
                target=self._read_stdout_loop,
                name="macos-collector-ipc",
                daemon=True,
            )
            self._reader_thread.start()
        except Exception:
            self._running = False
            self._proc = None

    def _read_stdout_loop(self) -> None:
        proc = self._proc
        if not proc or not proc.stdout:
            return
        for line in proc.stdout:
            if not self._running:
                break
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
                snap = self._parse_payload(raw)
                with self._lock:
                    self._latest_snapshot = snap
            except Exception:
                continue

    def _parse_payload(self, raw: Dict[str, Any]) -> HardwareSnapshot:
        ds = raw.get("device_static", {})
        if self._profile is None:
            hostname = socket.gethostname()
            os_ver = platform.mac_ver()[0] or platform.release()
            arch = platform.machine()
            cpu_model = ds.get("cpu_model", "Apple Silicon")
            model_id = ds.get("model_identifier")
            total_mem = int(ds.get("total_memory_bytes", 0))
            raw_key = f"{hostname}:macOS:{arch}:{cpu_model}:{total_mem}"
            dev_id = f"dev_{hashlib.sha1(raw_key.encode('utf-8')).hexdigest()[:12]}"

            self._profile = DeviceProfile(
                device_id=dev_id,
                hostname=hostname,
                display_name=f"{cpu_model} ({model_id})" if model_id else cpu_model,
                model_identifier=model_id,
                platform="macOS",
                os_version=os_ver,
                arch=arch,
                cpu_model=cpu_model,
                cpu_total_cores=int(ds.get("total_cores", 0)),
                cpu_p_cores=int(ds.get("p_cores", 0)),
                cpu_e_cores=int(ds.get("e_cores", 0)),
                gpu_model=ds.get("gpu_model", f"{cpu_model} Integrated GPU"),
                gpu_vendor="Apple",
                gpu_cores=ds.get("gpu_cores"),
                acceleration_backend="Metal",
                memory_architecture="unified",
                total_memory_bytes=total_mem,
                vram_bytes=None,
                metal_max_working_set_bytes=ds.get("metal_max_working_set_bytes"),
                cooling_type=ds.get("cooling_type", "active"),
            )
            persist_device_profile(self._profile)

        sensors: List[SensorReading] = []
        for s in raw.get("sensors", []):
            st_raw = str(s.get("status", "unavailable"))
            try:
                status_enum = SensorStatus(st_raw)
            except ValueError:
                status_enum = SensorStatus.READ_ERROR
            val = s.get("value")
            sensors.append(
                SensorReading(
                    sensor_id=str(s.get("sensor_id")),
                    sensor_name=str(s.get("sensor_name")),
                    category=str(s.get("category", "other")),
                    sensor_source=str(s.get("sensor_source", "native_collector")),
                    unit=str(s.get("unit", "")),
                    status=status_enum,
                    value=float(val) if isinstance(val, (int, float)) else None,
                    timestamp=str(s.get("timestamp", raw.get("timestamp", ""))),
                    note=s.get("note"),
                )
            )

        mem = raw.get("memory_breakdown", {})
        summary = dict(raw.get("summary", {}))
        summary["memory_used_bytes"] = mem.get("used_bytes", 0)
        summary["memory_total_bytes"] = mem.get("total_bytes", 0)
        summary["thermal_pressure"] = raw.get("thermal_pressure", "nominal")

        return HardwareSnapshot(
            device=self._profile,
            timestamp=str(raw.get("timestamp")),
            timestamp_ms=int(raw.get("timestamp_ms", int(time.time() * 1000))),
            collector_backend=str(raw.get("collector_backend", "swift_native_m4_collector")),
            memory_breakdown=mem,
            summary=summary,
            sensors=sensors,
            per_core_cpu_pct=[float(x) for x in raw.get("per_core_cpu_pct", [])],
        )

    @property
    def collector_status(self) -> Dict[str, Any]:
        alive = self._proc is not None and self._proc.poll() is None
        return {
            "active": alive or self._bin_path.exists(),
            "backend": "swift_native_m4_collector" if self._bin_path.exists() else "psutil_baseline",
            "native_binary_ready": self._bin_path.exists(),
            "sample_interval_ms": int(get_config().get("hardware_monitor", "sample_interval_ms", 1000)),
        }

    def get_device_profile(self) -> DeviceProfile:
        with self._lock:
            if self._profile is not None:
                return self._profile
        snap = self.collect_snapshot()
        return snap.device

    def collect_snapshot(self) -> HardwareSnapshot:
        with self._lock:
            if self._latest_snapshot is not None:
                # If daemon died unexpectedly, restart it
                if self._proc is not None and self._proc.poll() is not None:
                    self._start_stream_daemon()
                return self._latest_snapshot

        # Wait briefly for initial stream frame, else invoke --once
        for _ in range(12):
            time.sleep(0.08)
            with self._lock:
                if self._latest_snapshot is not None:
                    return self._latest_snapshot

        if self._bin_path.exists():
            try:
                res = subprocess.run(
                    [str(self._bin_path), "--once"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if res.returncode == 0 and res.stdout.strip():
                    snap = self._parse_payload(json.loads(res.stdout))
                    with self._lock:
                        self._latest_snapshot = snap
                    return snap
            except Exception:
                pass

        return self._fallback.collect_snapshot()

    def shutdown(self) -> None:
        self._running = False
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                pass
            self._proc = None
