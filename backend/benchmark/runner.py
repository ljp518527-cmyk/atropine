"""Asynchronous Benchmark Execution Engine with Ollama Adapter, Hardware Telemetry Binding, and 95% CI."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
import uuid
import requests

from backend.benchmark.dataset_manager import DatasetManager
from backend.benchmark.verifiers import (
    build_code_prompt,
    build_math_prompt,
    build_mcq_prompt,
    verify_ifeval_item,
    verify_livecodebench_item,
    verify_math_item,
    verify_mcq_item,
)
from backend.core.config import get_config
from backend.core.task_manager import TaskContext, task_manager
from backend.hardware.monitor import get_hardware_monitor
from backend.hardware.scanner import get_hardware_adapter
from backend.model_manager.ollama_service import OllamaModelService
from backend.storage.database import get_db


def compute_binomial_ci_95(scores: List[float]) -> tuple[float, Optional[float], Optional[float], Optional[float]]:
    """Return (mean_0_100, ci_lower_0_100, ci_upper_0_100, stderr_0_100) using Wilson / sample stderr."""
    n = len(scores)
    if n == 0:
        return 0.0, None, None, None
    p = sum(scores) / n
    mean_100 = round(p * 100.0, 2)
    if n < 2:
        return mean_100, None, None, None

    variance = sum((x - p) ** 2 for x in scores) / (n - 1)
    se = math.sqrt(max(0.0, variance / n))
    # Wilson score interval for proportions bounded cleanly inside [0, 1]
    z = 1.96
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    low = max(0.0, center - half) * 100.0
    high = min(100.0, center + half) * 100.0
    return mean_100, round(low, 2), round(high, 2), round(se * 100.0, 2)


class OllamaInferenceAdapter:
    """Calls local Ollama /api/chat with streaming TTFT & exact token duration extraction."""

    def __init__(self, host: Optional[str] = None, timeout: int = 300) -> None:
        cfg = get_config()
        self.host = str(host or cfg.get("ollama", "host", "http://127.0.0.1:11434")).rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        parsed = urlparse(self.host)
        if parsed.hostname in ("127.0.0.1", "localhost", "::1"):
            self.session.trust_env = False

    def generate_chat(
        self,
        model_name: str,
        prompt: str,
        options: Optional[Dict[str, Any]] = None,
        think: bool = False,
    ) -> Dict[str, Any]:
        """Stream chat completion from Ollama, separating TTFT from generation TPS via Ollama's eval_duration."""
        opts = {
            "temperature": 0.0,
            "num_predict": 1024,
            "num_ctx": 4096,
        }
        if options:
            opts.update(options)

        payload: Dict[str, Any] = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "options": opts,
            "think": think,
        }

        t_start = time.perf_counter()
        t_first_token: Optional[float] = None
        chunks: List[str] = []
        final_meta: Dict[str, Any] = {}

        with self.session.post(
            f"{self.host}/api/chat",
            json=payload,
            stream=True,
            timeout=self.timeout,
        ) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines():
                if not raw_line:
                    continue
                data = json.loads(raw_line.decode("utf-8"))
                msg = data.get("message") or {}
                piece = msg.get("content") or ""
                think_piece = msg.get("thinking") or ""
                if (piece or think_piece) and t_first_token is None:
                    t_first_token = time.perf_counter()
                if piece:
                    chunks.append(piece)
                if data.get("done"):
                    final_meta = data
                    break

        t_end = time.perf_counter()
        total_ms = (t_end - t_start) * 1000.0
        ttft_ms = ((t_first_token - t_start) * 1000.0) if t_first_token is not None else total_ms

        load_ns = int(final_meta.get("load_duration") or 0)
        prompt_tokens = int(final_meta.get("prompt_eval_count") or 0)
        prompt_ns = int(final_meta.get("prompt_eval_duration") or 0)
        eval_tokens = int(final_meta.get("eval_count") or 0)
        eval_ns = int(final_meta.get("eval_duration") or 0)

        text = "".join(chunks)
        if eval_tokens == 0 and text:
            eval_tokens = max(1, len(text.split()))

        prompt_tps = (prompt_tokens / (prompt_ns / 1e9)) if prompt_ns > 0 else 0.0
        if eval_ns > 0:
            output_tps = eval_tokens / (eval_ns / 1e9)
        else:
            gen_sec = max(0.01, (total_ms - ttft_ms) / 1000.0)
            output_tps = eval_tokens / gen_sec

        return {
            "response": text,
            "load_duration_ms": round(load_ns / 1e6, 2),
            "ttft_ms": round(ttft_ms, 2),
            "prompt_tokens": prompt_tokens,
            "output_tokens": eval_tokens,
            "prompt_tps": round(prompt_tps, 2),
            "output_tps": round(output_tps, 2),
            "total_duration_ms": round(total_ms, 2),
        }


