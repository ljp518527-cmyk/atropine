"""Phase 2 automated verification tests: macOS M4 Swift Native Collector, SQLite batching, task binding, and export."""
from __future__ import annotations

from pathlib import Path
import platform
import pytest

from backend.app import create_app
from backend.core.config import reset_config_for_tests
from backend.hardware.monitor import HardwareMonitorService
from backend.hardware.scanner import get_hardware_adapter, reset_hardware_adapter
from backend.storage.database import reset_db_for_tests


@pytest.fixture()
def hw_env(tmp_path: Path):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_hw_test")
    db = reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()
    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    yield app, db, cfg
    reset_hardware_adapter()


def test_macos_native_collector_real_sensors_and_passive_fan_rule(hw_env):
    adapter = get_hardware_adapter()
    snap = adapter.collect_snapshot()

    if platform.system() == "Darwin":
        assert snap.collector_backend == "swift_native_m4_collector"
        assert snap.device.memory_architecture == "unified"
        assert snap.memory_breakdown["compressed_bytes"] is not None
        assert snap.memory_breakdown["compressed_bytes"] > 0

        by_id = {s.sensor_id: s for s in snap.sensors}
        assert by_id["soc_temperature_avg"].status.value == "valid"
        assert 15.0 < by_id["soc_temperature_avg"].value < 110.0

        # Fanless MacBook Air M4 (Mac16,12) MUST mark fan unavailable with value=None (never 0)
        if snap.device.cooling_type == "passive":
            fan = by_id["cooling_fan_0_rpm"]
            assert fan.status.value == "unavailable"
            assert fan.value is None

        # Any non-valid sensor must have value=None
        for s in snap.sensors:
            if s.status.value not in ("valid", "simulated"):
                assert s.value is None, f"Sensor {s.sensor_id} leaked non-null value for status {s.status}"


def test_batch_persistence_task_association_and_csv_export(hw_env):
    app, db, _ = hw_env
    monitor = HardwareMonitorService()

    monitor.bind_task("run_test_assoc_001")
    monitor.sample_once()
    monitor.sample_once()
    flushed = monitor.flush_to_db()
    monitor.bind_task(None)

    assert flushed >= 10
    summary = monitor.summarize_task_telemetry("run_test_assoc_001")
    assert summary["peak_memory_bytes"] is not None and summary["peak_memory_bytes"] > 0
    if platform.system() == "Darwin":
        assert summary["peak_temp_c"] is not None and summary["peak_temp_c"] > 15.0

    # Verify HTTP API endpoints
    client = app.test_client()
    r_snap = client.get("/api/v1/hardware/snapshot")
    assert r_snap.status_code == 200
    assert r_snap.get_json()["success"] is True

    r_sensors = client.get("/api/v1/hardware/sensors?category=temperature")
    assert r_sensors.status_code == 200
    assert r_sensors.get_json()["data"]["counts"]["total"] >= 1

    r_csv = client.get("/api/v1/hardware/export?format=csv&range=5m")
    assert r_csv.status_code == 200
    assert "sensor_id" in r_csv.get_data(as_text=True)
