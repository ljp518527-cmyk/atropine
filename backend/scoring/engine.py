"""Versioned, Traceable Scoring Engine: MQS, LPS, and Scenario Suitability (Spec Chapter 7)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from typing import Any, Dict, List, Optional
import uuid

from backend.hardware.base import DeviceProfile
from backend.hardware.monitor import get_hardware_monitor
from backend.hardware.scanner import get_hardware_adapter
from backend.recommender.advisor import generate_local_deployment_advice
from backend.storage.database import get_db

REQUIRED_MQS_DOMAINS = ("knowledge", "reasoning", "instruction", "coding", "chinese")


def _clamp(val: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, val))


def load_active_scoring_profile(profile_id: Optional[str] = None) -> Dict[str, Any]:
    db = get_db()
    if profile_id:
        row = db.query_one("SELECT * FROM scoring_profiles WHERE profile_id = ?", (profile_id,))
    else:
        row = db.query_one("SELECT * FROM scoring_profiles WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1")
    if not row:
        raise RuntimeError("No active scoring profile found in SQLite.")

    return {
        "profile_id": row["profile_id"],
        "version": row["version"],
        "name": row["name"],
        "mqs": json.loads(row["mqs_config_json"]),
        "lps": json.loads(row["lps_config_json"]),
        "scenarios": json.loads(row["scenarios_config_json"]),
    }


def compute_mqs(
    benchmark_results: List[Dict[str, Any]],
    profile: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute MQS (0-100) enforcing missing-data, version-consistency, and partial-score rules (Spec §7.1 & §7.4)."""
    domains_cfg = profile.get("mqs", {}).get("domains", {})

    # Group results by dataset_id (reject mixing multiple versions of the same dataset!)
    by_dataset: Dict[str, Dict[str, Any]] = {}
    version_conflicts: List[str] = []
    modes_seen = set()

    for r in benchmark_results:
        ds_id = r["dataset_id"]
        ver = str(r.get("dataset_version") or "1.0.0")
        if r.get("mode"):
            modes_seen.add(str(r["mode"]))
        # Custom user datasets never enter formal MQS
        if str(ds_id).startswith("custom_"):
            continue
        if ds_id in by_dataset and by_dataset[ds_id]["dataset_version"] != ver:
            version_conflicts.append(
                f"Dataset {ds_id} has conflicting versions ({by_dataset[ds_id]['dataset_version']} vs {ver})"
            )
            continue
        # Keep the result with highest completed questions or latest timestamp
        if ds_id not in by_dataset or int(r.get("questions_completed", 0)) >= int(by_dataset[ds_id].get("questions_completed", 0)):
            by_dataset[ds_id] = r

    if version_conflicts:
        raise ValueError("Benchmark version conflict prohibited by Spec §7.4: " + "; ".join(version_conflicts))

    domain_scores: Dict[str, Optional[float]] = {}
    domain_stderrs: Dict[str, float] = {}
    domain_traces: Dict[str, Any] = {}

    for dom in REQUIRED_MQS_DOMAINS:
        d_cfg = domains_cfg.get(dom, {"weight": 0.20, "benchmarks": {}})
        bm_weights: Dict[str, float] = dict(d_cfg.get("benchmarks", {}))
        # Allow gsm8k as extended reasoning benchmark ONLY when math_500/gpqa_diamond are absent, explicitly logged
        if dom == "reasoning" and not any(k in by_dataset for k in bm_weights) and "gsm8k" in by_dataset:
            bm_weights = {"gsm8k": 1.0}

        present = [(bm_id, w, by_dataset[bm_id]) for bm_id, w in bm_weights.items() if bm_id in by_dataset]
        if not present:
            # Spec §7.4: NEVER convert missing domain into 0 points! Leave as None.
            domain_scores[dom] = None
            domain_traces[dom] = {"status": "missing", "score": None, "benchmarks": []}
            continue

        w_sum = sum(w for _, w, _ in present)
        dom_val = sum((w / w_sum) * float(row["normalized_score"]) for _, w, row in present)
        dom_var = sum(((w / w_sum) ** 2) * (float(row.get("stderr") or 0.0) ** 2) for _, w, row in present)
        domain_scores[dom] = round(_clamp(dom_val), 2)
        domain_stderrs[dom] = math.sqrt(dom_var)
        domain_traces[dom] = {
            "status": "evaluated",
            "score": domain_scores[dom],
            "benchmarks": [
                {
                    "dataset_id": bm_id,
                    "dataset_version": row.get("dataset_version"),
                    "mode": row.get("mode"),
                    "normalized_score": row["normalized_score"],
                    "questions_completed": row.get("questions_completed"),
                    "questions_total": row.get("questions_total"),
                    "effective_intra_domain_weight": round(w / w_sum, 3),
                }
                for bm_id, w, row in present
            ],
        }

    evaluated_domains = [d for d in REQUIRED_MQS_DOMAINS if domain_scores.get(d) is not None]
    completed_count = len(evaluated_domains)
    is_partial = completed_count < len(REQUIRED_MQS_DOMAINS)

    if completed_count == 0:
        return {
            "mqs_official": None,
            "mqs_display": None,
            "is_partial": True,
            "domains_completed": 0,
            "domains_total": len(REQUIRED_MQS_DOMAINS),
            "ci_margin_95": None,
            "eval_mode": "none",
            "domain_scores": domain_scores,
            "trace": domain_traces,
        }

    # Renormalize strictly over evaluated domains so missing domains are NEVER treated as 0
    eval_weight_sum = sum(float(domains_cfg.get(d, {}).get("weight", 0.20)) for d in evaluated_domains)
    weighted_score = 0.0
    weighted_var = 0.0
    for d in evaluated_domains:
        w = float(domains_cfg.get(d, {}).get("weight", 0.20)) / eval_weight_sum
        weighted_score += w * float(domain_scores[d])
        weighted_var += (w ** 2) * (domain_stderrs.get(d, 0.0) ** 2)

    mqs_val = round(_clamp(weighted_score), 2)
    ci_margin = round(1.96 * math.sqrt(weighted_var), 2) if weighted_var > 0 else None

    if "quick" in modes_seen:
        effective_mode = "quick"
    elif "standard" in modes_seen:
        effective_mode = "standard"
    elif "full" in modes_seen:
        effective_mode = "full"
    else:
        effective_mode = "standard"

    # Spec §7.4 & §5.4: Incomplete domains OR Quick mode cannot claim official full MQS
    if effective_mode == "quick":
        is_partial_or_quick = True
    else:
        is_partial_or_quick = is_partial

    return {
        "mqs_official": None if is_partial_or_quick else mqs_val,
        "mqs_display": mqs_val,  # Shown with explicit PARTIAL / QUICK badge when is_partial_or_quick is True
        "is_partial": is_partial,
        "is_quick_mode": effective_mode == "quick",
        "domains_completed": completed_count,
        "domains_total": len(REQUIRED_MQS_DOMAINS),
        "ci_margin_95": ci_margin,
        "eval_mode": effective_mode,
        "domain_scores": domain_scores,
        "trace": domain_traces,
    }


