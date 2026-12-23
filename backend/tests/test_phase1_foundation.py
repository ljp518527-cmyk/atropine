"""Phase 1 automated verification tests: SQLite 12-table schema, Sensor contract, and Flask /api/v1."""
from __future__ import annotations

from pathlib import Path
import pytest

from backend.app import create_app
from backend.core.config import reset_config_for_tests
from backend.hardware.base import SensorReading, SensorStatus
from backend.hardware.scanner import reset_hardware_adapter
from backend.storage.database import reset_db_for_tests


@pytest.fixture()
def test_env(tmp_path: Path):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_test_data")
    db = reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()
    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    yield app, db, cfg
    reset_hardware_adapter()


def test_sqlite_12_core_tables_and_default_scoring_profile(test_env):
    _, db, _ = test_env
    tables = set(db.list_tables())
    expected_12_tables = {
        "devices",
        "hardware_sensors",
        "sensor_samples",
        "models",
        "datasets",
        "benchmark_runs",
        "benchmark_results",
        "performance_runs",
        "performance_samples",
        "scoring_profiles",
        "recommendations",
        "reports",
    }
    assert expected_12_tables.issubset(tables)
    assert "schema_migrations" in tables

    profile = db.query_one("SELECT * FROM scoring_profiles WHERE profile_id = 'atropine_scoring_v1.0'")
    assert profile is not None
    assert profile["version"] == "1.0.0"
    assert profile["is_active"] == 1


def test_sensor_reading_never_converts_unavailable_to_zero():
    # Even if caller mistakenly passes value=0.0 when status is UNAVAILABLE, SensorReading forces value=None
    r = SensorReading(
        sensor_id="cooling_fan_0_rpm",
        sensor_name="Fan 0",
        category="fan",
        sensor_source="apple_smc",
        unit="RPM",
        status=SensorStatus.UNAVAILABLE,
        value=0.0,
    )
    assert r.value is None
    assert r.to_dict()["value"] is None
    assert r.to_dict()["status"] == "unavailable"


def test_system_status_and_demo_mode_contract(test_env):
    app, db, _ = test_env
    client = app.test_client()

    resp = client.get("/api/v1/system/status")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["mode"] == "live"
    assert body["data"]["app_version"] == "1.0.0"
    assert body["data"]["device"]["cpu"]["total_cores"] > 0

    # Device must be persisted in SQLite devices table
    devices = db.query_all("SELECT * FROM devices")
    assert len(devices) == 1

    # Toggle demo mode
    demo_resp = client.post("/api/v1/system/demo-mode", json={"enabled": True})
    assert demo_resp.status_code == 200
    assert demo_resp.get_json()["mode"] == "demo"
