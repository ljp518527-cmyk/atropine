"""Phase 6 automated verification tests: Versioned MQS, LPS, Scenario Suitability, Missing-Data Protection, and HTML/PDF Export."""
from __future__ import annotations

from pathlib import Path
import pytest

from backend.app import create_app
from backend.core.config import reset_config_for_tests
from backend.hardware.scanner import get_hardware_adapter, reset_hardware_adapter
from backend.scoring.engine import (
    compute_lps,
    compute_mqs,
    compute_scenario_suitability,
    load_active_scoring_profile,
    recompute_model_scores_and_report,
)
from backend.storage.database import reset_db_for_tests


@pytest.fixture()
def score_env(tmp_path: Path):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_score_test")
    db = reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()
    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    yield app, db, cfg
    reset_hardware_adapter()


def test_mqs_never_treats_missing_domains_as_zero_and_flags_partial(score_env):
    profile = load_active_scoring_profile()
    # Only 2 of 5 domains present, both scoring 80.0
    partial_results = [
        {"dataset_id": "ifeval", "dataset_version": "1.0.0", "mode": "standard", "normalized_score": 80.0, "stderr": 2.0, "questions_completed": 60, "questions_total": 60},
        {"dataset_id": "mmlu_pro", "dataset_version": "1.0.0", "mode": "standard", "normalized_score": 80.0, "stderr": 2.0, "questions_completed": 70, "questions_total": 70},
    ]
    mqs = compute_mqs(partial_results, profile)
    # If missing 3 domains were wrongly treated as 0, score would drop to 32.0! Must remain 80.0 partial!
    assert mqs["mqs_display"] == 80.0
    assert mqs["is_partial"] is True
    assert mqs["mqs_official"] is None
    assert mqs["domains_completed"] == 2
    assert mqs["domain_scores"]["coding"] is None

    # Complete all 5 domains in standard mode -> becomes official full MQS
    full_5 = partial_results + [
        {"dataset_id": "math_500", "dataset_version": "1.0.0", "mode": "standard", "normalized_score": 70.0, "stderr": 2.5, "questions_completed": 50, "questions_total": 50},
        {"dataset_id": "livecodebench", "dataset_version": "release_v2", "mode": "standard", "normalized_score": 75.0, "stderr": 3.0, "questions_completed": 30, "questions_total": 30},
        {"dataset_id": "cmmlu", "dataset_version": "1.0.1", "mode": "standard", "normalized_score": 85.0, "stderr": 2.0, "questions_completed": 60, "questions_total": 60},
    ]
    mqs_full = compute_mqs(full_5, profile)
    assert mqs_full["is_partial"] is False
    assert mqs_full["mqs_official"] == 78.0


def test_mqs_rejects_conflicting_benchmark_versions(score_env):
    profile = load_active_scoring_profile()
    conflicting = [
        {"dataset_id": "ifeval", "dataset_version": "1.0.0", "mode": "standard", "normalized_score": 75.0, "questions_completed": 50, "questions_total": 50},
        {"dataset_id": "ifeval", "dataset_version": "2.0.0", "mode": "standard", "normalized_score": 85.0, "questions_completed": 50, "questions_total": 50},
    ]
    with pytest.raises(ValueError, match="version conflict"):
        compute_mqs(conflicting, profile)


def test_lps_thermal_stability_and_scenario_suitability_and_report_exports(score_env):
    app, db, _ = score_env
    profile = load_active_scoring_profile()
    device = get_hardware_adapter().get_device_profile()

    stable_perf = {
        "perf_run_id": "pf_stable",
        "ttft_median_ms": 180.0,
        "output_tps_median": 55.0,
        "peak_ollama_memory_bytes": int(device.total_memory_bytes * 0.25),
        "swap_used_peak_bytes": 0,
        "thermal_pressure_max": "nominal",
        "tps_degradation_pct": 1.2,
        "thermal_throttle_detected": 0,
    }
    throttled_perf = {
        **stable_perf,
        "perf_run_id": "pf_throttled",
        "thermal_pressure_max": "serious",
        "tps_degradation_pct": 22.0,
        "thermal_throttle_detected": 1,
    }

    lps_stable = compute_lps(stable_perf, device, profile)
    lps_throttled = compute_lps(throttled_perf, device, profile)
    assert lps_stable["dimensions"]["thermal_stability"] == 100.0
    assert lps_throttled["dimensions"]["thermal_stability"] < 30.0
    assert lps_stable["lps_score"] > lps_throttled["lps_score"]

    # Insert synthetic completed records into isolated test DB to test report generation & HTML/PDF export
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO models(model_id, name, tag, source, parameter_size, quantization, file_size_bytes, discovered_at, updated_at)
            VALUES ('qwen3:1.7b', 'qwen3:1.7b', '1.7b', 'ollama', '2.0B', 'Q4_K_M', 1360000000, '2026-12-22', '2026-12-22')
            """
        )
        conn.execute(
            """
            INSERT INTO benchmark_runs(run_id, device_id, model_id, model_name, mode, execution_mode, inference_backend, acceleration, generation_params_json, datasets_requested_json, status, completion_ratio)
            VALUES ('bm_t1', ?, 'qwen3:1.7b', 'qwen3:1.7b', 'standard', 'native', 'ollama', 'Metal', '{}', '["ifeval"]', 'completed', 1.0)
            """,
            (device.device_id,),
        )
        conn.execute(
            """
            INSERT INTO benchmark_results(result_id, run_id, dataset_id, dataset_version, domain, mode, metric_name, raw_score, normalized_score, stderr, questions_total, questions_completed, created_at)
            VALUES ('res_t1', 'bm_t1', 'ifeval', '1.0.0', 'instruction', 'standard', 'strict_prompt_acc', 0.72, 72.0, 2.1, 60, 60, '2026-12-22')
            """
        )
        conn.execute(
            """
            INSERT INTO performance_runs(perf_run_id, device_id, model_id, model_name, execution_mode, inference_backend, acceleration, context_length, prompt_text, prompt_tokens_target, output_tokens_target, generation_params_json, warmup_iterations, test_iterations, status, ttft_median_ms, output_tps_median, peak_ollama_memory_bytes, thermal_pressure_max, tps_degradation_pct, thermal_throttle_detected)
            VALUES ('pf_t1', ?, 'qwen3:1.7b', 'qwen3:1.7b', 'controlled', 'ollama', 'Metal', 4096, 'test', 128, 256, '{}', 1, 3, 'completed', 195.0, 64.2, 2100000000, 'nominal', 1.1, 0)
            """,
            (device.device_id,),
        )

    summary = recompute_model_scores_and_report("qwen3:1.7b")
    report_id = summary["report_id"]

    # Quality scenario (0.85 MQS + 0.15 LPS) vs Speed scenario (0.40 MQS + 0.60 LPS)
    suit_q = compute_scenario_suitability(summary["mqs"], summary["lps"], "quality", profile)["suitability_score"]
    suit_s = compute_scenario_suitability(summary["mqs"], summary["lps"], "speed", profile)["suitability_score"]
    assert suit_s > suit_q  # Because LPS (~90) > MQS (72)

    client = app.test_client()
    r_html = client.get(f"/api/v1/reports/{report_id}/export?format=html")
    assert r_html.status_code == 200
    assert "Atropine 1.0 Report" in r_html.get_data(as_text=True)

    r_pdf = client.get(f"/api/v1/reports/{report_id}/export?format=pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.data.startswith(b"%PDF-")