def _score_ttft_ms(ttft_ms: float, refs: Dict[str, Any]) -> float:
    exc = float(refs.get("ttft_excellent_ms", 150.0))
    acc = float(refs.get("ttft_acceptable_ms", 1200.0))
    poor = float(refs.get("ttft_poor_ms", 5000.0))
    if ttft_ms <= exc:
        return 100.0
    if ttft_ms <= acc:
        ratio = (math.log(ttft_ms) - math.log(exc)) / (math.log(acc) - math.log(exc))
        return round(100.0 - 30.0 * ratio, 2)
    if ttft_ms <= poor:
        ratio = (math.log(ttft_ms) - math.log(acc)) / (math.log(poor) - math.log(acc))
        return round(70.0 - 45.0 * ratio, 2)
    extra = min(1.0, (ttft_ms - poor) / 10000.0)
    return round(max(0.0, 25.0 * (1.0 - extra)), 2)


def _score_tps(tps: float, refs: Dict[str, Any]) -> float:
    min_u = float(refs.get("tps_min_usable", 5.0))
    base = float(refs.get("tps_target_baseline", 25.0))
    exc = float(refs.get("tps_target_excellent", 80.0))
    if tps <= 0:
        return 0.0
    if tps < min_u:
        return round(20.0 * (tps / min_u), 2)
    if tps <= base:
        return round(20.0 + 45.0 * ((tps - min_u) / (base - min_u)), 2)
    if tps <= exc:
        return round(65.0 + 31.0 * ((tps - base) / (exc - base)), 2)
    return round(_clamp(96.0 + 4.0 * min(1.0, (tps - exc) / 40.0)), 2)


