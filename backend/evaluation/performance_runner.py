"""Independent Standardized Inference Performance Runner (Spec §6.1-6.4)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import time
from typing import Any, Dict, List, Optional
import uuid
import numpy as np

from backend.benchmark.runner import OllamaInferenceAdapter
from backend.core.task_manager import TaskContext, task_manager
from backend.hardware.monitor import get_hardware_monitor
from backend.hardware.scanner import get_hardware_adapter
from backend.model_manager.ollama_service import OllamaModelService
from backend.storage.database import get_db


STANDARD_CONTROLLED_PROMPTS = {
    "short_128": (
        "Explain the architectural differences between unified memory systems and discrete PCIe GPU memory "
        "architectures when running quantized autoregressive large language models, covering memory bandwidth, "
        "KV-cache allocation, latency, and power efficiency in clear technical detail."
    ),
    "medium_512": (
        "You are conducting a rigorous systems engineering analysis of local AI inference engines.\n"
        "Context Material:\n"
        + (
            "Autoregressive transformer decoding consists of two distinct computational phases: "
            "the prefill phase (prompt processing), which is compute-bound and benefits from high matrix-multiply "
            "FLOPS across parallel tokens, and the decode phase (token generation), which is memory-bandwidth-bound "
            "because every generated token requires streaming model weights and the growing Key-Value (KV) cache "
            "from DRAM/VRAM into compute units. Quantization schemes such as Q4_K_M, Q5_K_M, and Q8_0 trade slight "
            "numerical precision for substantial reductions in memory footprint and memory traffic per token. "
        ) * 5
        + "\nTask: Provide a structured four-part technical breakdown analyzing (1) prefill vs decode bottlenecks, "
        "(2) KV-cache scaling with sequence length, (3) thermal throttling effects under sustained decoding on "
        "compact laptops, and (4) practical quantization selection guidelines."
    ),
}


class StandardizedPerformanceService:
    """Executes the 10-step standardized inference performance protocol independent of capability benchmarks."""

    def start_performance_test(
        self,
        model_name: str,
        execution_mode: str = "native",  # "native" | "controlled"
        prompt_preset: str = "medium_512",
        custom_prompt: Optional[str] = None,
        context_length: int = 4096,
        output_tokens_target: int = 256,
        warmup_iterations: int = 1,
        test_iterations: int = 3,
        measure_cold_load: bool = True,
    ) -> Dict[str, Any]:
        exec_mode = "controlled" if execution_mode.lower() == "controlled" else "native"
        warmup_n = max(1, min(5, int(warmup_iterations)))
        test_n = max(2, min(15, int(test_iterations)))
        ctx_len = 4096 if exec_mode == "controlled" else max(512, int(context_length))
        out_target = 256 if exec_mode == "controlled" else max(32, min(2048, int(output_tokens_target)))

        if exec_mode == "controlled":
            prompt_text = STANDARD_CONTROLLED_PROMPTS["medium_512"]
            gen_params = {"temperature": 0.0, "seed": 42, "num_ctx": ctx_len, "num_predict": out_target}
        else:
            prompt_text = (custom_prompt or "").strip() or STANDARD_CONTROLLED_PROMPTS.get(
                prompt_preset, STANDARD_CONTROLLED_PROMPTS["medium_512"]
            )
            gen_params = {"temperature": 0.2, "seed": 42, "num_ctx": ctx_len, "num_predict": out_target}

        device = get_hardware_adapter().get_device_profile()
        models = {m["name"]: m for m in OllamaModelService().sync_and_list_models(include_compatibility=False)}
        m_meta = models.get(model_name, {})

        perf_run_id = f"pf_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        prompt_tokens_est = max(16, int(len(prompt_text.split()) * 1.35))

        db = get_db()
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO performance_runs(
                    perf_run_id, device_id, model_id, model_name, model_digest, quantization,
                    execution_mode, inference_backend, acceleration, context_length,
                    prompt_text, prompt_tokens_target, output_tokens_target, generation_params_json,
                    warmup_iterations, test_iterations, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ollama', ?, ?, ?, ?, ?, ?, ?, ?, 'queued')
                """,
                (
                    perf_run_id,
                    device.device_id,
                    model_name,
                    model_name,
                    m_meta.get("digest"),
                    m_meta.get("quantization", "unknown"),
                    exec_mode,
                    device.acceleration_backend,
                    ctx_len,
                    prompt_text,
                    prompt_tokens_est,
                    out_target,
                    json.dumps(gen_params, ensure_ascii=False),
                    warmup_n,
                    test_n,
                ),
            )

        total_steps = 1 + warmup_n + test_n  # 1 load step + warmups + formal iterations

        def _worker(ctx: TaskContext) -> None:
            self._run_protocol(
                ctx=ctx,
                perf_run_id=perf_run_id,
                model_name=model_name,
                prompt_text=prompt_text,
                gen_params=gen_params,
                warmup_n=warmup_n,
                test_n=test_n,
                measure_cold_load=measure_cold_load,
            )

        t_ctx = task_manager.submit(
            task_id=perf_run_id,
            task_type="performance",
            title=f"Perf Test {model_name} ({exec_mode.upper()})",
            model_name=model_name,
            total_steps=total_steps,
            fn=_worker,
            metadata={"execution_mode": exec_mode, "warmup_iterations": warmup_n, "test_iterations": test_n},
        )
        return t_ctx.to_dict()

    def _run_protocol(
        self,
        ctx: TaskContext,
        perf_run_id: str,
        model_name: str,
        prompt_text: str,
        gen_params: Dict[str, Any],
        warmup_n: int,
        test_n: int,
        measure_cold_load: bool,
    ) -> None:
        db = get_db()
        hw_mon = get_hardware_monitor()
        model_svc = OllamaModelService()
        ollama = OllamaInferenceAdapter()

        # Step 1 & 2: Check hardware & Ollama service
        hw_mon.sample_once()
        if not model_svc.is_available():
            raise RuntimeError("Ollama service is unreachable on local host.")

        started_iso = datetime.now(timezone.utc).astimezone().isoformat()
        with db.transaction() as conn:
            conn.execute(
                "UPDATE performance_runs SET status = 'running', started_at = ? WHERE perf_run_id = ?",
                (started_iso, perf_run_id),
            )

        hw_mon.bind_task(perf_run_id)
        t_all_start = time.perf_counter()

        try:
            # Step 3: Model Loading Time measurement
            ctx.current_step_label = "Loading model into memory..."
            task_manager.broadcast(ctx)
            if measure_cold_load:
                try:
                    model_svc.warmup_or_unload(model_name, action="unload")
                    time.sleep(0.35)
                except Exception:
                    pass

            t_load0 = time.perf_counter()
            model_svc.warmup_or_unload(model_name, action="load")
            measured_load_ms = round((time.perf_counter() - t_load0) * 1000.0, 2)
            ctx.completed_steps = 1
            task_manager.broadcast(ctx)

            formal_ttft: List[float] = []
            formal_prompt_tps: List[float] = []
            formal_output_tps: List[float] = []
            formal_total_ms: List[float] = []

            total_iters = warmup_n + test_n
            for idx in range(total_iters):
                if not ctx.check_control_point():
                    break

                is_warmup = idx < warmup_n
                phase_label = f"Warm-up {idx + 1}/{warmup_n}" if is_warmup else f"Formal Run {idx - warmup_n + 1}/{test_n}"
                ctx.current_step_label = phase_label
                task_manager.broadcast(ctx)

                snap_before = hw_mon.sample_once()
                iter_start_iso = datetime.now(timezone.utc).astimezone().isoformat()

                gen = ollama.generate_chat(
                    model_name=model_name,
                    prompt=prompt_text,
                    options=gen_params,
                    think=False,
                )

                iter_end_iso = datetime.now(timezone.utc).astimezone().isoformat()
                snap_after = hw_mon.sample_once()

                ollama_mem = snap_after.memory_breakdown.get("ollama_process_bytes")
                temp_c = snap_after.summary.get("soc_temp_c") or snap_after.summary.get("gpu_temp_c")
                power_w = snap_after.summary.get("package_power_w") or snap_after.summary.get("gpu_power_w")
                th_state = str(snap_after.summary.get("thermal_pressure") or "nominal")

                with db.transaction() as conn:
                    conn.execute(
                        """
                        INSERT INTO performance_samples(
                            perf_run_id, iteration_index, is_warmup, prompt_tokens, output_tokens,
                            load_duration_ms, ttft_ms, prompt_tps, output_tps, total_duration_ms,
                            ollama_memory_bytes, temp_c, power_w, thermal_state, started_at, finished_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            perf_run_id,
                            idx + 1,
                            1 if is_warmup else 0,
                            gen["prompt_tokens"],
                            gen["output_tokens"],
                            gen["load_duration_ms"],
                            gen["ttft_ms"],
                            gen["prompt_tps"],
                            gen["output_tps"],
                            gen["total_duration_ms"],
                            ollama_mem,
                            temp_c,
                            power_w,
                            th_state,
                            iter_start_iso,
                            iter_end_iso,
                        ),
                    )

                if not is_warmup:
                    formal_ttft.append(float(gen["ttft_ms"]))
                    formal_prompt_tps.append(float(gen["prompt_tps"]))
                    formal_output_tps.append(float(gen["output_tps"]))
                    formal_total_ms.append(float(gen["total_duration_ms"]))

                ctx.completed_steps += 1
                ctx.current_tps = gen["output_tps"]
                ctx.current_ttft_ms = gen["ttft_ms"]
                elapsed = time.perf_counter() - t_all_start
                per_step = elapsed / max(1, ctx.completed_steps)
                ctx.estimated_remaining_seconds = round(max(0.0, (ctx.total_steps - ctx.completed_steps) * per_step), 1)
                task_manager.broadcast(ctx)

            fin_iso = datetime.now(timezone.utc).astimezone().isoformat()
            if ctx.is_cancelled or not formal_output_tps:
                with db.transaction() as conn:
                    conn.execute(
                        "UPDATE performance_runs SET status = 'cancelled', finished_at = ? WHERE perf_run_id = ?",
                        (fin_iso, perf_run_id),
                    )
                return

            # Step 8: Statistical aggregation (Median, Mean, Std, Thermal Degradation)
            ttft_arr = np.array(formal_ttft, dtype=float)
            ptps_arr = np.array(formal_prompt_tps, dtype=float)
            otps_arr = np.array(formal_output_tps, dtype=float)
            tot_arr = np.array(formal_total_ms, dtype=float)

            # TPS degradation across sustained runs: compare first half vs last run
            first_tps = float(otps_arr[0])
            last_tps = float(otps_arr[-1])
            degradation_pct = round(max(0.0, (first_tps - last_tps) / first_tps * 100.0), 2) if first_tps > 0 else 0.0

            hw_summary = hw_mon.summarize_task_telemetry(perf_run_id)
            th_max = hw_summary.get("thermal_pressure_max", "nominal")
            throttle_detected = 1 if (th_max in ("serious", "critical") or degradation_pct >= 15.0) else 0

            with db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE performance_runs SET
                        status = 'completed',
                        finished_at = ?,
                        load_time_ms = ?,
                        ttft_median_ms = ?,
                        ttft_mean_ms = ?,
                        ttft_std_ms = ?,
                        prompt_tps_median = ?,
                        prompt_tps_mean = ?,
                        output_tps_median = ?,
                        output_tps_mean = ?,
                        output_tps_std = ?,
                        total_gen_time_median_ms = ?,
                        peak_memory_bytes = ?,
                        avg_memory_bytes = ?,
                        peak_ollama_memory_bytes = ?,
                        avg_cpu_util_pct = ?,
                        avg_gpu_util_pct = ?,
                        peak_temp_c = ?,
                        avg_temp_c = ?,
                        peak_power_w = ?,
                        avg_power_w = ?,
                        thermal_pressure_max = ?,
                        swap_used_peak_bytes = ?,
                        energy_joules = ?,
                        tps_degradation_pct = ?,
                        thermal_throttle_detected = ?
                    WHERE perf_run_id = ?
                    """,
                    (
                        fin_iso,
                        measured_load_ms,
                        round(float(np.median(ttft_arr)), 2),
                        round(float(np.mean(ttft_arr)), 2),
                        round(float(np.std(ttft_arr, ddof=0)), 2),
                        round(float(np.median(ptps_arr)), 2),
                        round(float(np.mean(ptps_arr)), 2),
                        round(float(np.median(otps_arr)), 2),
                        round(float(np.mean(otps_arr)), 2),
                        round(float(np.std(otps_arr, ddof=0)), 2),
                        round(float(np.median(tot_arr)), 2),
                        hw_summary.get("peak_memory_bytes"),
                        hw_summary.get("avg_memory_bytes"),
                        hw_summary.get("peak_ollama_memory_bytes"),
                        hw_summary.get("avg_cpu_util_pct"),
                        hw_summary.get("avg_gpu_util_pct"),
                        hw_summary.get("peak_temp_c"),
                        hw_summary.get("avg_temp_c"),
                        hw_summary.get("peak_power_w"),
                        hw_summary.get("avg_power_w"),
                        th_max,
                        hw_summary.get("swap_used_peak_bytes"),
                        hw_summary.get("energy_joules"),
                        degradation_pct,
                        throttle_detected,
                        perf_run_id,
                    ),
                )

            try:
                from backend.scoring.engine import recompute_model_scores_and_report
                recompute_model_scores_and_report(model_id=model_name, perf_run_id=perf_run_id)
            except ImportError:
                pass

        except Exception as exc:
            fin_iso = datetime.now(timezone.utc).astimezone().isoformat()
            with db.transaction() as conn:
                conn.execute(
                    "UPDATE performance_runs SET status = 'failed', finished_at = ?, error_message = ? WHERE perf_run_id = ?",
                    (fin_iso, str(exc), perf_run_id),
                )
            raise
        finally:
            hw_mon.sample_once()
            hw_mon.bind_task(None)