class BenchmarkExecutionService:
    """Schedules and executes multi-dataset benchmark runs asynchronously with live telemetry association."""

    def __init__(self) -> None:
        self.ds_manager = DatasetManager()

    def estimate_run(
        self,
        model_names: List[str],
        dataset_ids: List[str],
        mode: str = "quick",
        custom_limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Pre-flight time and resource estimator (explicitly marked is_estimated=True per Spec §8.7)."""
        all_ds = {d["dataset_id"]: d for d in self.ds_manager.list_datasets()}
        total_questions_per_model = 0
        breakdown = []
        for ds_id in dataset_ids:
            d = all_ds.get(ds_id)
            if not d:
                continue
            if custom_limit and custom_limit > 0:
                q = min(int(d["total_items"]), int(custom_limit))
            elif mode == "quick":
                q = int(d["quick_subset_size"])
            elif mode == "standard":
                q = int(d["standard_subset_size"])
            else:
                q = int(d["total_items"])
            total_questions_per_model += q
            breakdown.append({"dataset_id": ds_id, "name": d["name"], "questions": q, "is_ready": d["is_ready"]})

        total_items = total_questions_per_model * max(1, len(model_names))
        # Empirical heuristic: ~4.5s per item on local 2B-9B quantized models
        est_seconds = round(total_items * 4.5, 1)
        return {
            "is_estimated": True,
            "mode": mode,
            "models_count": len(model_names),
            "total_questions_per_model": total_questions_per_model,
            "total_inferences": total_items,
            "estimated_duration_seconds": est_seconds,
            "datasets_breakdown": breakdown,
            "notice": (
                "Quick 模式采用固定精简抽样子集用于快速摸底，成绩将明确标记 [QUICK]，不得混同于完整官方成绩。"
                if mode == "quick"
                else "所有选定模型将使用确定性同题集进行公平对比。"
            ),
        }

    def start_benchmark_batch(
        self,
        model_names: List[str],
        dataset_ids: List[str],
        mode: str = "quick",
        execution_mode: str = "native",
        generation_params: Optional[Dict[str, Any]] = None,
        custom_limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        device = get_hardware_adapter().get_device_profile()
        model_svc = OllamaModelService()
        known_models = {m["name"]: m for m in model_svc.sync_and_list_models(include_compatibility=False)}

        gen_opts = {
            "temperature": 0.0,
            "num_ctx": 4096,
            "num_predict": 1024,
        }
        if generation_params:
            gen_opts.update(generation_params)

        est = self.estimate_run(model_names[:1], dataset_ids, mode=mode, custom_limit=custom_limit)
        steps_per_model = max(1, est["total_questions_per_model"])

        created_runs: List[Dict[str, Any]] = []
        db = get_db()

        for m_name in model_names:
            run_id = f"bm_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            m_meta = known_models.get(m_name, {})
            digest = m_meta.get("digest")

            with db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO benchmark_runs(
                        run_id, device_id, model_id, model_name, model_digest, mode,
                        execution_mode, inference_backend, acceleration, generation_params_json,
                        datasets_requested_json, status, completion_ratio, is_official_comparable
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ollama', ?, ?, ?, 'queued', 0.0, ?)
                    """,
                    (
                        run_id,
                        device.device_id,
                        m_name,
                        m_name,
                        digest,
                        mode,
                        execution_mode,
                        device.acceleration_backend,
                        json.dumps(gen_opts, ensure_ascii=False),
                        json.dumps(dataset_ids, ensure_ascii=False),
                        1 if (mode in ("standard", "full") and not custom_limit) else 0,
                    ),
                )

            def _make_worker(r_id: str, mod_name: str):
                def _worker(ctx: TaskContext) -> None:
                    self._execute_single_model_run(
                        ctx=ctx,
                        run_id=r_id,
                        model_name=mod_name,
                        dataset_ids=dataset_ids,
                        mode=mode,
                        gen_opts=gen_opts,
                        custom_limit=custom_limit,
                    )
                return _worker

            t_ctx = task_manager.submit(
                task_id=run_id,
                task_type="benchmark",
                title=f"Benchmark {m_name} ({mode.upper()})",
                model_name=m_name,
                total_steps=steps_per_model,
                fn=_make_worker(run_id, m_name),
                metadata={"datasets": dataset_ids, "mode": mode, "execution_mode": execution_mode},
            )
            created_runs.append(t_ctx.to_dict())

        return created_runs

    def _execute_single_model_run(
        self,
        ctx: TaskContext,
        run_id: str,
        model_name: str,
        dataset_ids: List[str],
        mode: str,
        gen_opts: Dict[str, Any],
        custom_limit: Optional[int],
    ) -> None:
        db = get_db()
        hw_mon = get_hardware_monitor()
        ollama = OllamaInferenceAdapter()
        artifacts_dir = get_config().data_dir / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        started_iso = datetime.now(timezone.utc).astimezone().isoformat()
        with db.transaction() as conn:
            conn.execute("UPDATE benchmark_runs SET status = 'running', started_at = ? WHERE run_id = ?", (started_iso, run_id))

        # Bind live hardware telemetry samples to this benchmark run_id
        hw_mon.bind_task(run_id)
        t_run_start = time.perf_counter()

        try:
            # Pre-load all requested dataset subsets so total_steps is exact
            loaded_sets = []
            for ds_id in dataset_ids:
                ctx.current_step_label = f"Preparing dataset: {ds_id}"
                task_manager.broadcast(ctx)
                items, ds_info = self.ds_manager.load_subset_items(ds_id, mode=mode, custom_limit=custom_limit)
                loaded_sets.append((ds_id, items, ds_info))

            ctx.total_steps = max(1, sum(len(items) for _, items, _ in loaded_sets))
            ctx.completed_steps = 0
            task_manager.broadcast(ctx)

            for ds_id, items, ds_info in loaded_sets:
                if not ctx.check_control_point():
                    break

                item_scores: List[float] = []
                tps_list: List[float] = []
                ttft_list: List[float] = []
                artifact_path = artifacts_dir / f"{run_id}__{ds_id}.jsonl"

                with open(artifact_path, "w", encoding="utf-8") as art_fh:
                    for idx, item in enumerate(items):
                        if not ctx.check_control_point():
                            break

                        hw_mon.sample_once()
                        ctx.current_step_label = f"{ds_info['name']} ({idx + 1}/{len(items)})"
                        task_manager.broadcast(ctx)

                        prompt = self._build_item_prompt(ds_id, item)
                        gen = ollama.generate_chat(
                            model_name=model_name,
                            prompt=prompt,
                            options=gen_opts,
                            think=False,
                        )
                        grade = self._grade_item(ds_id, item, gen["response"])

                        score_val = float(grade["score"])
                        item_scores.append(score_val)
                        tps_list.append(float(gen["output_tps"]))
                        ttft_list.append(float(gen["ttft_ms"]))

                        ctx.completed_steps += 1
                        ctx.current_tps = gen["output_tps"]
                        ctx.current_ttft_ms = gen["ttft_ms"]
                        elapsed = time.perf_counter() - t_run_start
                        avg_per_step = elapsed / max(1, ctx.completed_steps)
                        ctx.estimated_remaining_seconds = round(
                            max(0.0, (ctx.total_steps - ctx.completed_steps) * avg_per_step), 1
                        )
                        task_manager.broadcast(ctx)

                        art_record = {
                            "run_id": run_id,
                            "dataset_id": ds_id,
                            "dataset_version": ds_info["version"],
                            "item_id": item.get("id", f"{ds_id}_{idx}"),
                            "prompt": prompt,
                            "response": gen["response"],
                            "grade": grade,
                            "telemetry": {
                                "ttft_ms": gen["ttft_ms"],
                                "output_tps": gen["output_tps"],
                                "output_tokens": gen["output_tokens"],
                                "total_duration_ms": gen["total_duration_ms"],
                            },
                        }
                        art_fh.write(json.dumps(art_record, ensure_ascii=False) + "\n")

                if item_scores:
                    norm_100, ci_low, ci_high, se_100 = compute_binomial_ci_95(item_scores)
                    raw_mean = round(sum(item_scores) / len(item_scores), 4)
                    avg_tps = round(sum(tps_list) / len(tps_list), 2) if tps_list else None
                    avg_ttft = round(sum(ttft_list) / len(ttft_list), 2) if ttft_list else None
                    res_id = f"res_{uuid.uuid4().hex[:12]}"

                    with db.transaction() as conn:
                        conn.execute(
                            """
                            INSERT INTO benchmark_results(
                                result_id, run_id, dataset_id, dataset_version, domain, mode,
                                metric_name, raw_score, normalized_score, ci_lower, ci_upper, stderr,
                                questions_total, questions_completed, avg_tps, avg_ttft_ms,
                                raw_artifacts_path, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                res_id,
                                run_id,
                                ds_id,
                                ds_info["version"],
                                ds_info["domain"],
                                ds_info["mode"],
                                ds_info["metric_name"],
                                raw_mean,
                                norm_100,
                                ci_low,
                                ci_high,
                                se_100,
                                len(items),
                                len(item_scores),
                                avg_tps,
                                avg_ttft,
                                str(artifact_path),
                                datetime.now(timezone.utc).astimezone().isoformat(),
                            ),
                        )

            fin_iso = datetime.now(timezone.utc).astimezone().isoformat()
            final_status = "cancelled" if ctx.is_cancelled else "completed"
            comp_ratio = round(ctx.completed_steps / max(1, ctx.total_steps), 3)
            with db.transaction() as conn:
                conn.execute(
                    "UPDATE benchmark_runs SET status = ?, finished_at = ?, completion_ratio = ? WHERE run_id = ?",
                    (final_status, fin_iso, comp_ratio, run_id),
                )

            # Trigger automatic scoring & report refresh if scoring module is loaded
            if final_status == "completed":
                try:
                    from backend.scoring.engine import recompute_model_scores_and_report
                    recompute_model_scores_and_report(model_id=model_name, benchmark_run_id=run_id)
                except ImportError:
                    pass

        except Exception as exc:
            fin_iso = datetime.now(timezone.utc).astimezone().isoformat()
            with db.transaction() as conn:
                conn.execute(
                    "UPDATE benchmark_runs SET status = 'failed', finished_at = ?, error_message = ? WHERE run_id = ?",
                    (fin_iso, str(exc), run_id),
                )
            raise
        finally:
            hw_mon.sample_once()
            hw_mon.bind_task(None)

    @staticmethod
    def _build_item_prompt(dataset_id: str, item: Dict[str, Any]) -> str:
        if dataset_id == "ifeval":
            return str(item["prompt"])
        if dataset_id in ("mmlu_pro", "gpqa_diamond"):
            return build_mcq_prompt(item["question"], item.get("options") or [], is_chinese=False)
        if dataset_id == "cmmlu":
            return build_mcq_prompt(item["question"], item.get("options") or [], is_chinese=True)
        if dataset_id in ("math_500", "gsm8k"):
            return build_math_prompt(item.get("problem") or item.get("question", ""))
        if dataset_id == "livecodebench":
            return build_code_prompt(item)
        # Custom dataset fallback
        if item.get("options"):
            return build_mcq_prompt(item["question"], item["options"], is_chinese=False)
        return str(item.get("question") or item.get("prompt", ""))

    @staticmethod
    def _grade_item(dataset_id: str, item: Dict[str, Any], response: str) -> Dict[str, Any]:
        if dataset_id == "ifeval":
            return verify_ifeval_item(item, response)
        if dataset_id in ("mmlu_pro", "cmmlu", "gpqa_diamond"):
            return verify_mcq_item(item, response)
        if dataset_id in ("math_500", "gsm8k"):
            return verify_math_item(item, response)
        if dataset_id == "livecodebench":
            return verify_livecodebench_item(item, response)
        if item.get("options"):
            return verify_mcq_item(item, response)
        # Simple exact/substring match for custom open-ended items
        exp = str(item.get("answer", "")).strip().lower()
        ok = bool(exp and exp in response.lower())
        return {"is_correct": ok, "score": 1.0 if ok else 0.0, "expected": exp, "verifier": "custom_exact"}
