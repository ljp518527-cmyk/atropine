"""Local Explainable Deployment Advisor (Zero Cloud AI Dependency, Spec §1.2 & §7.3)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.hardware.base import DeviceProfile
from backend.model_manager.compatibility import analyze_model_compatibility


def generate_local_deployment_advice(
    model_record: Dict[str, Any],
    device: DeviceProfile,
    mqs_result: Dict[str, Any],
    lps_result: Dict[str, Any],
    perf_row: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Produce deterministic, traceable deployment recommendations grounded in measured telemetry."""
    comp = analyze_model_compatibility(model_record, device, context_length=4096)
    comp_8k = analyze_model_compatibility(model_record, device, context_length=8192)
    comp_32k = analyze_model_compatibility(model_record, device, context_length=32768)

    rec_ctx = 4096
    if comp_32k["status"] == "optimal":
        rec_ctx = 32768
    elif comp_8k["status"] in ("optimal", "tight"):
        rec_ctx = 8192

    bullets: List[str] = []
    quant = str(model_record.get("quantization") or "unknown")

    if perf_row and perf_row.get("output_tps_median"):
        tps = float(perf_row["output_tps_median"])
        ttft = float(perf_row.get("ttft_median_ms") or 0)
        bullets.append(
            f"本机实测中位生成速度 {tps:.1f} tok/s，首字延迟 {ttft:.0f} ms（基于 {device.acceleration_backend} 加速）。"
        )
        if perf_row.get("thermal_throttle_detected"):
            bullets.append(
                f"检测到持续推理速度衰减 ({perf_row.get('tps_degradation_pct', 0):.1f}%) 或热压力升高，长任务建议限制并发为 1 并保留批次间隔。"
            )
        else:
            bullets.append(
                f"持续负载热稳定性良好（速度波动 {perf_row.get('tps_degradation_pct', 0):.1f}%，热状态 {perf_row.get('thermal_pressure_max', 'nominal')}）。"
            )
    else:
        bullets.append("尚未记录标准化压测数据，当前内存建议基于权重与 KV Cache 理论模型估算。")

    bullets.append(
        f"当前量化格式为 {quant}，在 {device.display_name} 上推荐日常上下文窗口设置为 num_ctx={rec_ctx}。"
    )

    if comp["status"] in ("tight", "partial_offload", "incompatible"):
        bullets.append("内存余量偏紧，建议优先选用 4-bit 量化（如 Q4_K_M / IQ4_XS）并关闭后台大型图形进程。")

    return {
        "fit_status": comp["status"],
        "recommended_num_ctx": rec_ctx,
        "recommended_concurrency": 1 if device.cooling_type == "passive" else 2,
        "quantization_current": quant,
        "bullets": bullets,
        "memory_reference": {
            "theoretical_4k_bytes": (comp.get("theoretical_estimate") or {}).get("total_estimated_bytes"),
            "observed_peak_bytes": (perf_row or {}).get("peak_ollama_memory_bytes"),
        },
    }
