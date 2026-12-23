"""Phase 8 automated verification tests: Windows RTX 4060 Laptop + Ryzen 9 7945HX Hardware Adapter Contract."""
from __future__ import annotations

from pathlib import Path
import pytest

from backend.core.config import reset_config_for_tests
import backend.hardware.adapters.windows as win_mod
from backend.storage.database import reset_db_for_tests


def test_windows_adapter_rtx4060_ryzen7945hx_sensor_contract(tmp_path: Path, monkeypatch):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_win_test")
    reset_db_for_tests(db_path=cfg.db_path)

    # Simulate target compatible environment from Spec header: Ryzen 9 7945HX + RTX 4060 Laptop 8GB
    monkeypatch.setattr(win_mod.WindowsHardwareAdapter, "_detect_cpu_brand", lambda self: "AMD Ryzen 9 7945HX with Radeon Graphics")
    monkeypatch.setattr(
        win_mod,
        "collect_nvml_gpu_telemetry",
        lambda: {
            "source": "nvml",
            "model": "NVIDIA GeForce RTX 4060 Laptop GPU",
            "driver_version": "566.14",
            "vram_total_bytes": 8 * (1024 ** 3),
            "vram_used_bytes": int(3.2 * (1024 ** 3)),
            "gpu_util_pct": 64.0,
            "mem_ctrl_util_pct": 41.0,
            "temp_c": 67.0,
            "power_w": 78.4,
            "power_limit_w": 115.0,
            "core_clock_mhz": 2250.0,
            "mem_clock_mhz": 8001.0,
            "fan_speed_pct": None,  # Laptop EC fan often unexposed in NVML -> must become unavailable (None), never 0!
            "thermal_throttling": False,
        },
    )
    monkeypatch.setattr(
        win_mod,
        "collect_lhm_cpu_sensors",
        lambda: {
            "lhm_available": None,
            "cpu_temp_c": None,
            "cpu_power_w": None,
            "cpu_voltage_v": None,
            "cpu_fan_rpm": None,
        },
    )

    adapter = win_mod.WindowsHardwareAdapter()
    profile = adapter.get_device_profile()
    assert profile.platform == "Windows"
    assert profile.acceleration_backend == "CUDA"
    assert profile.memory_architecture == "discrete"
    assert profile.vram_bytes == 8 * (1024 ** 3)
    assert "RTX 4060" in profile.gpu_model

    snap = adapter.collect_snapshot()
    by_id = {s.sensor_id: s for s in snap.sensors}
    assert by_id["gpu_temperature"].status.value == "valid"
    assert by_id["gpu_temperature"].value == 67.0
    assert by_id["gpu_package_power"].value == 78.4
    assert by_id["gpu_clock_freq"].value == 2250.0
    assert by_id["gpu_mem_clock_freq"].value == 8001.0

    # Unexposed laptop fan & unstarted LHM CPU temp MUST be unavailable with value=None (never 0!)
    assert by_id["gpu_fan_speed_pct"].status.value == "unavailable"
    assert by_id["gpu_fan_speed_pct"].value is None
    assert by_id["cpu_temperature"].status.value == "unavailable"
    assert by_id["cpu_temperature"].value is None
