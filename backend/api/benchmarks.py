"""Benchmarks & Datasets REST + SSE API Blueprint (/api/v1/datasets/*, /api/v1/benchmarks/*, /api/v1/stream/tasks*)."""
from __future__ import annotations

import json
from pathlib import Path
from flask import Blueprint, request

from backend.benchmark.dataset_manager import DatasetManager
from backend.benchmark.runner import BenchmarkExecutionService
from backend.core.envelope import api_error, api_success, current_mode
from backend.core.sse_broker import sse_broker
from backend.core.task_manager import task_manager
from backend.hardware.monitor import get_hardware_monitor
from backend.storage.database import get_db

benchmarks_bp = Blueprint("benchmarks_api", __name__)


@benchmarks_bp.route("/api/v1/datasets", methods=["GET"])
def list_datasets():
    ds_list = DatasetManager().list_datasets()
    return api_success({"count": len(ds_list), "datasets": ds_list})


@benchmarks_bp.route("/api/v1/datasets/download", methods=["POST"])
def download_dataset():
    body = request.get_json(silent=True) or {}
    ds_id = str(body.get("dataset_id") or "").strip()
    if not ds_id:
        return api_error("MISSING_DATASET_ID", "dataset_id is required")
    try:
        mgr = DatasetManager()
        path = mgr.ensure_dataset_downloaded(ds_id)
        updated = next((d for d in mgr.list_datasets() if d["dataset_id"] == ds_id), None)
        return api_success({"dataset_id": ds_id, "local_path": str(path), "dataset": updated})
    except PermissionError as exc:
        return api_error("LICENSE_GATED", str(exc), status_code=403, remediation="配置 HF_TOKEN 或使用本地导入")
    except Exception as exc:
        return api_error("DOWNLOAD_FAILED", str(exc), status_code=500)


@benchmarks_bp.route("/api/v1/datasets/import", methods=["POST"])
def import_custom_dataset():
    body = request.get_json(silent=True) or {}
    ds_id = str(body.get("dataset_id") or "").strip()
    name = str(body.get("name") or ds_id).strip()
    domain = str(body.get("domain") or "knowledge").strip()
    items = body.get("items") or []
    if not ds_id or not isinstance(items, list) or not items:
        return api_error("INVALID_DATASET", "Provide dataset_id, name, domain, and non-empty items array")
    res = DatasetManager().import_custom_dataset(ds_id, name, domain, items)
    return api_success(res, status_code=201)


@benchmarks_bp.route("/api/v1/benchmarks/estimate", methods=["POST"])
def estimate_benchmark():
    body = request.get_json(silent=True) or {}
    models = body.get("model_names") or ([body["model_name"]] if body.get("model_name") else [])
    datasets = body.get("dataset_ids") or ["ifeval"]
    mode = str(body.get("mode") or "quick")
    limit = body.get("custom_limit")
    est = BenchmarkExecutionService().estimate_run(models, datasets, mode=mode, custom_limit=limit)
    return api_success(est)


@benchmarks_bp.route("/api/v1/benchmarks/runs", methods=["POST"])
def start_benchmark_runs():
    if current_mode() == "demo":
        return api_error(
            "DEMO_MODE_READONLY",
            "Demo Mode 下禁止写入正式评测数据库，请先退出 Demo Mode 执行真实模型评测。",
            status_code=400,
        )
    body = request.get_json(silent=True) or {}
    models = body.get("model_names") or ([body["model_name"]] if body.get("model_name") else [])
    datasets = body.get("dataset_ids") or []
    mode = str(body.get("mode") or "quick").lower()
    exec_mode = str(body.get("execution_mode") or "native").lower()
    gen_params = body.get("generation_params") or {}
    custom_limit = body.get("custom_limit")

    if not models or not datasets:
        return api_error("MISSING_PARAMS", "Select at least one model and one dataset")

    runs = BenchmarkExecutionService().start_benchmark_batch(
        model_names=models,
        dataset_ids=datasets,
        mode=mode,
        execution_mode=exec_mode,
        generation_params=gen_params,
        custom_limit=int(custom_limit) if custom_limit else None,
    )
    return api_success({"runs": runs}, status_code=202)


@benchmarks_bp.route("/api/v1/benchmarks/runs", methods=["GET"])
def list_benchmark_runs():
    db = get_db()
    rows = db.query_all(
        """
        SELECT r.*, d.display_name AS device_name
        FROM benchmark_runs r
        LEFT JOIN devices d ON r.device_id = d.device_id
        ORDER BY COALESCE(r.started_at, r.finished_at) DESC, r.rowid DESC
        LIMIT 50
        """
    )
    for r in rows:
        r["results"] = db.query_all(
            "SELECT * FROM benchmark_results WHERE run_id = ? ORDER BY domain, dataset_id",
            (r["run_id"],),
        )
        live = task_manager.get(r["run_id"])
        if live:
            r["live_task"] = live.to_dict()
    return api_success({"count": len(rows), "runs": rows, "active_tasks": task_manager.list_tasks(15)})


@benchmarks_bp.route("/api/v1/benchmarks/runs/<run_id>", methods=["GET"])
def get_benchmark_run_detail(run_id: str):
    db = get_db()
    run_row = db.query_one("SELECT * FROM benchmark_runs WHERE run_id = ?", (run_id,))
    if not run_row:
        return api_error("RUN_NOT_FOUND", f"Benchmark run not found: {run_id}", status_code=404)

    results = db.query_all("SELECT * FROM benchmark_results WHERE run_id = ?", (run_id,))
    # Attach sample item previews from raw JSONL artifacts for full auditability
    for res in results:
        art = res.get("raw_artifacts_path")
        samples = []
        if art and Path(art).exists():
            with open(art, "r", encoding="utf-8") as fh:
                for idx_l, raw_l in enumerate(fh):
                    if idx_l >= 20:
                        break
                    if raw_l.strip():
                        samples.append(json.loads(raw_l))
        res["sample_items"] = samples

    run_row["results"] = results
    run_row["telemetry_summary"] = get_hardware_monitor().summarize_task_telemetry(run_id)
    live = task_manager.get(run_id)
    run_row["live_task"] = live.to_dict() if live else None
    return api_success(run_row)


@benchmarks_bp.route("/api/v1/benchmarks/runs/<run_id>/<action>", methods=["POST"])
def control_benchmark_run(run_id: str, action: str):
    if action not in ("pause", "resume", "cancel"):
        return api_error("INVALID_ACTION", "Supported actions: pause, resume, cancel")
    ctx = task_manager.control(run_id, action)
    if not ctx:
        return api_error("TASK_NOT_ACTIVE", f"Active task not found: {run_id}", status_code=404)
    return api_success(ctx.to_dict())


@benchmarks_bp.route("/api/v1/stream/tasks", methods=["GET"])
def stream_all_tasks():
    active = task_manager.active_task()
    init = ("task_update", active) if active else None
    return sse_broker.stream_response("tasks", initial_event=init)


@benchmarks_bp.route("/api/v1/stream/tasks/<run_id>", methods=["GET"])
def stream_single_task(run_id: str):
    ctx = task_manager.get(run_id)
    init = ("task_update", ctx.to_dict()) if ctx else None
    return sse_broker.stream_response(f"task:{run_id}", initial_event=init)
