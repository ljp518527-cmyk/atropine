"""Phase 3 automated verification tests: Ollama local model discovery, cloud tag filtering, compatibility math, and delete safety."""
from __future__ import annotations

from pathlib import Path
import pytest

from backend.app import create_app
from backend.core.config import reset_config_for_tests
from backend.hardware.scanner import get_hardware_adapter, reset_hardware_adapter
from backend.model_manager.compatibility import analyze_model_compatibility, parse_parameter_billions
from backend.storage.database import reset_db_for_tests


@pytest.fixture()
def model_env(tmp_path: Path):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_model_test")
    db = reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()
    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    yield app, db, cfg
    reset_hardware_adapter()


def test_parameter_parsing_and_theoretical_vs_observed_separation(model_env):
    # Regression test against legacy 1000x division bug ('8B' MUST be 8.0, never 0.008)
    assert parse_parameter_billions("8B") == 8.0
    assert parse_parameter_billions("1.7B") == 1.7
    assert parse_parameter_billions("500M") == 0.5
    assert parse_parameter_billions(None, 7_615_616_512) == 7.616

    device = get_hardware_adapter().get_device_profile()
    sample_8b = {
        "model_id": "llama3.1:8b",
        "name": "llama3.1:8b",
        "parameter_size": "8.0B",
        "quantization": "Q4_K_M",
        "file_size_bytes": int(4.7 * (1024 ** 3)),
        "context_length_default": 8192,
        "is_cloud_remote": False,
    }
    comp = analyze_model_compatibility(sample_8b, device, context_length=8192)
    assert comp["theoretical_estimate"]["is_theoretical"] is True
    # 8B Q4_K_M + 8k KV cache + overhead must be realistically ~5.5-7.5 GB (never 6 MB!)
    est_gb = comp["theoretical_estimate"]["total_estimated_bytes"] / (1024 ** 3)
    assert 5.0 <= est_gb <= 8.5
    assert comp["observed_telemetry"]["has_observed_data"] is False


def test_real_ollama_discovery_and_delete_secondary_confirmation(model_env):
    app, db, _ = model_env
    client = app.test_client()

    res = client.get("/api/v1/models")
    assert res.status_code == 200
    payload = res.get_json()["data"]

    if payload["ollama_online"]:
        assert payload["local_count"] >= 1
        # Verify cloud models (like gpt-oss:20b-cloud) are properly separated
        for m in payload["models"]:
            if m["name"].endswith("-cloud") or m["file_size_bytes"] == 0:
                assert m["is_cloud_remote"] is True
                assert m["compatibility"]["can_run_locally"] is False
            else:
                assert m["compatibility"]["theoretical_estimate"]["total_estimated_bytes"] > 100_000_000

    # Delete endpoint MUST reject missing/mismatched secondary confirmation without touching Ollama
    del_res = client.post("/api/v1/models/delete", json={"model_id": "qwen3:1.7b", "confirm_name": "wrong"})
    assert del_res.status_code == 400
    assert del_res.get_json()["error"]["code"] == "CONFIRMATION_REQUIRED"
