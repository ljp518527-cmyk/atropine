"""System status, global top-bar telemetry, settings, and Demo Mode endpoints."""
from __future__ import annotations

from typing import Any, Dict
from urllib.parse import urlparse
from flask import Blueprint, request
import requests

from backend.core.config import get_config
from backend.core.envelope import api_error, api_success, current_mode
from backend.core.task_manager import task_manager
from backend.hardware.scanner import get_hardware_adapter
from backend.storage.database import get_db

system_bp = Blueprint("system_api", __name__, url_prefix="/api/v1/system")


def _probe_ollama() -> Dict[str, Any]:
    """Probe local Ollama HTTP API bypassing any environment HTTP_PROXY."""
    cfg = get_config()
    host = str(cfg.get("ollama", "host", "http://127.0.0.1:11434")).rstrip("/")
    sess = requests.Session()
    parsed = urlparse(host)
    if parsed.hostname in ("127.0.0.1", "localhost", "::1"):
        sess.trust_env = False

    try:
        resp = sess.get(f"{host}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            models = resp.json().get("models", [])
            local_count = sum(
                1 for m in models
                if (m.get("size") or 0) > 0 and not str(m.get("name", "")).endswith("-cloud")
            )
            ver = None
            try:
                v_resp = sess.get(f"{host}/api/version", timeout=1.5)
                if v_resp.status_code == 200:
                    ver = v_resp.json().get("version")
            except Exception:
                pass
            return {
                "connected": True,
                "host": host,
                "version": ver,
                "total_models": len(models),
                "local_models": local_count,
            }
    except Exception as exc:
        return {
            "connected": False,
            "host": host,
            "version": None,
            "total_models": 0,
            "local_models": 0,
            "error": str(exc),
        }

    return {
        "connected": False,
        "host": host,
        "version": None,
        "total_models": 0,
        "local_models": 0,
    }


@system_bp.route("/status", methods=["GET"])
def get_system_status():
    mode = current_mode()
    adapter = get_hardware_adapter()
    device = adapter.get_device_profile()
    ollama = _probe_ollama()
    db = get_db()

    bench_count_row = db.query_one("SELECT COUNT(*) AS cnt FROM benchmark_runs WHERE status = 'completed'")
    perf_count_row = db.query_one("SELECT COUNT(*) AS cnt FROM performance_runs WHERE status = 'completed'")
    active_profile = db.query_one("SELECT profile_id, version, name FROM scoring_profiles WHERE is_active = 1 LIMIT 1")

    return api_success(
        {
            "app_version": "1.0.0",
            "mode": mode,
            "device": device.to_dict(),
            "ollama": ollama,
            "collector": adapter.collector_status,
            "active_task": task_manager.active_task(),
            "counts": {
                "completed_benchmarks": int((bench_count_row or {}).get("cnt", 0)),
                "completed_performance_runs": int((perf_count_row or {}).get("cnt", 0)),
            },
            "scoring_profile": active_profile,
        },
        mode=mode,
    )


@system_bp.route("/settings", methods=["GET"])
def get_settings():
    return api_success(get_config().to_dict())


@system_bp.route("/settings", methods=["PUT", "PATCH"])
def update_settings():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return api_error("INVALID_PAYLOAD", "Settings payload must be a JSON object")

    allowed_sections = {"ollama", "hardware_monitor", "benchmark", "scoring", "demo"}
    patch = {k: v for k, v in body.items() if k in allowed_sections}
    updated = get_config().update_user_settings(patch)
    if "demo" in patch and isinstance(patch["demo"], dict) and "enabled_by_default" in patch["demo"]:
        get_config().set_demo_mode(bool(patch["demo"]["enabled_by_default"]))
    return api_success(updated)


@system_bp.route("/demo-mode", methods=["POST"])
def toggle_demo_mode():
    body = request.get_json(silent=True) or {}
    enabled = bool(body.get("enabled", False))
    get_config().set_demo_mode(enabled)
    return api_success({"demo_mode": enabled}, mode="demo" if enabled else "live")
