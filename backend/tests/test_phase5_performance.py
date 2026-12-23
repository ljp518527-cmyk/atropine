"""Phase 5 automated verification tests: Standardized Inference Performance Suite (Warmup, Median/Mean/Std, Sensor Curve Association)."""
from __future__ import annotations

from pathlib import Path
import time
import pytest

from backend.app import create_app
from backend.core.config import reset_config_for_tests
from backend.hardware.scanner import reset_hardware_adapter
from backend.model_manager.ollama_service import OllamaModelService
from backend.storage.database import reset_db_for_tests


@pytest.fixture()
def perf_env(tmp_path: Path):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_perf_test")
    db = reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()
    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    yield app, db, cfg
    reset_hardware_adapter()


def test_real_standardized_performance_protocol_with_sensor_association(perf_env):
    app, db, _ = perf_env
    svc = OllamaModelService()
    if not svc.is_available():
        pytest.skip("Ollama offline")

    local_models = [m for m in svc.sync_and_list_models(include_compatibility=False) if not m["is_cloud_remote"]]
    if not local_models:
        pytest.skip("No local models")
    fastest = sorted(local_models, key=lambda m: m["file_size_bytes"])[0]["name"]

    client = app.test_client()
    res = client.post(
        "/api/v1/performance/runs",
        json={
            "model_name": fastest,
            "execution_mode": "native",
            "prompt_preset": "short_128",
            "context_length": 2048,
            "output_tokens_target": 64,
            "warmup_iterations": 1,
            "test_iterations": 2,
            "measure_cold_load": True,
        },
    )
    assert res.status_code == 202
    perf_run_id = res.get_json()["data"]["task_id"]

    deadline = time.time() + 90
    detail = None
    while time.time() < deadline:
        r = client.get(f"/api/v1/performance/runs/{perf_run_id}")
        detail = r.get_json()["data"]
        if detail["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.5)

    assert detail is not None
    assert detail["status"] == "completed", f"Perf test failed: {detail.get('error_message')}"
    assert detail["load_time_ms"] > 0
    assert detail["output_tps_median"] > 0
    assert detail["ttft_median_ms"] > 0
    # 1 warmup + 2 formal iterations = 3 sample rows
    assert len(detail["samples"]) == 3
    assert sum(1 for s in detail["samples"] if s["is_warmup"] == 1) == 1
    assert sum(1 for s in detail["samples"] if s["is_warmup"] == 0) == 2
    # Associated sensor time-series must be non-empty
    assert len(detail["sensor_history"]["series"]) >= 4
