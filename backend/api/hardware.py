"""Hardware telemetry REST & SSE endpoints (/api/v1/hardware/* & /api/v1/stream/hardware)."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
import math
import time
from typing import Any, Dict, List
from flask import Blueprint, Response, request

from backend.core.envelope import api_error, api_success, current_mode
from backend.core.sse_broker import sse_broker
from backend.hardware.monitor import get_hardware_monitor
from backend.hardware.scanner import get_hardware_adapter

hardware_bp = Blueprint("hardware_api", __name__)

RANGE_TO_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "6h": 21600,
    "24h": 86400,
}


def _build_demo_snapshot() -> Dict[str, Any]:
    """Explicitly labeled simulated snapshot ONLY when Demo Mode is active (Spec §10.3)."""
    now = datetime.now(timezone.utc).astimezone()
    now_iso = now.isoformat()
    now_ms = int(now.timestamp() * 1000)
    phase = (now_ms / 2500.0) % (2 * math.pi)
    cpu = round(28.0 + 12.0 * math.sin(phase), 1)
    gpu = round(42.0 + 18.0 * math.cos(phase), 1)
    temp = round(54.0 + 4.5 * math.sin(phase * 0.6), 1)
    pwr = round(14.5 + 3.2 * math.cos(phase * 0.8), 2)

    return {
        "device": {
            "device_id": "demo_apple_m4_24g",
            "hostname": "demo-workstation.local",
            "display_name": "[DEMO] Apple M4 Reference (24GB Unified)",
            "model_identifier": "Mac16,12-DEMO",
            "platform": "macOS",
            "os_version": "27.4",
            "architecture": "arm64",
            "cpu": {"model": "Apple M4 (DEMO)", "total_cores": 10, "p_cores": 4, "e_cores": 6},
            "gpu": {
                "model": "Apple M4 10-Core GPU (DEMO)",
                "vendor": "Apple",
                "cores": 10,
                "acceleration": "Metal",
                "vram_bytes": None,
                "metal_max_working_set_bytes": 19069665280,
            },
            "memory_architecture": "unified",
            "total_memory_bytes": 25769803776,
            "cooling_type": "passive",
        },
        "timestamp": now_iso,
        "timestamp_ms": now_ms,
        "collector_backend": "simulated_demo_mode",
        "memory_breakdown": {
            "total_bytes": 25769803776,
            "used_bytes": 17179869184,
            "available_bytes": 8589934592,
            "wired_bytes": 2684354560,
            "compressed_bytes": 2147483648,
            "swap_total_bytes": 0,
            "swap_used_bytes": 0,
            "ollama_process_bytes": 6442450944,
            "metal_max_working_set_bytes": 19069665280,
        },
        "summary": {
            "cpu_utilization_pct": cpu,
            "gpu_utilization_pct": gpu,
            "memory_used_bytes": 17179869184,
            "memory_total_bytes": 25769803776,
            "memory_used_pct": 66.7,
            "soc_temp_c": temp,
            "cpu_temp_c": temp + 2.1,
            "gpu_temp_c": temp - 0.8,
            "package_power_w": pwr,
            "cpu_power_w": round(pwr * 0.35, 2),
            "gpu_power_w": round(pwr * 0.52, 2),
            "dc_in_voltage_v": 20.15,
            "dc_in_current_a": round(pwr / 20.15, 3),
            "p_core_freq_mhz": 3840.0,
            "e_core_freq_mhz": 2592.0,
            "gpu_freq_mhz": 1180.0,
            "thermal_pressure": "nominal",
        },
        "per_core_cpu_pct": [cpu * 0.6, cpu * 0.7, cpu * 0.5, cpu * 0.6, cpu * 0.5, cpu * 0.4, cpu * 1.3, cpu * 1.4, cpu * 1.2, cpu * 1.1],
        "sensors": [
            {
                "sensor_id": "cpu_total_utilization",
                "sensor_name": "CPU Total Utilization",
                "category": "utilization",
                "sensor_source": "demo_simulator",
                "value": cpu,
                "unit": "%",
                "timestamp": now_iso,
                "status": "simulated",
                "note": "DEMO MODE SIMULATED DATA",
            },
            {
                "sensor_id": "gpu_active_utilization",
                "sensor_name": "GPU Active Residency",
                "category": "utilization",
                "sensor_source": "demo_simulator",
                "value": gpu,
                "unit": "%",
                "timestamp": now_iso,
                "status": "simulated",
                "note": "DEMO MODE SIMULATED DATA",
            },
            {
                "sensor_id": "soc_temperature_avg",
                "sensor_name": "SoC Die Average Temp",
                "category": "temperature",
                "sensor_source": "demo_simulator",
                "value": temp,
                "unit": "C",
                "timestamp": now_iso,
                "status": "simulated",
                "note": "DEMO MODE SIMULATED DATA",
            },
            {
                "sensor_id": "system_total_power",
                "sensor_name": "System Total Power",
                "category": "power",
                "sensor_source": "demo_simulator",
                "value": pwr,
                "unit": "W",
                "timestamp": now_iso,
                "status": "simulated",
                "note": "DEMO MODE SIMULATED DATA",
            },
            {
                "sensor_id": "cooling_fan_0_rpm",
                "sensor_name": "System Cooling Fan",
                "category": "fan",
                "sensor_source": "demo_simulator",
                "value": None,
                "unit": "RPM",
                "timestamp": now_iso,
                "status": "unavailable",
                "note": "Passive cooling architecture",
            },
        ],
    }


@hardware_bp.route("/api/v1/hardware/device", methods=["GET"])
def get_device():
    mode = current_mode()
    if mode == "demo":
        return api_success(_build_demo_snapshot()["device"], mode="demo")
    profile = get_hardware_adapter().get_device_profile()
    return api_success(profile.to_dict(), mode="live")


@hardware_bp.route("/api/v1/hardware/snapshot", methods=["GET"])
def get_snapshot():
    mode = current_mode()
    if mode == "demo":
        return api_success(_build_demo_snapshot(), mode="demo")
    snap = get_hardware_monitor().latest_snapshot_dict()
    return api_success(snap, mode="live")


@hardware_bp.route("/api/v1/hardware/sensors", methods=["GET"])
def list_sensors():
    mode = current_mode()
    snap = _build_demo_snapshot() if mode == "demo" else get_hardware_monitor().latest_snapshot_dict()
    sensors: List[Dict[str, Any]] = list(snap.get("sensors", []))

    category = (request.args.get("category") or "").strip().lower()
    source = (request.args.get("source") or "").strip().lower()
    status = (request.args.get("status") or "").strip().lower()
    search = (request.args.get("search") or "").strip().lower()

    if category and category != "all":
        sensors = [s for s in sensors if str(s.get("category", "")).lower() == category]
    if source and source != "all":
        sensors = [s for s in sensors if str(s.get("sensor_source", "")).lower() == source]
    if status and status != "all":
        sensors = [s for s in sensors if str(s.get("status", "")).lower() == status]
    if search:
        sensors = [
            s for s in sensors
            if search in str(s.get("sensor_id", "")).lower()
            or search in str(s.get("sensor_name", "")).lower()
        ]

    counts = {
        "total": len(sensors),
        "valid": sum(1 for s in sensors if s.get("status") == "valid"),
        "unavailable": sum(1 for s in sensors if s.get("status") == "unavailable"),
        "permission_denied": sum(1 for s in sensors if s.get("status") == "permission_denied"),
        "simulated": sum(1 for s in sensors if s.get("status") == "simulated"),
    }
    return api_success({"counts": counts, "sensors": sensors}, mode=mode)


@hardware_bp.route("/api/v1/hardware/history", methods=["GET"])
def get_history():
    mode = current_mode()
    range_key = request.args.get("range", "5m").strip()
    task_run_id = request.args.get("task_run_id") or None
    sensor_ids_raw = (request.args.get("sensor_ids") or "").strip()
    sensor_ids = [x.strip() for x in sensor_ids_raw.split(",") if x.strip()] if sensor_ids_raw else None

    now_ms = int(time.time() * 1000)
    start_ms = request.args.get("start_ms", type=int)
    end_ms = request.args.get("end_ms", type=int) or now_ms

    if start_ms is None and not task_run_id:
        sec = RANGE_TO_SECONDS.get(range_key, 300)
        start_ms = end_ms - sec * 1000

    if mode == "demo":
        # Generate isolated demo time series labeled simulated
        pts_cpu, pts_temp, pts_pwr = [], [], []
        s_ms = start_ms or (end_ms - 300_000)
        step = max(1000, (end_ms - s_ms) // 60)
        for idx, t in enumerate(range(s_ms, end_ms + 1, step)):
            pts_cpu.append({"timestamp_ms": t, "value": round(30 + 14 * math.sin(idx * 0.25), 2), "status": "simulated"})
            pts_temp.append({"timestamp_ms": t, "value": round(52 + 5 * math.sin(idx * 0.15), 2), "status": "simulated"})
            pts_pwr.append({"timestamp_ms": t, "value": round(13.5 + 3.8 * math.cos(idx * 0.2), 2), "status": "simulated"})
        return api_success(
            {
                "device_id": "demo_apple_m4_24g",
                "task_run_id": task_run_id,
                "series": [
                    {
                        "sensor_id": "cpu_total_utilization",
                        "sensor_name": "CPU Total Utilization (SIMULATED)",
                        "category": "utilization",
                        "unit": "%",
                        "sensor_source": "demo_simulator",
                        "stats": {"min": 16.0, "max": 44.0, "avg": 30.1, "sample_count": len(pts_cpu)},
                        "points": pts_cpu,
                    },
                    {
                        "sensor_id": "soc_temperature_avg",
                        "sensor_name": "SoC Die Average Temp (SIMULATED)",
                        "category": "temperature",
                        "unit": "C",
                        "sensor_source": "demo_simulator",
                        "stats": {"min": 47.0, "max": 57.0, "avg": 52.0, "sample_count": len(pts_temp)},
                        "points": pts_temp,
                    },
                    {
                        "sensor_id": "system_total_power",
                        "sensor_name": "System Total Power (SIMULATED)",
                        "category": "power",
                        "unit": "W",
                        "sensor_source": "demo_simulator",
                        "stats": {"min": 9.7, "max": 17.3, "avg": 13.5, "sample_count": len(pts_pwr)},
                        "points": pts_pwr,
                    },
                ],
            },
            mode="demo",
        )

    data = get_hardware_monitor().query_history(
        sensor_ids=sensor_ids,
        start_ms=start_ms,
        end_ms=end_ms,
        task_run_id=task_run_id,
    )
    return api_success(data, mode="live")


@hardware_bp.route("/api/v1/hardware/export", methods=["GET"])
def export_hardware_data():
    fmt = (request.args.get("format") or "csv").strip().lower()
    range_key = request.args.get("range", "15m").strip()
    task_run_id = request.args.get("task_run_id") or None
    now_ms = int(time.time() * 1000)
    sec = RANGE_TO_SECONDS.get(range_key, 900)
    start_ms = None if task_run_id else (now_ms - sec * 1000)

    hist = get_hardware_monitor().query_history(
        start_ms=start_ms,
        end_ms=now_ms,
        task_run_id=task_run_id,
        max_points=10000,
    )

    if fmt == "json":
        return Response(
            json.dumps(hist, indent=2, ensure_ascii=False),
            mimetype="application/json",
            headers={"Content-Disposition": "attachment; filename=atropine_sensors.json"},
        )

    if fmt != "csv":
        return api_error("UNSUPPORTED_FORMAT", "Supported export formats: csv, json")

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["timestamp_ms", "sensor_id", "sensor_name", "category", "value", "unit", "status", "source", "task_run_id"])
    for s in hist.get("series", []):
        for pt in s.get("points", []):
            writer.writerow([
                pt["timestamp_ms"],
                s["sensor_id"],
                s["sensor_name"],
                s["category"],
                "" if pt["value"] is None else pt["value"],
                s["unit"],
                pt["status"],
                s["sensor_source"],
                task_run_id or "",
            ])

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=atropine_sensors.csv"},
    )


@hardware_bp.route("/api/v1/stream/hardware", methods=["GET"])
def stream_hardware():
    initial = get_hardware_monitor().latest_snapshot_dict()
    return sse_broker.stream_response("hardware", initial_event=("hardware_tick", initial))
