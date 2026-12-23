"""Phase 4 automated verification tests: Official Benchmark download, SHA256, Gated license check, Verifiers, and Real Ollama E2E run."""
from __future__ import annotations

from pathlib import Path
import time
import pytest

from backend.app import create_app
from backend.benchmark.dataset_manager import DatasetManager
from backend.benchmark.verifiers import (
    verify_ifeval_item,
    verify_livecodebench_item,
    verify_math_item,
    verify_mcq_item,
)
from backend.core.config import reset_config_for_tests
from backend.hardware.scanner import reset_hardware_adapter
from backend.model_manager.ollama_service import OllamaModelService
from backend.storage.database import reset_db_for_tests


@pytest.fixture()
def bm_env(tmp_path: Path):
    cfg = reset_config_for_tests(data_dir=tmp_path / "atropine_bm_test")
    db = reset_db_for_tests(db_path=cfg.db_path)
    reset_hardware_adapter()
    app = create_app(start_background_services=False)
    app.config["TESTING"] = True
    yield app, db, cfg
    reset_hardware_adapter()


def test_official_verifiers_and_isolated_code_sandbox():
    # 1. Official IFEval verifier (via lm_eval registry or rule fallback)
    item_if = {
        "prompt": "Write a short sentence without any commas.",
        "instruction_id_list": ["punctuation:no_comma", "change_case:english_lowercase"],
        "kwargs": [{}, {}],
    }
    ok_grade = verify_ifeval_item(item_if, "<think>Let me avoid commas and uppercase!</think>\nthis sentence has zero commas and all lowercase letters.")
    assert ok_grade["is_correct"] is True
    assert ok_grade["score"] == 1.0

    fail_grade = verify_ifeval_item(item_if, "Hello, world!")
    assert fail_grade["is_correct"] is False

    # 2. MMLU-Pro 10-option choice extractor
    mcq_item = {"question": "Test", "options": [str(i) for i in range(10)], "answer": "H"}
    assert verify_mcq_item(mcq_item, "Step 1... Therefore, The final answer is (H).")["is_correct"] is True
    assert verify_mcq_item(mcq_item, "The final answer is (B).")["is_correct"] is False

    # 3. MATH-500 LaTeX \boxed{} equivalence
    math_item = {"problem": "What is 1/2 + 1/4?", "answer": "\\frac{3}{4}"}
    assert verify_math_item(math_item, "Computing... \\boxed{0.75}")["is_correct"] is True
    assert verify_math_item(math_item, "\\boxed{\\dfrac{3}{4}}")["is_correct"] is True

    # 4. LiveCodeBench isolated Python subprocess sandbox (Pass@1)
    lcb_item = {
        "question_content": "Read two ints and print sum",
        "starter_code": "",
        "public_test_cases": [
            {"input": "3 5\n", "output": "8\n"},
            {"input": "-2 10\n", "output": "8\n"},
        ],
    }
    code_resp = "```python\nimport sys\na, b = map(int, sys.stdin.read().split())\nprint(a + b)\n```"
    lcb_res = verify_livecodebench_item(lcb_item, code_resp)
    assert lcb_res["is_correct"] is True
    assert lcb_res["passed_tests"] == 2


def test_gated_license_check_on_gpqa_without_token(bm_env, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    mgr = DatasetManager()
    with pytest.raises(PermissionError):
        mgr.ensure_dataset_downloaded("gpqa_diamond")


def test_real_ifeval_download_sha256_and_live_ollama_benchmark(bm_env):
    app, db, _ = bm_env
    mgr = DatasetManager()

    # Download real Google IFEval (541 official prompts) from HuggingFace Hub
    path = mgr.ensure_dataset_downloaded("ifeval")
    assert path.exists()
    items, info = mgr.load_subset_items("ifeval", mode="quick", custom_limit=2)
    assert info["dataset_total_items"] == 541
    assert len(items) == 2
    assert info["sha256"] and len(info["sha256"]) == 64

    # Run real end-to-end benchmark on fastest local Ollama model if daemon is online
    svc = OllamaModelService()
    if not svc.is_available():
        pytest.skip("Ollama offline")

    local_models = [m for m in svc.sync_and_list_models(include_compatibility=False) if not m["is_cloud_remote"]]
    if not local_models:
        pytest.skip("No local models")
    fastest = sorted(local_models, key=lambda m: m["file_size_bytes"])[0]["name"]

    client = app.test_client()
    start_res = client.post(
        "/api/v1/benchmarks/runs",
        json={
            "model_names": [fastest],
            "dataset_ids": ["ifeval"],
            "mode": "quick",
            "custom_limit": 2,
            "generation_params": {"num_predict": 256, "temperature": 0.0},
        },
    )
    assert start_res.status_code == 202
    run_id = start_res.get_json()["data"]["runs"][0]["task_id"]

    # Wait for background task completion
    deadline = time.time() + 90
    detail = None
    while time.time() < deadline:
        r = client.get(f"/api/v1/benchmarks/runs/{run_id}")
        detail = r.get_json()["data"]
        if detail["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.5)

    assert detail is not None
    assert detail["status"] == "completed", f"Benchmark failed: {detail.get('error_message')}"
    assert len(detail["results"]) == 1
    assert detail["results"][0]["questions_completed"] == 2
    assert detail["results"][0]["avg_tps"] > 0
    assert detail["telemetry_summary"]["peak_memory_bytes"] > 0