def compute_lps(
    perf_row: Optional[Dict[str, Any]],
    device: DeviceProfile,
    profile: Dict[str, Any],
    fallback_bench_metrics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute LPS (0-100) across TTFT (25%), Generation TPS (35%), Resource Efficiency (20%), Thermal Stability (20%)."""
    lps_cfg = profile.get("lps", {})
    dims_w = lps_cfg.get("dimensions", {})
    refs = lps_cfg.get("normalization_refs", {})

    w_ttft = float(dims_w.get("ttft_latency", 0.25))
    w_tps = float(dims_w.get("generation_speed", 0.35))
    w_res = float(dims_w.get("resource_efficiency", 0.20))
    w_therm = float(dims_w.get("thermal_stability", 0.20))

    if not perf_row and not fallback_bench_metrics:
        return {
            "lps_score": None,
            "source": "missing",
            "dimensions": {
                "ttft_latency": None,
                "generation_speed": None,
                "resource_efficiency": None,
                "thermal_stability": None,
            },
            "memory_pressure_ratio": None,
            "trace": {"status": "missing", "reason": "No standardized performance run or telemetry recorded yet."},
        }

    if perf_row:
        ttft_ms = float(perf_row.get("ttft_median_ms") or 1000.0)
        tps = float(perf_row.get("output_tps_median") or 0.0)
        used_mem = perf_row.get("peak_ollama_memory_bytes") or perf_row.get("peak_memory_bytes")
        swap_bytes = int(perf_row.get("swap_used_peak_bytes") or 0)
        thermal_state = str(perf_row.get("thermal_pressure_max") or "nominal").lower()
        degrad_pct = float(perf_row.get("tps_degradation_pct") or 0.0)
        throttled = bool(perf_row.get("thermal_throttle_detected"))
        source_tag = f"performance_run:{perf_row.get('perf_run_id')}"
    else:
        fb = fallback_bench_metrics or {}
        ttft_ms = float(fb.get("avg_ttft_ms") or 1000.0)
        tps = float(fb.get("avg_tps") or 0.0)
        used_mem = fb.get("peak_ollama_memory_bytes") or fb.get("peak_memory_bytes")
        swap_bytes = 0
        thermal_state = "nominal"
        degrad_pct = 0.0
        throttled = False
        source_tag = "benchmark_telemetry_estimate"

    s_ttft = _score_ttft_ms(ttft_ms, refs)
    s_tps = _score_tps(tps, refs)

    # Resource Efficiency (20%): Memory ratio against hardware acceleration ceiling + Swap penalty
    ceiling = int(device.metal_max_working_set_bytes or device.vram_bytes or int(device.total_memory_bytes * 0.75))
    safe_r = float(refs.get("memory_headroom_safe_ratio", 0.65))
    tight_r = float(refs.get("memory_headroom_tight_ratio", 0.88))

    if used_mem and ceiling > 0:
        mem_ratio = float(used_mem) / float(ceiling)
        if mem_ratio <= safe_r:
            s_res = 100.0 - 15.0 * (mem_ratio / safe_r)
        elif mem_ratio <= tight_r:
            s_res = 85.0 - 35.0 * ((mem_ratio - safe_r) / (tight_r - safe_r))
        elif mem_ratio <= 1.15:
            s_res = 50.0 - 35.0 * ((mem_ratio - tight_r) / (1.15 - tight_r))
        else:
            s_res = 10.0
    else:
        mem_ratio = None
        s_res = 75.0

    if swap_bytes > 256 * (1024 ** 2):
        s_res -= min(25.0, (swap_bytes / (1024 ** 3)) * 12.0)
    s_res = round(_clamp(s_res), 2)

    # Thermal Stability (20%, Spec §7.2): Evaluates Thermal Pressure + Sustained TPS Degradation, NOT raw instant temp!
    pressure_penalties = {"nominal": 0.0, "fair": 15.0, "serious": 45.0, "critical": 75.0}
    s_therm = 100.0 - pressure_penalties.get(thermal_state, 0.0)
    exc_deg = float(refs.get("tps_degradation_excellent_pct", 2.0))
    poor_deg = float(refs.get("tps_degradation_poor_pct", 25.0))
    if degrad_pct > exc_deg:
        deg_pen = min(40.0, 40.0 * ((degrad_pct - exc_deg) / max(1.0, poor_deg - exc_deg)))
        s_therm -= deg_pen
    if throttled:
        s_therm -= 10.0
    s_therm = round(_clamp(s_therm), 2)

    w_total = w_ttft + w_tps + w_res + w_therm
    lps_total = round(
        _clamp((w_ttft * s_ttft + w_tps * s_tps + w_res * s_res + w_therm * s_therm) / w_total),
        2,
    )

    return {
        "lps_score": lps_total,
        "source": source_tag,
        "dimensions": {
            "ttft_latency": s_ttft,
            "generation_speed": s_tps,
            "resource_efficiency": s_res,
            "thermal_stability": s_therm,
        },
        "raw_inputs": {
            "ttft_ms": round(ttft_ms, 2),
            "output_tps": round(tps, 2),
            "used_memory_bytes": used_mem,
            "hardware_ceiling_bytes": ceiling,
            "memory_pressure_ratio": round(mem_ratio, 3) if mem_ratio is not None else None,
            "swap_used_bytes": swap_bytes,
            "thermal_pressure": thermal_state,
            "tps_degradation_pct": round(degrad_pct, 2),
            "thermal_throttle_detected": throttled,
        },
    }


def compute_scenario_suitability(
    mqs_res: Dict[str, Any],
    lps_res: Dict[str, Any],
    scenario: str,
    profile: Dict[str, Any],
    model_fit_status: str = "optimal",
) -> Dict[str, Any]:
    """Compute Scenario Suitability = α·MQS + β·LPS (Spec §7.3)."""
    scenarios_cfg = profile.get("scenarios", {})
    sc_cfg = scenarios_cfg.get(scenario) or scenarios_cfg.get("balanced") or {"alpha_mqs": 0.65, "beta_lps": 0.35}
    alpha = float(sc_cfg.get("alpha_mqs", 0.65))
    beta = float(sc_cfg.get("beta_lps", 0.35))

    mqs_val = mqs_res.get("mqs_display")
    lps_val = lps_res.get("lps_score")

    if mqs_val is None or lps_val is None:
        return {
            "scenario": scenario,
            "suitability_score": None,
            "alpha_mqs": alpha,
            "beta_lps": beta,
            "constraint_penalty": 0.0,
            "explanation": "缺少能力评测 (MQS) 或本机运行性能数据 (LPS)，暂不生成合成推荐总分（禁止将缺失维度当 0 分计算）。",
        }

    raw_suit = alpha * float(mqs_val) + beta * float(lps_val)
    penalty = 0.0
    notes: List[str] = []

    if sc_cfg.get("enforce_memory_penalty") or scenario == "low_resource":
        mem_r = (lps_res.get("raw_inputs") or {}).get("memory_pressure_ratio")
        if model_fit_status == "incompatible":
            penalty = 35.0
            notes.append("超出物理内存安全上限，低资源模式降权 -35.0 分")
        elif model_fit_status == "partial_offload" or (mem_r is not None and mem_r > 0.90):
            penalty = 15.0
            notes.append("接近或超出 GPU 加速上限，低资源模式降权 -15.0 分")
        elif model_fit_status == "tight" or (mem_r is not None and mem_r > 0.75):
            penalty = 6.0
            notes.append("内存占用高于 75% 警戒线，低资源模式轻微降权 -6.0 分")

    final_suit = round(_clamp(raw_suit - penalty), 2)
    partial_note = (
        f"（注意：当前 MQS 基于 {mqs_res['domains_completed']}/{mqs_res['domains_total']} 个能力域的部分成绩估算）"
        if mqs_res.get("is_partial")
        else ""
    )
    explanation = (
        f"场景[{sc_cfg.get('label', scenario)}]：{alpha:.2f}×MQS({mqs_val:.1f}) + {beta:.2f}×LPS({lps_val:.1f})"
        + (f" - 硬件约束({penalty:.1f})" if penalty > 0 else "")
        + f" = {final_suit:.1f} {partial_note}".rstrip()
    )

    return {
        "scenario": scenario,
        "suitability_score": final_suit,
        "is_partial_mqs": bool(mqs_res.get("is_partial") or mqs_res.get("is_quick_mode")),
        "alpha_mqs": alpha,
        "beta_lps": beta,
        "constraint_penalty": penalty,
        "notes": notes,
        "explanation": explanation,
    }


def recompute_model_scores_and_report(
    model_id: str,
    benchmark_run_id: Optional[str] = None,
    perf_run_id: Optional[str] = None,
    profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Recompute MQS, LPS, all 4 Scenario Suitabilities, and persist an auditable Report for (model, device)."""
    db = get_db()
    device = get_hardware_adapter().get_device_profile()
    profile = load_active_scoring_profile(profile_id)

    model_row = db.query_one("SELECT * FROM models WHERE model_id = ? OR name = ?", (model_id, model_id)) or {
        "model_id": model_id,
        "name": model_id,
        "quantization": "unknown",
        "file_size_bytes": 0,
    }

    # Determine target evaluation mode (prefer standard/full, else latest run's mode)
    latest_bm_run = None
    if benchmark_run_id:
        latest_bm_run = db.query_one("SELECT * FROM benchmark_runs WHERE run_id = ?", (benchmark_run_id,))
    if not latest_bm_run:
        latest_bm_run = db.query_one(
            """
            SELECT * FROM benchmark_runs
            WHERE model_id = ? AND device_id = ? AND status = 'completed'
            ORDER BY CASE mode WHEN 'full' THEN 3 WHEN 'standard' THEN 2 ELSE 1 END DESC, finished_at DESC
            LIMIT 1
            """,
            (model_id, device.device_id),
        )

    target_mode = latest_bm_run["mode"] if latest_bm_run else "quick"

    # Gather latest completed benchmark_results for this (model, device, mode) without mixing modes!
    bm_results = db.query_all(
        """
        SELECT res.*
        FROM benchmark_results res
        JOIN benchmark_runs r ON res.run_id = r.run_id
        WHERE r.model_id = ? AND r.device_id = ? AND r.status = 'completed' AND res.mode = ?
        ORDER BY res.created_at ASC
        """,
        (model_id, device.device_id, target_mode),
    )

    if perf_run_id:
        perf_row = db.query_one("SELECT * FROM performance_runs WHERE perf_run_id = ?", (perf_run_id,))
    else:
        perf_row = db.query_one(
            """
            SELECT * FROM performance_runs
            WHERE model_id = ? AND device_id = ? AND status = 'completed'
            ORDER BY finished_at DESC LIMIT 1
            """,
            (model_id, device.device_id),
        )

    fallback_metrics = None
    if not perf_row and bm_results:
        tps_vals = [float(x["avg_tps"]) for x in bm_results if x.get("avg_tps")]
        ttft_vals = [float(x["avg_ttft_ms"]) for x in bm_results if x.get("avg_ttft_ms")]
        if tps_vals:
            hw_sum = get_hardware_monitor().summarize_task_telemetry(latest_bm_run["run_id"]) if latest_bm_run else {}
            fallback_metrics = {
                "avg_tps": sum(tps_vals) / len(tps_vals),
                "avg_ttft_ms": sum(ttft_vals) / len(ttft_vals) if ttft_vals else 800.0,
                "peak_ollama_memory_bytes": hw_sum.get("peak_ollama_memory_bytes"),
                "peak_memory_bytes": hw_sum.get("peak_memory_bytes"),
            }

    mqs_res = compute_mqs(bm_results, profile)
    lps_res = compute_lps(perf_row, device, profile, fallback_bench_metrics=fallback_metrics)
    advice = generate_local_deployment_advice(model_row, device, mqs_res, lps_res, perf_row=perf_row)

    now_iso = datetime.now(timezone.utc).astimezone().isoformat()
    scenarios_out: Dict[str, Any] = {}

    with db.transaction() as conn:
        # Remove stale recommendations for same (device, model, profile, eval_mode) before inserting updated rows
        conn.execute(
            """
            DELETE FROM recommendations
            WHERE device_id = ? AND model_id = ? AND scoring_profile_id = ? AND eval_mode = ?
            """,
            (device.device_id, model_id, profile["profile_id"], target_mode),
        )

        for sc_key in ("balanced", "quality", "speed", "low_resource"):
            suit = compute_scenario_suitability(
                mqs_res,
                lps_res,
                scenario=sc_key,
                profile=profile,
                model_fit_status=advice["fit_status"],
            )
            scenarios_out[sc_key] = suit
            rec_id = f"rec_{uuid.uuid4().hex[:12]}"
            trace_payload = {
                "scoring_profile_id": profile["profile_id"],
                "scoring_version": profile["version"],
                "mqs_trace": mqs_res,
                "lps_trace": lps_res,
                "suitability_trace": suit,
            }
            conn.execute(
                """
                INSERT INTO recommendations(
                    rec_id, device_id, scoring_profile_id, scoring_version, scenario,
                    model_id, model_name, eval_mode, benchmark_run_id, perf_run_id,
                    mqs_score, mqs_is_partial, mqs_domains_completed, mqs_domains_total,
                    domain_scores_json, lps_score, lps_dimensions_json, suitability_score,
                    ci_margin, trace_json, deployment_advice_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec_id,
                    device.device_id,
                    profile["profile_id"],
                    profile["version"],
                    sc_key,
                    model_id,
                    model_row.get("name", model_id),
                    target_mode,
                    latest_bm_run["run_id"] if latest_bm_run else None,
                    perf_row["perf_run_id"] if perf_row else None,
                    mqs_res["mqs_display"],
                    1 if (mqs_res["is_partial"] or mqs_res.get("is_quick_mode")) else 0,
                    mqs_res["domains_completed"],
                    mqs_res["domains_total"],
                    json.dumps(mqs_res["domain_scores"], ensure_ascii=False),
                    lps_res["lps_score"],
                    json.dumps(lps_res["dimensions"], ensure_ascii=False),
                    suit["suitability_score"],
                    mqs_res["ci_margin_95"],
                    json.dumps(trace_payload, ensure_ascii=False),
                    json.dumps(advice, ensure_ascii=False),
                    now_iso,
                ),
            )

        # Auto-generate formal evaluation report (Spec §8.10)
        report_id = f"rpt_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        limitations = []
        if target_mode == "quick":
            limitations.append("本次能力评测运行于 Quick Mode（固定精简子集），仅供本地快速摸底，不可等同于官方完整测试集排名。")
        if mqs_res["is_partial"]:
            limitations.append(
                f"当前仅完成 {mqs_res['domains_completed']}/{mqs_res['domains_total']} 个能力领域，MQS 为已测领域归一化部分成绩（未测领域不计 0 分）。"
            )
        if not perf_row:
            limitations.append("尚未执行独立多轮标准化推理压测，LPS 由能力评测期间的流式遥测近似估算。")
        limitations.append(f"所有运行速度与功耗数据绑定于当前硬件 ({device.display_name}, {device.acceleration_backend} 后端)，不同推理后端结果不可直接归因于硬件差异。")

        integrity = {
            "has_real_hardware_profile": True,
            "has_standardized_perf_run": perf_row is not None,
            "benchmark_datasets_count": len(bm_results),
            "mqs_domains_completed": mqs_res["domains_completed"],
            "mqs_is_official_complete": not (mqs_res["is_partial"] or target_mode == "quick"),
            "scoring_profile_version": profile["version"],
        }

        report_payload = {
            "report_id": report_id,
            "generated_at": now_iso,
            "model": {
                "model_id": model_id,
                "name": model_row.get("name", model_id),
                "parameter_size": model_row.get("parameter_size"),
                "quantization": model_row.get("quantization"),
                "file_size_bytes": model_row.get("file_size_bytes"),
                "digest": model_row.get("digest"),
            },
            "device": device.to_dict(),
            "scoring_profile": {
                "profile_id": profile["profile_id"],
                "version": profile["version"],
                "name": profile["name"],
            },
            "eval_mode": target_mode,
            "mqs": mqs_res,
            "lps": lps_res,
            "scenarios": scenarios_out,
            "benchmark_results": bm_results,
            "performance_run": perf_row,
            "deployment_advice": advice,
        }

        conn.execute(
            """
            INSERT INTO reports(
                report_id, title, device_id, model_id, model_name, benchmark_run_id,
                perf_run_id, scoring_profile_id, report_payload_json, integrity_check_json,
                limitations_text, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                f"{model_row.get('name', model_id)} Evaluation Report ({target_mode.upper()})",
                device.device_id,
                model_id,
                model_row.get("name", model_id),
                latest_bm_run["run_id"] if latest_bm_run else None,
                perf_row["perf_run_id"] if perf_row else None,
                profile["profile_id"],
                json.dumps(report_payload, ensure_ascii=False),
                json.dumps(integrity, ensure_ascii=False),
                "\n".join(limitations),
                now_iso,
            ),
        )

    return {
        "model_id": model_id,
        "report_id": report_id,
        "mqs": mqs_res,
        "lps": lps_res,
        "scenarios": scenarios_out,
        "deployment_advice": advice,
    }
