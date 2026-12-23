"""Leaderboard, Scoring Profiles, and Multi-Model Comparison API Blueprint (/api/v1/leaderboard, /api/v1/comparison, /api/v1/scoring)."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import json
from typing import Any, Dict, List
from flask import Blueprint, Response, request

from backend.core.envelope import api_error, api_success, current_mode
from backend.hardware.monitor import get_hardware_monitor
from backend.scoring.engine import load_active_scoring_profile, recompute_model_scores_and_report
from backend.storage.database import get_db

leaderboard_bp = Blueprint("leaderboard_api", __name__)


def _demo_leaderboard_entries(scenario: str) -> List[Dict[str, Any]]:
    return [
        {
            "rank": 1,
            "is_demo": True,
            "model_id": "demo-qwen2.5:7b",
            "model_name": "qwen2.5:7b (DEMO)",
            "parameter_size": "7.6B",
            "quantization": "Q4_K_M",
            "eval_mode": "standard",
            "mqs_score": 76.8,
            "mqs_is_partial": False,
            "mqs_domains_completed": 5,
            "ci_margin": 1.4,
            "lps_score": 82.4,
            "suitability_score": 78.8 if scenario == "balanced" else 80.2,
            "domains": {"knowledge": 74.2, "reasoning": 71.8, "instruction": 82.0, "coding": 76.5, "chinese": 79.5},
            "lps_dimensions": {"ttft_latency": 86.0, "generation_speed": 79.5, "resource_efficiency": 88.0, "thermal_stability": 95.0},
            "tps": 43.6,
            "ttft_ms": 220.0,
            "memory_bytes": 5_912_000_000,
            "hardware": "[DEMO] Apple M4 (24GB Unified · Metal)",
            "device_id": "demo_apple_m4_24g",
            "scoring_version": "1.0.0-DEMO",
        },
        {
            "rank": 2,
            "is_demo": True,
            "model_id": "demo-llama3.1:8b",
            "model_name": "llama3.1:8b (DEMO)",
            "parameter_size": "8.0B",
            "quantization": "Q4_K_M",
            "eval_mode": "standard",
            "mqs_score": 73.4,
            "mqs_is_partial": False,
            "mqs_domains_completed": 5,
            "ci_margin": 1.5,
            "lps_score": 78.1,
            "suitability_score": 75.0,
            "domains": {"knowledge": 75.0, "reasoning": 69.2, "instruction": 81.0, "coding": 72.4, "chinese": 69.4},
            "lps_dimensions": {"ttft_latency": 83.0, "generation_speed": 74.0, "resource_efficiency": 85.0, "thermal_stability": 94.0},
            "tps": 36.2,
            "ttft_ms": 265.0,
            "memory_bytes": 6_180_000_000,
            "hardware": "[DEMO] Apple M4 (24GB Unified · Metal)",
            "device_id": "demo_apple_m4_24g",
            "scoring_version": "1.0.0-DEMO",
        },
        {
            "rank": 3,
            "is_demo": True,
            "model_id": "demo-qwen3:1.7b",
            "model_name": "qwen3:1.7b (DEMO)",
            "parameter_size": "1.7B",
            "quantization": "Q4_K_M",
            "eval_mode": "standard",
            "mqs_score": 61.5,
            "mqs_is_partial": False,
            "mqs_domains_completed": 5,
            "ci_margin": 1.8,
            "lps_score": 94.6,
            "suitability_score": 73.1 if scenario == "balanced" else 81.4,
            "domains": {"knowledge": 58.0, "reasoning": 62.5, "instruction": 68.0, "coding": 56.0, "chinese": 63.0},
            "lps_dimensions": {"ttft_latency": 96.0, "generation_speed": 95.0, "resource_efficiency": 98.0, "thermal_stability": 98.0},
            "tps": 84.5,
            "ttft_ms": 115.0,
            "memory_bytes": 1_890_000_000,
            "hardware": "[DEMO] Apple M4 (24GB Unified · Metal)",
            "device_id": "demo_apple_m4_24g",
            "scoring_version": "1.0.0-DEMO",
        },
    ]


@leaderboard_bp.route("/api/v1/leaderboard", methods=["GET"])
def get_leaderboard():
    mode = current_mode()
    scenario = (request.args.get("scenario") or "balanced").strip().lower()
    eval_mode_filter = (request.args.get("eval_mode") or "all").strip().lower()
    quant_filter = (request.args.get("quantization") or "").strip().lower()
    device_filter = (request.args.get("device_id") or "").strip()
    search = (request.args.get("search") or "").strip().lower()
    sort_by = (request.args.get("sort_by") or "suitability_score").strip()
    export_fmt = (request.args.get("export") or "").strip().lower()

    if mode == "demo":
        entries = _demo_leaderboard_entries(scenario)
        return api_success({"scenario": scenario, "count": len(entries), "entries": entries}, mode="demo")

    db = get_db()
    rows = db.query_all(
        """
        SELECT rec.*, m.parameter_size, m.quantization, m.family, m.file_size_bytes,
               d.display_name AS device_display_name, d.acceleration_backend, d.total_memory_bytes,
               p.output_tps_median, p.ttft_median_ms, p.peak_ollama_memory_bytes, p.peak_memory_bytes,
               p.peak_temp_c, p.avg_power_w, p.tps_degradation_pct
        FROM recommendations rec
        LEFT JOIN models m ON rec.model_id = m.model_id
        LEFT JOIN devices d ON rec.device_id = d.device_id
        LEFT JOIN performance_runs p ON rec.perf_run_id = p.perf_run_id
        WHERE rec.scenario = ?
        ORDER BY COALESCE(rec.suitability_score, rec.mqs_score, rec.lps_score, 0) DESC
        """,
        (scenario,),
    )

    entries: List[Dict[str, Any]] = []
    for r in rows:
        if eval_mode_filter != "all" and r["eval_mode"] != eval_mode_filter:
            continue
        if device_filter and r["device_id"] != device_filter:
            continue
        q_str = str(r.get("quantization") or "")
        if quant_filter and quant_filter != "all" and quant_filter not in q_str.lower():
            continue
        if search and search not in str(r["model_name"]).lower():
            continue

        domains = json.loads(r["domain_scores_json"] or "{}")
        lps_dims = json.loads(r["lps_dimensions_json"] or "{}")
        trace = json.loads(r["trace_json"] or "{}")
        advice = json.loads(r["deployment_advice_json"] or "{}")

        lps_raw = (trace.get("lps_trace") or {}).get("raw_inputs") or {}
        tps = r.get("output_tps_median") or lps_raw.get("output_tps")
        ttft = r.get("ttft_median_ms") or lps_raw.get("ttft_ms")
        mem_b = r.get("peak_ollama_memory_bytes") or lps_raw.get("used_memory_bytes") or r.get("file_size_bytes")
        hw_label = f"{r.get('device_display_name') or r['device_id']} · {r.get('acceleration_backend') or 'Local'}"

        entries.append(
            {
                "rec_id": r["rec_id"],
                "model_id": r["model_id"],
                "model_name": r["model_name"],
                "family": r.get("family"),
                "parameter_size": r.get("parameter_size") or "Unknown",
                "quantization": q_str or "Unknown",
                "eval_mode": r["eval_mode"],
                "mqs_score": r["mqs_score"],
                "mqs_is_partial": bool(r["mqs_is_partial"]),
                "mqs_domains_completed": r["mqs_domains_completed"],
                "mqs_domains_total": r["mqs_domains_total"],
                "ci_margin": r["ci_margin"],
                "lps_score": r["lps_score"],
                "suitability_score": r["suitability_score"],
                "domains": domains,
                "lps_dimensions": lps_dims,
                "tps": tps,
                "ttft_ms": ttft,
                "memory_bytes": mem_b,
                "peak_temp_c": r.get("peak_temp_c"),
                "avg_power_w": r.get("avg_power_w"),
                "tps_degradation_pct": r.get("tps_degradation_pct"),
                "hardware": hw_label,
                "device_id": r["device_id"],
                "scoring_version": r["scoring_version"],
                "deployment_advice": advice,
                "trace": trace,
                "created_at": r["created_at"],
            }
        )

    # Sort formally: complete official MQS entries rank above partial/unscored entries unless sorting by raw TPS/LPS
    def _sort_key(item: Dict[str, Any]):
        if sort_by in ("knowledge", "reasoning", "instruction", "coding", "chinese"):
            v = item["domains"].get(sort_by)
            return (v is not None, float(v or -1))
        val = item.get(sort_by)
        if sort_by == "suitability_score":
            complete_flag = 0 if item["mqs_is_partial"] else 1
            return (val is not None, complete_flag, float(val or -1))
        return (val is not None, float(val or -1))

    entries.sort(key=_sort_key, reverse=True)
    for idx, e in enumerate(entries):
        e["rank"] = idx + 1

    if export_fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([
            "Rank", "Model", "Mode", "Complete_MQS", "Suitability", "MQS", "LPS",
            "Knowledge", "Reasoning", "Instruction", "Coding", "Chinese",
            "TPS", "TTFT_ms", "Memory_MB", "Hardware", "Scoring_Version"
        ])
        for e in entries:
            w.writerow([
                e["rank"], e["model_name"], e["eval_mode"], not e["mqs_is_partial"],
                e["suitability_score"], e["mqs_score"], e["lps_score"],
                e["domains"].get("knowledge"), e["domains"].get("reasoning"),
                e["domains"].get("instruction"), e["domains"].get("coding"), e["domains"].get("chinese"),
                e["tps"], e["ttft_ms"],
                round(e["memory_bytes"] / (1024 ** 2), 1) if e.get("memory_bytes") else "",
                e["hardware"], e["scoring_version"],
            ])
        return Response(
            buf.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=atropine_leaderboard_{scenario}.csv"},
        )

    return api_success({"scenario": scenario, "count": len(entries), "entries": entries}, mode="live")


@leaderboard_bp.route("/api/v1/comparison", methods=["POST"])
def compare_models():
    mode = current_mode()
    body = request.get_json(silent=True) or {}
    model_ids: List[str] = body.get("model_ids") or []
    scenario = str(body.get("scenario") or "balanced")

    if mode == "demo":
        demos = _demo_leaderboard_entries(scenario)
        return api_success({"models": demos[:4]}, mode="demo")

    if len(model_ids) < 2 or len(model_ids) > 4:
        return api_error("INVALID_SELECTION", "Model Comparison requires selecting between 2 and 4 models (Spec §8.9).")

    db = get_db()
    compared: List[Dict[str, Any]] = []
    for mid in model_ids:
        rec = db.query_one(
            """
            SELECT rec.*, m.parameter_size, m.quantization, m.file_size_bytes,
                   d.display_name AS device_name, d.acceleration_backend
            FROM recommendations rec
            LEFT JOIN models m ON rec.model_id = m.model_id
            LEFT JOIN devices d ON rec.device_id = d.device_id
            WHERE rec.model_id = ? AND rec.scenario = ?
            ORDER BY rec.created_at DESC LIMIT 1
            """,
            (mid, scenario),
        )
        perf = db.query_one(
            """
            SELECT * FROM performance_runs
            WHERE model_id = ? AND status = 'completed'
            ORDER BY finished_at DESC LIMIT 1
            """,
            (mid,),
        )
        perf_samples = []
        thermal_curve = []
        if perf:
            perf_samples = db.query_all(
                "SELECT iteration_index, is_warmup, ttft_ms, output_tps, temp_c, power_w, thermal_state FROM performance_samples WHERE perf_run_id = ? ORDER BY iteration_index ASC",
                (perf["perf_run_id"],),
            )
            hist = get_hardware_monitor().query_history(
                sensor_ids=["soc_temperature_avg", "system_total_power"],
                task_run_id=perf["perf_run_id"],
                max_points=120,
            )
            thermal_curve = hist.get("series", [])

        compared.append(
            {
                "model_id": mid,
                "recommendation": {
                    "mqs_score": rec["mqs_score"] if rec else None,
                    "mqs_is_partial": bool(rec["mqs_is_partial"]) if rec else True,
                    "lps_score": rec["lps_score"] if rec else None,
                    "suitability_score": rec["suitability_score"] if rec else None,
                    "eval_mode": rec["eval_mode"] if rec else None,
                    "domains": json.loads(rec["domain_scores_json"]) if rec else {},
                    "lps_dimensions": json.loads(rec["lps_dimensions_json"]) if rec else {},
                    "deployment_advice": json.loads(rec["deployment_advice_json"]) if rec else {},
                    "hardware": f"{rec.get('device_name')} · {rec.get('acceleration_backend')}" if rec else "Local",
                    "parameter_size": rec.get("parameter_size") if rec else None,
                    "quantization": rec.get("quantization") if rec else None,
                },
                "performance": perf,
                "performance_samples": perf_samples,
                "sensor_series": thermal_curve,
            }
        )

    return api_success({"scenario": scenario, "models": compared})


@leaderboard_bp.route("/api/v1/scoring/profiles", methods=["GET"])
def get_scoring_profiles():
    rows = get_db().query_all("SELECT * FROM scoring_profiles ORDER BY created_at DESC")
    for r in rows:
        r["mqs"] = json.loads(r["mqs_config_json"])
        r["lps"] = json.loads(r["lps_config_json"])
        r["scenarios"] = json.loads(r["scenarios_config_json"])
    return api_success({"active": load_active_scoring_profile(), "profiles": rows})


@leaderboard_bp.route("/api/v1/scoring/profiles", methods=["POST"])
def create_custom_scoring_profile():
    """Save a new versioned scoring profile (never overwrites immutable v1.0.0 baseline!)."""
    body = request.get_json(silent=True) or {}
    base = load_active_scoring_profile()
    ver = str(body.get("version") or f"1.0-custom-{datetime.now().strftime('%H%M%S')}")
    pid = f"atropine_scoring_{ver}"
    name = str(body.get("name") or f"Custom Profile ({ver})")
    mqs_cfg = body.get("mqs") or base["mqs"]
    lps_cfg = body.get("lps") or base["lps"]
    sc_cfg = body.get("scenarios") or base["scenarios"]

    db = get_db()
    now_iso = datetime.now(timezone.utc).astimezone().isoformat()
    with db.transaction() as conn:
        conn.execute("UPDATE scoring_profiles SET is_active = 0")
        conn.execute(
            """
            INSERT INTO scoring_profiles(
                profile_id, version, name, mqs_config_json, lps_config_json,
                scenarios_config_json, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                pid,
                ver,
                name,
                json.dumps(mqs_cfg, ensure_ascii=False),
                json.dumps(lps_cfg, ensure_ascii=False),
                json.dumps(sc_cfg, ensure_ascii=False),
                now_iso,
            ),
        )

    # Recompute scores for evaluated models under new profile version
    evaluated = db.query_all("SELECT DISTINCT model_id FROM benchmark_runs WHERE status = 'completed' UNION SELECT DISTINCT model_id FROM performance_runs WHERE status = 'completed'")
    for row in evaluated:
        recompute_model_scores_and_report(model_id=row["model_id"], profile_id=pid)

    return api_success({"profile_id": pid, "version": ver}, status_code=201)


@leaderboard_bp.route("/api/v1/scoring/recompute", methods=["POST"])
def recompute_all():
    db = get_db()
    evaluated = db.query_all("SELECT DISTINCT model_id FROM benchmark_runs WHERE status = 'completed' UNION SELECT DISTINCT model_id FROM performance_runs WHERE status = 'completed'")
    out = []
    for row in evaluated:
        out.append(recompute_model_scores_and_report(model_id=row["model_id"]))
    return api_success({"recomputed_count": len(out), "items": out})
