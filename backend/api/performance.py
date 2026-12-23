"""Standardized Inference Performance REST API Blueprint (/api/v1/performance/*)."""
from __future__ import annotations

from flask import Blueprint, request

from backend.core.envelope import api_error, api_success, current_mode
from backend.core.task_manager import task_manager
from backend.evaluation.performance_runner import StandardizedPerformanceService
from backend.hardware.monitor import get_hardware_monitor
from backend.storage.database import get_db

performance_bp = Blueprint("performance_api", __name__, url_prefix="/api/v1/performance")


@performance_bp.route("/runs", methods=["POST"])
def create_performance_run():
    if current_mode() == "demo":
        return api_error("DEMO_MODE_READONLY", "Demo Mode 下禁止启动写入正式数据库的压测任务", status_code=400)

    body = request.get_json(silent=True) or {}
    model_name = str(body.get("model_name") or "").strip()
    if not model_name:
        return api_error("MISSING_MODEL", "model_name is required")

    task = StandardizedPerformanceService().start_performance_test(
        model_name=model_name,
        execution_mode=str(body.get("execution_mode") or "native"),
        prompt_preset=str(body.get("prompt_preset") or "medium_512"),
        custom_prompt=body.get("custom_prompt"),
        context_length=int(body.get("context_length") or 4096),
        output_tokens_target=int(body.get("output_tokens_target") or 256),
        warmup_iterations=int(body.get("warmup_iterations") or 1),
        test_iterations=int(body.get("test_iterations") or 3),
        measure_cold_load=bool(body.get("measure_cold_load", True)),
    )
    return api_success(task, status_code=202)


@performance_bp.route("/runs", methods=["GET"])
def list_performance_runs():
    db = get_db()
    rows = db.query_all(
        """
        SELECT p.*, d.display_name AS device_name
        FROM performance_runs p
        LEFT JOIN devices d ON p.device_id = d.device_id
        ORDER BY COALESCE(p.started_at, p.finished_at) DESC, p.rowid DESC
        LIMIT 50
        """
    )
    for r in rows:
        live = task_manager.get(r["perf_run_id"])
        if live:
            r["live_task"] = live.to_dict()
    return api_success({"count": len(rows), "runs": rows})


@performance_bp.route("/runs/<perf_run_id>", methods=["GET"])
def get_performance_run_detail(perf_run_id: str):
    db = get_db()
    row = db.query_one("SELECT * FROM performance_runs WHERE perf_run_id = ?", (perf_run_id,))
    if not row:
        return api_error("NOT_FOUND", f"Performance run not found: {perf_run_id}", status_code=404)
    row["samples"] = db.query_all(
        "SELECT * FROM performance_samples WHERE perf_run_id = ? ORDER BY iteration_index ASC",
        (perf_run_id,),
    )
    row["sensor_history"] = get_hardware_monitor().query_history(task_run_id=perf_run_id, max_points=600)
    return api_success(row)
