"""Continuous hardware telemetry ring buffer, SSE publisher, and 5s SQLite batch writer."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import math
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Set

from backend.core.config import get_config
from backend.core.sse_broker import sse_broker
from backend.hardware.base import HardwareSnapshot
from backend.hardware.scanner import get_hardware_adapter
from backend.storage.database import get_db


class HardwareMonitorService:
    """Samples hardware telemetry, broadcasts SSE ticks, and batch-persists to SQLite."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        max_sec = int(get_config().get("hardware_monitor", "ring_buffer_seconds", 3600))
        self._ring: Deque[Dict[str, Any]] = deque(maxlen=max(300, max_sec))
        self._pending_db_rows: List[tuple] = []
        self._registered_sensors: Set[tuple[str, str]] = set()
        self._active_task_run_id: Optional[str] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_flush_ts = time.time()
        self._last_prune_ts = 0.0

    def bind_task(self, task_run_id: Optional[str]) -> None:
        """Associate live sensor samples with a running benchmark or performance test ID."""
        with self._lock:
            self._active_task_run_id = task_run_id
        if task_run_id is None:
            self.flush_to_db()

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
            self._thread = threading.Thread(
                target=self._loop,
                name="atropine-hw-monitor",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._running = False
        self.flush_to_db()

    def sample_once(self) -> HardwareSnapshot:
        adapter = get_hardware_adapter()
        snap = adapter.collect_snapshot()
        snap_dict = snap.to_dict()

        with self._lock:
            task_id = self._active_task_run_id
            snap_dict["bound_task_run_id"] = task_id
            self._ring.append(snap_dict)

            dev_id = snap.device.device_id
            ts_ms = snap.timestamp_ms
            new_sensor_defs: List[tuple] = []

            for s in snap.sensors:
                key = (dev_id, s.sensor_id)
                if key not in self._registered_sensors:
                    new_sensor_defs.append(
                        (dev_id, s.sensor_id, s.sensor_name, s.category, s.unit, s.sensor_source, snap.timestamp)
                    )
                    self._registered_sensors.add(key)

                self._pending_db_rows.append(
                    (
                        dev_id,
                        s.sensor_id,
                        ts_ms,
                        s.value,
                        s.status.value,
                        task_id,
                        s.note,
                    )
                )

        if new_sensor_defs:
            self._register_sensor_metadata(new_sensor_defs)

        sse_broker.publish("hardware", "hardware_tick", snap_dict)

        flush_sec = float(get_config().get("hardware_monitor", "db_batch_flush_seconds", 5.0))
        if (time.time() - self._last_flush_ts) >= flush_sec or len(self._pending_db_rows) >= 400:
            self.flush_to_db()

        return snap

    def _register_sensor_metadata(self, defs: List[tuple]) -> None:
        try:
            db = get_db()
            with db.transaction() as conn:
                conn.executemany(
                    """
                    INSERT INTO hardware_sensors(
                        device_id, sensor_id, sensor_name, category, unit, sensor_source, first_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(device_id, sensor_id) DO UPDATE SET
                        sensor_name = excluded.sensor_name,
                        unit = excluded.unit,
                        sensor_source = excluded.sensor_source
                    """,
                    defs,
                )
        except Exception:
            pass

    def flush_to_db(self) -> int:
        with self._lock:
            if not self._pending_db_rows:
                self._last_flush_ts = time.time()
                return 0
            batch = list(self._pending_db_rows)
            self._pending_db_rows.clear()
            self._last_flush_ts = time.time()

        try:
            db = get_db()
            with db.transaction() as conn:
                conn.executemany(
                    """
                    INSERT INTO sensor_samples(
                        device_id, sensor_id, timestamp_ms, value, status, task_run_id, note
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    batch,
                )
                # Periodic retention cleanup for unbound background samples (once every 10 minutes)
                now = time.time()
                if now - self._last_prune_ts > 600:
                    retention_h = int(get_config().get("hardware_monitor", "raw_retention_hours", 24))
                    cutoff_ms = int((now - retention_h * 3600) * 1000)
                    conn.execute(
                        "DELETE FROM sensor_samples WHERE task_run_id IS NULL AND timestamp_ms < ?",
                        (cutoff_ms,),
                    )
                    self._last_prune_ts = now
            return len(batch)
        except Exception:
            return 0

    def latest_snapshot_dict(self) -> Dict[str, Any]:
        with self._lock:
            if self._ring:
                return self._ring[-1]
        return self.sample_once().to_dict()

    def query_history(
        self,
        sensor_ids: Optional[List[str]] = None,
        start_ms: Optional[int] = None,
        end_ms: Optional[int] = None,
        task_run_id: Optional[str] = None,
        max_points: int = 600,
    ) -> Dict[str, Any]:
        self.flush_to_db()
        db = get_db()
        dev_id = get_hardware_adapter().get_device_profile().device_id

        clauses = ["s.device_id = ?"]
        params: List[Any] = [dev_id]

        if task_run_id:
            clauses.append("s.task_run_id = ?")
            params.append(task_run_id)
        if start_ms is not None:
            clauses.append("s.timestamp_ms >= ?")
            params.append(int(start_ms))
        if end_ms is not None:
            clauses.append("s.timestamp_ms <= ?")
            params.append(int(end_ms))
        if sensor_ids:
            placeholders = ",".join("?" for _ in sensor_ids)
            clauses.append(f"s.sensor_id IN ({placeholders})")
            params.extend(sensor_ids)

        where_sql = " AND ".join(clauses)
        rows = db.query_all(
            f"""
            SELECT s.sensor_id, h.sensor_name, h.category, h.unit, h.sensor_source,
                   s.timestamp_ms, s.value, s.status
            FROM sensor_samples s
            LEFT JOIN hardware_sensors h
              ON s.device_id = h.device_id AND s.sensor_id = h.sensor_id
            WHERE {where_sql}
            ORDER BY s.timestamp_ms ASC
            """,
            tuple(params),
        )

        series_map: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            sid = r["sensor_id"]
            entry = series_map.setdefault(
                sid,
                {
                    "sensor_id": sid,
                    "sensor_name": r.get("sensor_name") or sid,
                    "category": r.get("category") or "other",
                    "unit": r.get("unit") or "",
                    "sensor_source": r.get("sensor_source") or "native",
                    "points": [],
                    "valid_values": [],
                },
            )
            val = r["value"]
            entry["points"].append(
                {
                    "timestamp_ms": r["timestamp_ms"],
                    "value": round(float(val), 3) if isinstance(val, (int, float)) else None,
                    "status": r["status"],
                }
            )
            if r["status"] == "valid" and isinstance(val, (int, float)):
                entry["valid_values"].append(float(val))

        result_series: List[Dict[str, Any]] = []
        for sid, entry in series_map.items():
            pts = entry["points"]
            if len(pts) > max_points and max_points > 10:
                stride = max(1, math.ceil(len(pts) / max_points))
                pts = pts[::stride]
            vals = entry["valid_values"]
            stats = {
                "min": round(min(vals), 3) if vals else None,
                "max": round(max(vals), 3) if vals else None,
                "avg": round(sum(vals) / len(vals), 3) if vals else None,
                "sample_count": len(vals),
            }
            result_series.append(
                {
                    "sensor_id": sid,
                    "sensor_name": entry["sensor_name"],
                    "category": entry["category"],
                    "unit": entry["unit"],
                    "sensor_source": entry["sensor_source"],
                    "stats": stats,
                    "points": pts,
                }
            )

        return {
            "device_id": dev_id,
            "task_run_id": task_run_id,
            "series": result_series,
        }

    def summarize_task_telemetry(self, task_run_id: str) -> Dict[str, Any]:
        """Compute aggregate hardware metrics recorded during a specific benchmark or performance run."""
        hist = self.query_history(task_run_id=task_run_id, max_points=5000)
        by_id = {s["sensor_id"]: s for s in hist.get("series", [])}

        def stat(sid: str, key: str) -> Optional[float]:
            s = by_id.get(sid)
            return s["stats"].get(key) if s else None

        gb = 1073741824
        peak_mem_gb = stat("unified_memory_used_gb", "max") or stat("system_memory_used_gb", "max")
        avg_mem_gb = stat("unified_memory_used_gb", "avg") or stat("system_memory_used_gb", "avg")
        peak_ollama_gb = stat("ollama_process_memory_gb", "max")
        peak_swap_gb = stat("swap_memory_used_gb", "max")

        peak_temp = stat("soc_temperature_max", "max") or stat("gpu_temperature", "max") or stat("cpu_temperature", "max")
        avg_temp = stat("soc_temperature_avg", "avg") or stat("gpu_temperature", "avg") or stat("cpu_temperature", "avg")

        peak_power = stat("system_total_power", "max") or stat("gpu_package_power", "max")
        avg_power = stat("system_total_power", "avg") or stat("gpu_package_power", "avg")

        # Integrate approximate energy in Joules if power time series has >= 2 points
        energy_j: Optional[float] = None
        pwr_series = by_id.get("system_total_power") or by_id.get("gpu_package_power")
        if pwr_series and len(pwr_series["points"]) >= 2:
            pts = [p for p in pwr_series["points"] if isinstance(p["value"], (int, float))]
            if len(pts) >= 2:
                total_j = 0.0
                for i in range(1, len(pts)):
                    dt_s = (pts[i]["timestamp_ms"] - pts[i - 1]["timestamp_ms"]) / 1000.0
                    if 0 < dt_s < 30:
                        total_j += 0.5 * (pts[i]["value"] + pts[i - 1]["value"]) * dt_s
                if total_j > 0:
                    energy_j = round(total_j, 2)

        thermal_lvl = stat("thermal_pressure_level", "max")
        thermal_map = {0: "nominal", 1: "fair", 2: "serious", 3: "critical"}
        thermal_str = thermal_map.get(int(thermal_lvl), "nominal") if thermal_lvl is not None else "nominal"

        return {
            "peak_memory_bytes": int(peak_mem_gb * gb) if peak_mem_gb is not None else None,
            "avg_memory_bytes": int(avg_mem_gb * gb) if avg_mem_gb is not None else None,
            "peak_ollama_memory_bytes": int(peak_ollama_gb * gb) if peak_ollama_gb is not None else None,
            "swap_used_peak_bytes": int(peak_swap_gb * gb) if peak_swap_gb is not None else 0,
            "avg_cpu_util_pct": stat("cpu_total_utilization", "avg"),
            "avg_gpu_util_pct": stat("gpu_active_utilization", "avg"),
            "peak_temp_c": peak_temp,
            "avg_temp_c": avg_temp,
            "peak_power_w": peak_power,
            "avg_power_w": avg_power,
            "energy_joules": energy_j,
            "thermal_pressure_max": thermal_str,
        }

    def _loop(self) -> None:
        while self._running:
            t0 = time.time()
            try:
                self.sample_once()
            except Exception:
                pass
            interval_s = max(0.5, float(get_config().get("hardware_monitor", "sample_interval_ms", 1000)) / 1000.0)
            elapsed = time.time() - t0
            time.sleep(max(0.1, interval_s - elapsed))


_monitor_lock = threading.Lock()
_monitor_instance: Optional[HardwareMonitorService] = None


def get_hardware_monitor() -> HardwareMonitorService:
    global _monitor_instance
    with _monitor_lock:
        if _monitor_instance is None:
            _monitor_instance = HardwareMonitorService()
        return _monitor_instance
