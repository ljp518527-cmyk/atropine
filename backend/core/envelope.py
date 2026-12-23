"""Unified /api/v1 JSON response envelope."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
import uuid
from flask import jsonify, request
from backend.core.config import get_config


def current_mode() -> str:
    header_mode = request.headers.get("X-Atropine-Mode", "").strip().lower() if request else ""
    if header_mode in ("demo", "live"):
        return header_mode
    return "demo" if get_config().demo_mode else "live"


def api_success(data: Any = None, mode: Optional[str] = None, status_code: int = 200):
    payload = {
        "success": True,
        "request_id": f"req_{uuid.uuid4().hex[:12]}",
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(),
        "mode": mode or current_mode(),
        "data": data if data is not None else {},
        "error": None,
    }
    return jsonify(payload), status_code


def api_error(
    code: str,
    message: str,
    status_code: int = 400,
    recoverable: bool = True,
    remediation: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
):
    payload = {
        "success": False,
        "request_id": f"req_{uuid.uuid4().hex[:12]}",
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(),
        "mode": current_mode(),
        "data": None,
        "error": {
            "code": code,
            "message": message,
            "recoverable": recoverable,
            "remediation": remediation,
            "details": details or {},
        },
    }
    return jsonify(payload), status_code
