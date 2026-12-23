"""Atropine 1.0 Flask Application Factory (Spec §2.2 & §10)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional
from flask import Flask, send_from_directory
from flask_cors import CORS

from backend.core.config import PROJECT_ROOT, get_config
from backend.core.envelope import api_error
from backend.storage.database import get_db


def create_app(start_background_services: bool = True) -> Flask:
    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    app = Flask(__name__, static_folder=str(dist_dir), static_url_path="")

    # Strictly allow local workstation origins only (Spec §10.2)
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": [
                    "http://127.0.0.1:5173",
                    "http://localhost:5173",
                    "http://127.0.0.1:5178",
                    "http://localhost:5178",
                ]
            }
        },
    )

    # Ensure database & migrations are initialized
    get_db()

    # Register API v1 Blueprints (gracefully registering modules as each phase lands)
    from backend.api.system import system_bp
    app.register_blueprint(system_bp)

    for module_name, bp_name in [
        ("backend.api.hardware", "hardware_bp"),
        ("backend.api.models", "models_bp"),
        ("backend.api.benchmarks", "benchmarks_bp"),
        ("backend.api.performance", "performance_bp"),
        ("backend.api.leaderboard", "leaderboard_bp"),
        ("backend.api.reports", "reports_bp"),
    ]:
        try:
            mod = __import__(module_name, fromlist=[bp_name])
            app.register_blueprint(getattr(mod, bp_name))
        except ImportError:
            pass

    if start_background_services:
        try:
            from backend.hardware.monitor import get_hardware_monitor
            if get_config().get("hardware_monitor", "enabled", True):
                get_hardware_monitor().start()
        except ImportError:
            pass

    @app.errorhandler(404)
    def handle_not_found(err):
        from flask import request
        if request.path.startswith("/api/"):
            return api_error("NOT_FOUND", f"API endpoint not found: {request.path}", status_code=404)
        index_file = dist_dir / "index.html"
        if index_file.exists():
            return send_from_directory(str(dist_dir), "index.html")
        return (
            "Atropine 1.0 Backend is running on 127.0.0.1. Frontend dist not built yet (run `npm run build` in frontend/).",
            200,
        )

    @app.route("/", methods=["GET"])
    def serve_root():
        index_file = dist_dir / "index.html"
        if index_file.exists():
            return send_from_directory(str(dist_dir), "index.html")
        return (
            "Atropine 1.0 Backend is running on 127.0.0.1. Frontend dist not built yet.",
            200,
        )

    return app


def main(host: Optional[str] = None, port: Optional[int] = None) -> None:
    cfg = get_config()
    bind_host = host or str(cfg.get("server", "host", "127.0.0.1"))
    bind_port = int(port or cfg.get("server", "port", 5178))
    app = create_app(start_background_services=True)
    print("=" * 64)
    print("  ATROPINE 1.0 — Local AI Benchmarking & Hardware Workstation")
    print(f"  Listening strictly on: http://{bind_host}:{bind_port}")
    print(f"  User Data Directory  : {cfg.data_dir}")
    print("=" * 64)
    app.run(host=bind_host, port=bind_port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
