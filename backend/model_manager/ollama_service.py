"""Ollama local model discovery, inspection, runtime state (/api/ps), and lifecycle management."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse
import requests

from backend.core.config import get_config
from backend.hardware.monitor import get_hardware_monitor
from backend.hardware.scanner import get_hardware_adapter
from backend.model_manager.compatibility import analyze_model_compatibility, parse_parameter_billions
from backend.storage.database import get_db


class OllamaServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class OllamaModelService:
    """Interfaces with local Ollama HTTP daemon (with proxy bypass for 127.0.0.1)."""

    def __init__(self, host: Optional[str] = None, timeout: Optional[int] = None) -> None:
        cfg = get_config()
        self.host = str(host or cfg.get("ollama", "host", "http://127.0.0.1:11434")).rstrip("/")
        self.timeout = int(timeout or cfg.get("ollama", "timeout_seconds", 300))
        self.session = requests.Session()
        parsed = urlparse(self.host)
        if parsed.hostname in ("127.0.0.1", "localhost", "::1"):
            self.session.trust_env = False

    def is_available(self) -> bool:
        try:
            r = self.session.get(f"{self.host}/api/tags", timeout=2.5)
            return r.status_code == 200
        except Exception:
            return False

    def get_running_models(self) -> Dict[str, Dict[str, Any]]:
        """Query /api/ps to inspect currently loaded models in memory/VRAM."""
        try:
            r = self.session.get(f"{self.host}/api/ps", timeout=3.0)
            if r.status_code != 200:
                return {}
            out: Dict[str, Dict[str, Any]] = {}
            for m in r.json().get("models", []):
                name = m.get("name") or m.get("model")
                if name:
                    out[name] = {
                        "is_loaded": True,
                        "size_in_memory_bytes": int(m.get("size") or 0),
                        "size_vram_bytes": int(m.get("size_vram") or 0),
                        "expires_at": m.get("expires_at"),
                        "context_length_active": m.get("context_length"),
                    }
            return out
        except Exception:
            return {}

    def _fetch_show_details(self, model_name: str) -> Dict[str, Any]:
        try:
            r = self.session.post(
                f"{self.host}/api/show",
                json={"name": model_name},
                timeout=5.0,
            )
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        return {}

    @staticmethod
    def _extract_context_length(show_data: Dict[str, Any]) -> tuple[int, int]:
        """Return (runtime_default_ctx, architecture_max_ctx)."""
        arch_max = 4096
        model_info = show_data.get("model_info") or {}
        for k, v in model_info.items():
            if k.endswith(".context_length") and isinstance(v, (int, float)) and v > 0:
                arch_max = int(v)
                break
        modelfile = str(show_data.get("modelfile") or "")
        m = re.search(r"PARAMETER\s+num_ctx\s+(\d+)", modelfile, re.IGNORECASE)
        if m:
            runtime_ctx = int(m.group(1))
        else:
            runtime_ctx = min(4096, arch_max)
        return runtime_ctx, arch_max

    @staticmethod
    def _extract_exact_param_count(show_data: Dict[str, Any]) -> Optional[float]:
        model_info = show_data.get("model_info") or {}
        val = model_info.get("general.parameter_count")
        if isinstance(val, (int, float)) and val > 0:
            return float(val)
        return None

    def sync_and_list_models(self, include_compatibility: bool = True) -> List[Dict[str, Any]]:
        """Discover all Ollama models, sync metadata to SQLite, and attach runtime & compatibility info."""
        db = get_db()
        device = get_hardware_adapter().get_device_profile()
        avail_mem: Optional[int] = None
        try:
            snap = get_hardware_monitor().latest_snapshot_dict()
            avail_mem = snap.get("memory_breakdown", {}).get("available_bytes")
        except Exception:
            pass

        running_map = self.get_running_models()
        now_iso = datetime.now(timezone.utc).astimezone().isoformat()

        try:
            resp = self.session.get(f"{self.host}/api/tags", timeout=4.0)
            resp.raise_for_status()
            tags_list = resp.json().get("models", [])
        except Exception:
            # Return cached SQLite models marked with ollama_offline
            cached = db.query_all("SELECT * FROM models ORDER BY file_size_bytes DESC")
            for c in cached:
                c["runtime_status"] = {"is_loaded": False, "ollama_online": False}
                if include_compatibility:
                    c["compatibility"] = analyze_model_compatibility(c, device, current_available_memory_bytes=avail_mem)
            return cached

        discovered_ids = set()
        results: List[Dict[str, Any]] = []

        for item in tags_list:
            full_name = str(item.get("name") or "")
            if not full_name:
                continue
            tag_part = full_name.split(":", 1)[1] if ":" in full_name else "latest"
            size_bytes = int(item.get("size") or 0)
            digest = str(item.get("digest") or "")[:16]
            details = item.get("details") or {}

            is_cloud = 1 if (size_bytes == 0 or full_name.endswith("-cloud") or details.get("remote_host")) else 0
            show_data = {} if is_cloud else self._fetch_show_details(full_name)
            show_details = show_data.get("details") or {}

            family = show_details.get("family") or details.get("family") or "unknown"
            param_size = show_details.get("parameter_size") or details.get("parameter_size") or ""
            quant = show_details.get("quantization_level") or details.get("quantization_level") or ("CLOUD" if is_cloud else "Q4_K_M")
            fmt = show_details.get("format") or details.get("format") or ("remote" if is_cloud else "gguf")
            exact_params = self._extract_exact_param_count(show_data)
            if not param_size:
                pb = parse_parameter_billions(None, exact_params, full_name)
                if pb:
                    param_size = f"{pb:g}B"
            if show_data:
                ctx_len, arch_max_ctx = self._extract_context_length(show_data)
            else:
                ctx_len, arch_max_ctx = 4096, 4096

            model_id = full_name
            discovered_ids.add(model_id)

            record = {
                "model_id": model_id,
                "name": full_name,
                "tag": tag_part,
                "digest": digest,
                "source": "ollama",
                "is_cloud_remote": bool(is_cloud),
                "family": family,
                "parameter_size": param_size or "Unknown",
                "parameter_count_est": exact_params,
                "quantization": quant,
                "format": fmt,
                "file_size_bytes": size_bytes,
                "context_length_default": ctx_len,
                "context_length_max": arch_max_ctx,
                "modelfile_raw": show_data.get("modelfile"),
                "template_raw": show_data.get("template"),
                "license_text": show_data.get("license"),
                "modified_at": item.get("modified_at"),
                "is_available": True,
            }

            with db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO models(
                        model_id, name, tag, digest, source, is_cloud_remote, family,
                        parameter_size, parameter_count_est, quantization, format,
                        file_size_bytes, context_length_default, modelfile_raw,
                        template_raw, license_text, is_available, discovered_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    ON CONFLICT(model_id) DO UPDATE SET
                        digest = excluded.digest,
                        is_cloud_remote = excluded.is_cloud_remote,
                        family = excluded.family,
                        parameter_size = excluded.parameter_size,
                        parameter_count_est = COALESCE(excluded.parameter_count_est, models.parameter_count_est),
                        quantization = excluded.quantization,
                        format = excluded.format,
                        file_size_bytes = excluded.file_size_bytes,
                        context_length_default = excluded.context_length_default,
                        modelfile_raw = COALESCE(excluded.modelfile_raw, models.modelfile_raw),
                        template_raw = COALESCE(excluded.template_raw, models.template_raw),
                        license_text = COALESCE(excluded.license_text, models.license_text),
                        is_available = 1,
                        updated_at = excluded.updated_at
                    """,
                    (
                        model_id,
                        full_name,
                        tag_part,
                        digest,
                        "ollama",
                        is_cloud,
                        family,
                        record["parameter_size"],
                        exact_params,
                        quant,
                        fmt,
                        size_bytes,
                        ctx_len,
                        record["modelfile_raw"],
                        record["template_raw"],
                        record["license_text"],
                        now_iso,
                        now_iso,
                    ),
                )

            run_state = running_map.get(full_name, {"is_loaded": False})
            run_state["ollama_online"] = True
            run_state["backend"] = f"Ollama ({device.acceleration_backend})" if not is_cloud else "Ollama Remote Proxy"
            record["runtime_status"] = run_state

            # Latest scores summary on this device
            latest_rec = db.query_one(
                """
                SELECT mqs_score, mqs_is_partial, lps_score, suitability_score, eval_mode, created_at
                FROM recommendations
                WHERE model_id = ? AND device_id = ? AND scenario = 'balanced'
                ORDER BY created_at DESC LIMIT 1
                """,
                (model_id, device.device_id),
            )
            record["latest_scores"] = latest_rec

            if include_compatibility:
                record["compatibility"] = analyze_model_compatibility(
                    record,
                    device,
                    current_available_memory_bytes=avail_mem,
                )

            results.append(record)

        # Sort local models first by file size, remote models at the bottom
        results.sort(key=lambda r: (1 if r["is_cloud_remote"] else 0, -int(r["file_size_bytes"])))
        return results

    def get_model_detail(self, model_id: str) -> Optional[Dict[str, Any]]:
        all_models = self.sync_and_list_models(include_compatibility=True)
        target = next((m for m in all_models if m["model_id"] == model_id or m["name"] == model_id), None)
        if not target:
            return None

        db = get_db()
        device = get_hardware_adapter().get_device_profile()

        bench_history = db.query_all(
            """
            SELECT r.run_id, r.mode, r.execution_mode, r.status, r.started_at, r.finished_at,
                   res.dataset_id, res.dataset_version, res.domain, res.metric_name,
                   res.raw_score, res.normalized_score, res.questions_completed, res.questions_total
            FROM benchmark_runs r
            LEFT JOIN benchmark_results res ON r.run_id = res.run_id
            WHERE r.model_id = ? AND r.device_id = ?
            ORDER BY r.started_at DESC LIMIT 40
            """,
            (target["model_id"], device.device_id),
        )

        perf_history = db.query_all(
            """
            SELECT perf_run_id, execution_mode, context_length, warmup_iterations, test_iterations,
                   status, load_time_ms, ttft_median_ms, output_tps_median, output_tps_std,
                   peak_ollama_memory_bytes, peak_temp_c, avg_power_w, tps_degradation_pct, started_at, finished_at
            FROM performance_runs
            WHERE model_id = ? AND device_id = ?
            ORDER BY started_at DESC LIMIT 20
            """,
            (target["model_id"], device.device_id),
        )

        score_history = db.query_all(
            """
            SELECT rec_id, scoring_version, scenario, eval_mode, mqs_score, mqs_is_partial,
                   lps_score, suitability_score, created_at
            FROM recommendations
            WHERE model_id = ? AND device_id = ?
            ORDER BY created_at DESC LIMIT 20
            """,
            (target["model_id"], device.device_id),
        )

        target["benchmark_history"] = bench_history
        target["performance_history"] = perf_history
        target["score_history"] = score_history
        return target

    def warmup_or_unload(self, model_name: str, action: str = "load") -> Dict[str, Any]:
        """Load model into memory (keep_alive='10m') or unload immediately (keep_alive=0)."""
        keep_alive: Any = "10m" if action == "load" else 0
        try:
            r = self.session.post(
                f"{self.host}/api/generate",
                json={"model": model_name, "prompt": "", "keep_alive": keep_alive},
                timeout=60.0,
            )
            r.raise_for_status()
            return {"model": model_name, "action": action, "status": "ok"}
        except Exception as exc:
            raise OllamaServiceError("MODEL_RUNTIME_ERROR", f"Failed to {action} model {model_name}: {exc}", 500)

    def delete_model(self, model_name: str, confirm_name: str) -> Dict[str, Any]:
        """Delete a model from Ollama ONLY after strict secondary confirmation check (Spec §4.2 & §10.2)."""
        if not confirm_name or confirm_name.strip() != model_name.strip():
            raise OllamaServiceError(
                "CONFIRMATION_REQUIRED",
                f"Secondary confirmation failed: confirm_name must exactly match '{model_name}'.",
                status_code=400,
            )
        try:
            r = self.session.delete(
                f"{self.host}/api/delete",
                json={"name": model_name},
                timeout=15.0,
            )
            if r.status_code == 404:
                raise OllamaServiceError("MODEL_NOT_FOUND", f"Model not found: {model_name}", 404)
            r.raise_for_status()
        except OllamaServiceError:
            raise
        except Exception as exc:
            raise OllamaServiceError("DELETE_FAILED", f"Failed to delete {model_name}: {exc}", 500)

        db = get_db()
        with db.transaction() as conn:
            conn.execute("UPDATE models SET is_available = 0 WHERE model_id = ?", (model_name,))
        return {"deleted": model_name}

    def pull_model_stream(
        self,
        model_name: str,
        on_progress: Optional[Callable[[str, int, int], None]] = None,
        should_continue: Optional[Callable[[], bool]] = None,
    ) -> None:
        with self.session.post(
            f"{self.host}/api/pull",
            json={"name": model_name, "stream": True},
            stream=True,
            timeout=self.timeout,
        ) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines():
                if should_continue and not should_continue():
                    return
                if not raw_line:
                    continue
                chunk = json.loads(raw_line.decode("utf-8"))
                if chunk.get("error"):
                    raise RuntimeError(str(chunk["error"]))
                status_txt = str(chunk.get("status") or "pulling")
                completed = int(chunk.get("completed") or 0)
                total = int(chunk.get("total") or 0)
                if on_progress:
                    on_progress(status_txt, completed, total)
