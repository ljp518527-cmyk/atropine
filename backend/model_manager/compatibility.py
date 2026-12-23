"""Hardware compatibility analyzer separating theoretical estimates from observed telemetry (Spec §4.3)."""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from backend.hardware.base import DeviceProfile
from backend.storage.database import get_db


QUANT_BYTES_PER_PARAM = {
    "FP32": 4.0,
    "F32": 4.0,
    "FP16": 2.0,
    "BF16": 2.0,
    "F16": 2.0,
    "Q8_0": 1.06,
    "Q6_K": 0.82,
    "Q5_K_M": 0.69,
    "Q5_K_S": 0.67,
    "Q5_0": 0.69,
    "Q4_K_M": 0.58,
    "Q4_K_S": 0.56,
    "Q4_0": 0.56,
    "IQ4_XS": 0.53,
    "Q3_K_M": 0.48,
    "Q2_K": 0.39,
}


def parse_parameter_billions(param_size_str: Optional[str], param_count_exact: Optional[float] = None, model_name: str = "") -> Optional[float]:
    """Parse parameter scale in Billions (e.g. '8B' -> 8.0, '1.7B' -> 1.7, '350M' -> 0.35)."""
    if param_count_exact and param_count_exact > 1_000_000:
        return round(float(param_count_exact) / 1_000_000_000.0, 3)

    for candidate in (param_size_str or "", model_name or ""):
        # Match patterns like 1.7b, 8B, e4b, 70b, 500m
        m = re.search(r"(?:^|[:\-_e])(\d+(?:\.\d+)?)\s*([bBmM])(?![a-zA-Z])", candidate)
        if not m:
            m = re.search(r"^(\d+(?:\.\d+)?)\s*([bBmM])$", candidate.strip())
        if m:
            val = float(m.group(1))
            unit = m.group(2).upper()
            return round(val if unit == "B" else (val / 1000.0), 3)
    return None


