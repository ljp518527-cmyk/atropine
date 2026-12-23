"""Models REST API Blueprint (/api/v1/models/*)."""
from __future__ import annotations

from urllib.parse import unquote
import uuid
from flask import Blueprint, request

from backend.core.envelope import api_error, api_success, current_mode
from backend.core.task_manager import task_manager
from backend.hardware.scanner import get_hardware_adapter
from backend.model_manager.compatibility import analyze_model_compatibility
from backend.model_manager.ollama_service import OllamaModelService, OllamaServiceError

models_bp = Blueprint("models_api", __name__, url_prefix="/api/v1/models")


def _demo_models():
    return [
        {
            "model_id": "demo-qwen2.5:7b-q4_K_M",
            "name": "qwen2.5:7b (DEMO)",
            "tag": "7b",
            "digest": "demo001a2b3c",
            "source": "demo",
            "is_cloud_remote": False,
            "family": "qwen2",
            "parameter_size": "7.6B",
            "parameter_count_est": 7_615_616_512,
            "quantization": "Q4_K_M",
            "format": "gguf",
            "file_size_bytes": 4_683_074_560,
            "context_length_default": 32768,
            "runtime_status": {"is_loaded": True, "ollama_online": True, "backend": "Ollama (Metal DEMO)", "size_in_memory_bytes": 5_912_000_000},
            "compatibility": {
                "status": "optimal",
                "can_run_locally": True,
                "context_length_evaluated": 8192,
                "summary": "[DEMO] 可全量装入 Metal 工作集，具备充足余量。",
                "warnings": [],
                "theoretical_estimate": {
                    "is_theoretical": True,
                    "parameters_billions": 7.62,
                    "quantization_assumed": "Q4_K_M",
                    "weights_bytes": 4_683_074_560,
                    "kv_cache_bytes": 681_574_400,
                    "runtime_overhead_bytes": 629_145_600,
                    "total_estimated_bytes": 5_993_794_560,
                    "hardware_acceleration_ceiling_bytes": 19_069_665_280,
                    "hardware_ceiling_label": "Apple Metal Recommended Max Working Set",
                    "utilization_of_ceiling_pct": 31.4,
                },
                "observed_telemetry": {
                    "has_observed_data": True,
                    "peak_ollama_process_bytes": 5_912_000_000,
                    "median_output_tps": 44.8,
                    "median_ttft_ms": 215.0,
                },
            },
        }
    ]


@models_bp.route("", methods=["GET"])
def list_models():
    mode = current_mode()
    if mode == "demo":
        models = _demo_models()
        return api_success({"ollama_online": True, "count": len(models), "models": models}, mode="demo")

    svc = OllamaModelService()
    online = svc.is_available()
    models = svc.sync_and_list_models(include_compatibility=True)
    return api_success(
        {
            "ollama_online": online,
            "count": len(models),
            "local_count": sum(1 for m in models if not m.get("is_cloud_remote")),
            "models": models,
        },
        mode="live",
    )


@models_bp.route("/detail", methods=["GET"])
def get_model_detail_query():
    model_id = (request.args.get("model_id") or "").strip()
    if not model_id:
        return api_error("MISSING_MODEL_ID", "Query parameter 'model_id' is required")
    if current_mode() == "demo":
        return api_success(_demo_models()[0], mode="demo")
    svc = OllamaModelService()
    detail = svc.get_model_detail(unquote(model_id))
    if not detail:
        return api_error("MODEL_NOT_FOUND", f"Model not found: {model_id}", status_code=404)
    return api_success(detail)


@models_bp.route("/compatibility", methods=["POST"])
def evaluate_compatibility():
    body = request.get_json(silent=True) or {}
    model_id = str(body.get("model_id") or "").strip()
    ctx_len = int(body.get("context_length") or 4096)
    if not model_id:
        return api_error("MISSING_MODEL_ID", "model_id is required")

    svc = OllamaModelService()
    models = svc.sync_and_list_models(include_compatibility=False)
    target = next((m for m in models if m["model_id"] == model_id or m["name"] == model_id), None)
    if not target:
        return api_error("MODEL_NOT_FOUND", f"Model not found: {model_id}", status_code=404)

    device = get_hardware_adapter().get_device_profile()
    analysis = analyze_model_compatibility(target, device, context_length=ctx_len)
    return api_success(analysis)


@models_bp.route("/runtime", methods=["POST"])
def control_model_runtime():
    body = request.get_json(silent=True) or {}
    model_name = str(body.get("model_id") or body.get("model_name") or "").strip()
    action = str(body.get("action") or "load").strip().lower()
    if not model_name or action not in ("load", "unload"):
        return api_error("INVALID_PARAMS", "Provide model_id and action ('load' | 'unload')")
    try:
        res = OllamaModelService().warmup_or_unload(model_name, action=action)
        return api_success(res)
    except OllamaServiceError as exc:
        return api_error(exc.code, exc.message, status_code=exc.status_code)


@models_bp.route("/pull", methods=["POST"])
def pull_model():
    body = request.get_json(silent=True) or {}
    model_name = str(body.get("model_name") or "").strip()
    if not model_name:
        return api_error("MISSING_MODEL_NAME", "model_name is required (e.g. 'qwen3:1.7b')")

    task_id = f"pull_{uuid.uuid4().hex[:10]}"
    svc = OllamaModelService()

    def _worker(ctx):
        def _on_prog(status_txt: str, completed: int, total: int):
            ctx.current_step_label = status_txt
            if total > 0:
                ctx.total_steps = 100
                ctx.completed_steps = int(completed / total * 100)
            task_manager.broadcast(ctx)

        svc.pull_model_stream(
            model_name=model_name,
            on_progress=_on_prog,
            should_continue=ctx.check_control_point,
        )
        ctx.completed_steps = ctx.total_steps
        svc.sync_and_list_models(include_compatibility=False)

    ctx = task_manager.submit(
        task_id=task_id,
        task_type="model_pull",
        title=f"Pull Model {model_name}",
        model_name=model_name,
        total_steps=100,
        fn=_worker,
    )
    return api_success(ctx.to_dict(), status_code=202)


@models_bp.route("/delete", methods=["POST", "DELETE"])
def delete_model():
    body = request.get_json(silent=True) or {}
    model_name = str(body.get("model_id") or body.get("model_name") or "").strip()
    confirm_name = str(body.get("confirm_name") or "").strip()
    if not model_name:
        return api_error("MISSING_MODEL_ID", "model_id is required")
    try:
        res = OllamaModelService().delete_model(model_name=model_name, confirm_name=confirm_name)
        return api_success(res)
    except OllamaServiceError as exc:
        return api_error(exc.code, exc.message, status_code=exc.status_code)