def analyze_model_compatibility(
    model_record: Dict[str, Any],
    device: DeviceProfile,
    context_length: Optional[int] = None,
    current_available_memory_bytes: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluate model hardware fit, strictly separating theoretical estimation from observed local runs."""
    if model_record.get("is_cloud_remote"):
        return {
            "status": "cloud_remote",
            "can_run_locally": False,
            "summary": "该标签为远程云端代理模型，无本地权重文件，不参与本地硬件效能评测。",
            "theoretical_estimate": None,
            "observed_telemetry": None,
        }

    ctx = int(context_length or model_record.get("context_length_default") or 4096)
    file_bytes = int(model_record.get("file_size_bytes") or 0)
    quant = str(model_record.get("quantization") or "Q4_K_M").upper()
    params_b = parse_parameter_billions(
        model_record.get("parameter_size"),
        model_record.get("parameter_count_est"),
        model_record.get("name", ""),
    )

    # 1. Theoretical Estimation: Weights + KV Cache + Compute Graph / Metal/CUDA Scratch Buffer
    bpp = QUANT_BYTES_PER_PARAM.get(quant, 0.62)
    weights_bytes = file_bytes if file_bytes > 0 else int((params_b or 4.0) * 1e9 * bpp)

    # KV cache grows linearly with context_length and roughly with sqrt(params)*layers (~45-95 MB per 1k ctx for 7-9B FP16 KV)
    eff_b = params_b if (params_b and params_b > 0) else max(1.0, (weights_bytes / (1024 ** 3)) / bpp)
    kv_per_1k_tokens_mb = 18.0 * (eff_b ** 0.72)
    kv_cache_bytes = int((ctx / 1024.0) * kv_per_1k_tokens_mb * (1024 ** 2))

    # Runtime overhead (llama.cpp compute buffer + Metal/CUDA context + Ollama server overhead ~ 450-850 MB)
    runtime_overhead_bytes = int((480 + 35 * (eff_b ** 0.6)) * (1024 ** 2))
    theoretical_total_bytes = weights_bytes + kv_cache_bytes + runtime_overhead_bytes

    # Hardware Memory Ceiling
    if device.memory_architecture == "unified":
        hw_ceiling_bytes = int(device.metal_max_working_set_bytes or int(device.total_memory_bytes * 0.75))
        ceiling_label = "Apple Metal Recommended Max Working Set"
    else:
        hw_ceiling_bytes = int(device.vram_bytes or int(device.total_memory_bytes * 0.7))
        ceiling_label = "Dedicated GPU VRAM"

    system_total_bytes = int(device.total_memory_bytes)
    ratio_to_accel = theoretical_total_bytes / hw_ceiling_bytes if hw_ceiling_bytes > 0 else 1.0

    # 2. Observed Telemetry from SQLite performance_runs / benchmark_runs on THIS device
    db = get_db()
    obs_perf = db.query_one(
        """
        SELECT perf_run_id, context_length, peak_ollama_memory_bytes, peak_memory_bytes,
               output_tps_median, ttft_median_ms, thermal_throttle_detected, finished_at
        FROM performance_runs
        WHERE model_id = ? AND device_id = ? AND status = 'completed'
        ORDER BY finished_at DESC LIMIT 1
        """,
        (model_record.get("model_id", model_record.get("name")), device.device_id),
    )

    observed: Optional[Dict[str, Any]] = None
    if obs_perf:
        observed = {
            "has_observed_data": True,
            "source_perf_run_id": obs_perf["perf_run_id"],
            "observed_context_length": obs_perf["context_length"],
            "peak_ollama_process_bytes": obs_perf["peak_ollama_memory_bytes"],
            "peak_system_memory_bytes": obs_perf["peak_memory_bytes"],
            "median_output_tps": obs_perf["output_tps_median"],
            "median_ttft_ms": obs_perf["ttft_median_ms"],
            "thermal_throttle_detected": bool(obs_perf["thermal_throttle_detected"]),
            "recorded_at": obs_perf["finished_at"],
        }
    else:
        observed = {
            "has_observed_data": False,
            "note": "尚未在本机执行标准化推理性能测试，当前仅展示理论内存模型估算。",
        }

    # Determine status using observed peak if available, otherwise theoretical
    effective_required = (
        obs_perf["peak_ollama_memory_bytes"]
        if (obs_perf and obs_perf.get("peak_ollama_memory_bytes"))
        else theoretical_total_bytes
    )

    warnings = []
    if effective_required <= hw_ceiling_bytes * 0.80:
        fit_status = "optimal"
        summary = f"可全量装入 {ceiling_label}，理论占用占加速上限 {ratio_to_accel * 100:.1f}%，具备充足 KV Cache 余量。"
    elif effective_required <= hw_ceiling_bytes:
        fit_status = "tight"
        summary = f"接近 {ceiling_label} 上限 ({ratio_to_accel * 100:.1f}%)，建议控制上下文在 {ctx} 以内并关闭高占用后台应用。"
        warnings.append("加速内存余量小于 20%，长上下文可能触发系统内存压缩或页交换。")
    elif effective_required <= system_total_bytes * 0.90:
        fit_status = "partial_offload"
        summary = "超出 GPU 加速最佳工作集，但仍可依托系统内存部分卸载运行，推理吞吐（TPS）将明显下降。"
        warnings.append("超出 GPU 最佳工作集上限，预计出现 CPU/内存回退或 Swap 交换。")
    else:
        fit_status = "incompatible"
        summary = "预估运行内存超出本机物理内存安全边界，直接加载极易引发 OOM 或严重卡顿。"
        warnings.append("建议更换更低比特量化（如 Q4_K_M）或更小参数规模模型。")

    if current_available_memory_bytes is not None and effective_required > current_available_memory_bytes * 1.15:
        warnings.append("当前系统实时空闲+可回收内存偏紧，首次加载模型时可能触发 macOS 内存压缩。")

    return {
        "status": fit_status,  # optimal | tight | partial_offload | incompatible | cloud_remote
        "can_run_locally": fit_status != "incompatible",
        "context_length_evaluated": ctx,
        "summary": summary,
        "warnings": warnings,
        "theoretical_estimate": {
            "is_theoretical": True,
            "parameters_billions": params_b,
            "quantization_assumed": quant,
            "weights_bytes": weights_bytes,
            "kv_cache_bytes": kv_cache_bytes,
            "runtime_overhead_bytes": runtime_overhead_bytes,
            "total_estimated_bytes": theoretical_total_bytes,
            "hardware_acceleration_ceiling_bytes": hw_ceiling_bytes,
            "hardware_ceiling_label": ceiling_label,
            "utilization_of_ceiling_pct": round(ratio_to_accel * 100.0, 1),
            "methodology": "Weights (file_size) + KV Cache(ctx, params) + Compute Buffer Overhead",
        },
        "observed_telemetry": observed,
    }
