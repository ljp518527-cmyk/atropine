"""Official Benchmark Registry, License/SHA256 Validator, and Deterministic Mode Sampler (Spec §5.2-5.5)."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
from typing import Any, Dict, List, Optional

from backend.core.config import get_config
from backend.storage.database import get_db


OFFICIAL_BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "ifeval": {
        "dataset_id": "ifeval",
        "name": "IFEval (Google Instruction-Following Eval)",
        "domain": "instruction",
        "framework": "lm_eval",
        "lm_eval_task": "ifeval",
        "hf_repo": "google/IFEval",
        "hf_config": None,
        "hf_split": "train",
        "version": "1.0.0",
        "release_tag": "google-ifeval-v1",
        "metric_name": "strict_prompt_acc",
        "license": "Apache-2.0",
        "gated": False,
        "total_items_expected": 541,
        "quick_subset_size": 12,
        "standard_subset_size": 60,
        "include_in_quick_default": True,
        "description": "Google 官方 25 类可验证指令约束遵循评测（段落、词频、JSON 格式、大小写、无逗号等严格程序化验证）。",
    },
    "mmlu_pro": {
        "dataset_id": "mmlu_pro",
        "name": "MMLU-Pro (10-Choice Multi-Discipline)",
        "domain": "knowledge",
        "framework": "lm_eval",
        "lm_eval_task": "mmlu_pro",
        "hf_repo": "TIGER-Lab/MMLU-Pro",
        "hf_config": None,
        "hf_split": "test",
        "version": "1.0.0",
        "release_tag": "tiger-lab-mmlu-pro-v1",
        "metric_name": "accuracy",
        "license": "MIT",
        "gated": False,
        "total_items_expected": 12032,
        "quick_subset_size": 12,
        "standard_subset_size": 70,
        "include_in_quick_default": True,
        "description": "TIGER-Lab 14 学科 10 选项高难度综合知识与推理测试集，显著降低随机猜测噪声。",
    },
    "math_500": {
        "dataset_id": "math_500",
        "name": "MATH-500 (Competition Mathematics)",
        "domain": "reasoning",
        "framework": "lm_eval",
        "lm_eval_task": "hendrycks_math",
        "hf_repo": "HuggingFaceH4/MATH-500",
        "hf_config": None,
        "hf_split": "test",
        "version": "1.0.0",
        "release_tag": "hf-h4-math-500-v1",
        "metric_name": "exact_match",
        "license": "MIT",
        "gated": False,
        "total_items_expected": 500,
        "quick_subset_size": 10,
        "standard_subset_size": 50,
        "include_in_quick_default": True,
        "description": "OpenAI / HuggingFaceH4 标准 500 道竞赛数学推理集，采用官方 LaTeX \\boxed{} 答案归一化等价验证。",
    },
    "cmmlu": {
        "dataset_id": "cmmlu",
        "name": "CMMLU (Chinese Massive Multitask Language Understanding)",
        "domain": "chinese",
        "framework": "lm_eval",
        "lm_eval_task": "cmmlu",
        "hf_repo": "haonan-li/cmmlu",
        "hf_subjects": [
            "computer_science",
            "college_mathematics",
            "high_school_physics",
            "modern_chinese",
            "chinese_history",
            "machine_learning",
        ],
        "hf_split": "test",
        "version": "1.0.1",
        "release_tag": "cmmlu-v1.0.1-stratified",
        "metric_name": "accuracy",
        "license": "CC-BY-4.0",
        "gated": False,
        "total_items_expected": 1050,
        "quick_subset_size": 12,
        "standard_subset_size": 60,
        "include_in_quick_default": True,
        "description": "权威中文多学科综合知识与推理评测集（覆盖计算机、数学、物理、现代汉语、历史等学科）。",
    },
    "livecodebench": {
        "dataset_id": "livecodebench",
        "name": "LiveCodeBench Lite (Contamination-Free Coding)",
        "domain": "coding",
        "framework": "official_verifier",
        "lm_eval_task": None,
        "hf_repo": "livecodebench/code_generation_lite",
        "hf_config": None,
        "hf_version_tag": "release_v2",
        "hf_split": "test",
        "version": "release_v2",
        "release_tag": "lcb-codegen-lite-v2",
        "metric_name": "pass@1",
        "license": "MIT",
        "gated": False,
        "total_items_expected": 511,
        "quick_subset_size": 8,
        "standard_subset_size": 30,
        "include_in_quick_default": True,
        "description": "抗污染真实竞赛编程评测（固定版本 release_v2），在受限隔离沙箱子进程中运行真实测试用例计算 Pass@1。",
    },
    "gpqa_diamond": {
        "dataset_id": "gpqa_diamond",
        "name": "GPQA Diamond (Graduate-Level Google-Proof Q&A)",
        "domain": "reasoning",
        "framework": "lm_eval",
        "lm_eval_task": "gpqa_diamond_zeroshot",
        "hf_repo": "Idavidrein/gpqa",
        "hf_config": "gpqa_diamond",
        "hf_split": "train",
        "version": "1.0.0",
        "release_tag": "gpqa-diamond-v1",
        "metric_name": "accuracy",
        "license": "CC-BY-4.0 (Gated — Requires HF Terms Acceptance & HF_TOKEN)",
        "gated": True,
        "total_items_expected": 198,
        "quick_subset_size": 8,
        "standard_subset_size": 40,
        "include_in_quick_default": False,  # Spec §5.2: 作为高阶知识评测，不必在每次快速评测中执行
        "description": "博士级高难度物理/化学/生物推理集。注意：官方仓库受防污染门禁保护，需用户配置已同意协议的 HF_TOKEN 或本地导入。",
    },
    "gsm8k": {
        "dataset_id": "gsm8k",
        "name": "GSM8K (Grade School Math 8K — Extended)",
        "domain": "reasoning",
        "framework": "lm_eval",
        "lm_eval_task": "gsm8k",
        "hf_repo": "openai/gsm8k",
        "hf_config": "main",
        "hf_split": "test",
        "version": "1.0.0",
        "release_tag": "openai-gsm8k-v1",
        "metric_name": "exact_match",
        "license": "MIT",
        "gated": False,
        "total_items_expected": 1319,
        "quick_subset_size": 10,
        "standard_subset_size": 50,
        "include_in_quick_default": False,
        "description": "扩展数学应用题多步推理基准测试。",
    },
}


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class DatasetManager:
    """Manages official dataset downloads, license verification, SHA256 hashing, and deterministic subsets."""

    def __init__(self) -> None:
        self.datasets_dir = get_config().data_dir / "datasets"
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        self.sync_registry_to_db()

    def _local_jsonl_path(self, dataset_id: str, version: str) -> Path:
        safe_ver = version.replace("/", "_")
        return self.datasets_dir / f"{dataset_id}__{safe_ver}.jsonl"

    def sync_registry_to_db(self) -> None:
        db = get_db()
        with db.transaction() as conn:
            for ds_id, meta in OFFICIAL_BENCHMARKS.items():
                p = self._local_jsonl_path(ds_id, meta["version"])
                is_ready = 1 if p.exists() and p.stat().st_size > 100 else 0
                sha = compute_file_sha256(p) if is_ready else None
                total_items = meta["total_items_expected"]
                if is_ready:
                    with open(p, "r", encoding="utf-8") as fh:
                        total_items = sum(1 for line in fh if line.strip())

                conn.execute(
                    """
                    INSERT INTO datasets(
                        dataset_id, name, domain, framework, version, release_tag, metric_name,
                        license, sha256, total_items, quick_subset_size, standard_subset_size,
                        local_path, is_ready, description, verified_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(dataset_id) DO UPDATE SET
                        name = excluded.name,
                        version = excluded.version,
                        release_tag = excluded.release_tag,
                        license = excluded.license,
                        sha256 = COALESCE(excluded.sha256, datasets.sha256),
                        total_items = CASE WHEN excluded.is_ready = 1 THEN excluded.total_items ELSE datasets.total_items END,
                        local_path = CASE WHEN excluded.is_ready = 1 THEN excluded.local_path ELSE datasets.local_path END,
                        is_ready = CASE WHEN excluded.is_ready = 1 THEN 1 ELSE datasets.is_ready END,
                        description = excluded.description
                    """,
                    (
                        ds_id,
                        meta["name"],
                        meta["domain"],
                        meta["framework"],
                        meta["version"],
                        meta["release_tag"],
                        meta["metric_name"],
                        meta["license"],
                        sha,
                        total_items,
                        meta["quick_subset_size"],
                        meta["standard_subset_size"],
                        str(p) if is_ready else None,
                        is_ready,
                        meta["description"],
                        datetime.now(timezone.utc).astimezone().isoformat() if is_ready else None,
                    ),
                )

    def list_datasets(self) -> List[Dict[str, Any]]:
        self.sync_registry_to_db()
        rows = get_db().query_all("SELECT * FROM datasets ORDER BY domain, dataset_id")
        for r in rows:
            meta = OFFICIAL_BENCHMARKS.get(r["dataset_id"], {})
            r["is_ready"] = bool(r["is_ready"])
            r["gated"] = bool(meta.get("gated", False))
            r["hf_repo"] = meta.get("hf_repo")
            r["include_in_quick_default"] = bool(meta.get("include_in_quick_default", False))
        return rows

    def ensure_dataset_downloaded(self, dataset_id: str) -> Path:
        """Download and normalize official HuggingFace dataset split with license & gating checks."""
        if dataset_id not in OFFICIAL_BENCHMARKS:
            # Check custom imported dataset in SQLite
            row = get_db().query_one("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,))
            if row and row.get("local_path") and Path(row["local_path"]).exists():
                return Path(row["local_path"])
            raise ValueError(f"Unknown dataset_id: {dataset_id}")

        meta = OFFICIAL_BENCHMARKS[dataset_id]
        target_path = self._local_jsonl_path(dataset_id, meta["version"])
        if target_path.exists() and target_path.stat().st_size > 100:
            return target_path

        # Spec §5.5: Check license and gated restrictions before downloading
        if meta.get("gated") and not os.environ.get("HF_TOKEN"):
            raise PermissionError(
                f"数据集 {meta['name']} 受许可证与防污染门禁保护 ({meta['license']})。"
                "请先在 HuggingFace 同意该数据集使用条款并设置环境变量 HF_TOKEN，或通过本地文件导入。"
            )

        from datasets import load_dataset

        records: List[Dict[str, Any]] = []
        if dataset_id == "ifeval":
            ds = load_dataset(meta["hf_repo"], split=meta["hf_split"])
            for idx, row in enumerate(ds):
                records.append(
                    {
                        "id": f"ifeval_{row.get('key', idx)}",
                        "prompt": row["prompt"],
                        "instruction_id_list": list(row["instruction_id_list"]),
                        "kwargs": list(row["kwargs"]),
                    }
                )
        elif dataset_id == "mmlu_pro":
            ds = load_dataset(meta["hf_repo"], split=meta["hf_split"])
            for idx, row in enumerate(ds):
                records.append(
                    {
                        "id": f"mmlu_pro_{row.get('question_id', idx)}",
                        "category": row.get("category", "general"),
                        "question": row["question"],
                        "options": list(row["options"]),
                        "answer": str(row["answer"]).strip().upper(),
                        "answer_index": int(row.get("answer_index", 0)),
                    }
                )
        elif dataset_id == "math_500":
            ds = load_dataset(meta["hf_repo"], split=meta["hf_split"])
            for idx, row in enumerate(ds):
                records.append(
                    {
                        "id": str(row.get("unique_id", f"math500_{idx}")),
                        "subject": row.get("subject", "math"),
                        "level": row.get("level", 3),
                        "problem": row["problem"],
                        "answer": str(row["answer"]),
                    }
                )
        elif dataset_id == "cmmlu":
            for subj in meta["hf_subjects"]:
                ds = load_dataset(meta["hf_repo"], subj, split=meta["hf_split"])
                for idx, row in enumerate(ds):
                    records.append(
                        {
                            "id": f"cmmlu_{subj}_{idx}",
                            "subject": subj,
                            "question": row["Question"],
                            "options": [str(row["A"]), str(row["B"]), str(row["C"]), str(row["D"])],
                            "answer": str(row["Answer"]).strip().upper(),
                        }
                    )
        elif dataset_id == "livecodebench":
            # Load official LiveCodeBench code_generation_lite parquet/jsonl from HF Hub
            try:
                ds = load_dataset(meta["hf_repo"], version_tag=meta["hf_version_tag"], split=meta["hf_split"], trust_remote_code=True)
            except Exception:
                from huggingface_hub import hf_hub_download
                jsonl_file = hf_hub_download(repo_id=meta["hf_repo"], filename="test.jsonl", repo_type="dataset")
                ds = [json.loads(line) for line in Path(jsonl_file).read_text(encoding="utf-8").splitlines() if line.strip()]
            for idx, row in enumerate(ds):
                pub_tests = row.get("public_test_cases") or "[]"
                if isinstance(pub_tests, str):
                    try:
                        pub_tests = json.loads(pub_tests)
                    except Exception:
                        pub_tests = []
                if not pub_tests:
                    continue
                records.append(
                    {
                        "id": f"lcb_{row.get('question_id', idx)}",
                        "title": row.get("question_title", ""),
                        "difficulty": row.get("difficulty", "medium"),
                        "question_content": row.get("question_content", ""),
                        "starter_code": row.get("starter_code", ""),
                        "public_test_cases": pub_tests[:6],
                    }
                )
        elif dataset_id == "gpqa_diamond":
            ds = load_dataset(meta["hf_repo"], meta["hf_config"], split=meta["hf_split"], token=os.environ.get("HF_TOKEN"))
            rng = random.Random(42)
            for idx, row in enumerate(ds):
                correct = str(row["Correct Answer"]).strip()
                choices = [
                    correct,
                    str(row["Incorrect Answer 1"]).strip(),
                    str(row["Incorrect Answer 2"]).strip(),
                    str(row["Incorrect Answer 3"]).strip(),
                ]
                rng.shuffle(choices)
                ans_letter = ["A", "B", "C", "D"][choices.index(correct)]
                records.append(
                    {
                        "id": f"gpqa_diamond_{idx}",
                        "question": row["Question"],
                        "options": choices,
                        "answer": ans_letter,
                    }
                )
        elif dataset_id == "gsm8k":
            ds = load_dataset(meta["hf_repo"], meta["hf_config"], split=meta["hf_split"])
            for idx, row in enumerate(ds):
                ans_raw = str(row["answer"])
                final_ans = ans_raw.split("####")[-1].strip().replace(",", "")
                records.append(
                    {
                        "id": f"gsm8k_{idx}",
                        "question": row["question"],
                        "answer": final_ans,
                    }
                )

        if not records:
            raise RuntimeError(f"Downloaded dataset {dataset_id} contained 0 valid records.")

        tmp_path = target_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        tmp_path.replace(target_path)

        sha = compute_file_sha256(target_path)
        now_iso = datetime.now(timezone.utc).astimezone().isoformat()
        with get_db().transaction() as conn:
            conn.execute(
                """
                UPDATE datasets
                SET sha256 = ?, total_items = ?, local_path = ?, is_ready = 1, verified_at = ?
                WHERE dataset_id = ?
                """,
                (sha, len(records), str(target_path), now_iso, dataset_id),
            )
        return target_path

    def load_subset_items(self, dataset_id: str, mode: str = "quick", custom_limit: Optional[int] = None) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Load deterministic fixed subset for Quick / Standard / Full modes (Spec §5.4)."""
        path = self.ensure_dataset_downloaded(dataset_id)
        with open(path, "r", encoding="utf-8") as fh:
            all_items = [json.loads(line) for line in fh if line.strip()]
        ds_row = get_db().query_one("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)) or {}

        mode_clean = mode.lower().strip()
        if custom_limit and custom_limit > 0:
            target_n = min(len(all_items), int(custom_limit))
        elif mode_clean == "quick":
            target_n = min(len(all_items), int(ds_row.get("quick_subset_size") or 12))
        elif mode_clean == "standard":
            target_n = min(len(all_items), int(ds_row.get("standard_subset_size") or 60))
        else:
            mode_clean = "full"
            target_n = len(all_items)

        if target_n < len(all_items):
            # Deterministic stratified/fixed permutation so every model faces identical items
            rng = random.Random(f"atropine_1.0::{dataset_id}::{ds_row.get('version', '1.0')}::{mode_clean}")
            indices = sorted(rng.sample(range(len(all_items)), target_n))
            selected = [all_items[i] for i in indices]
        else:
            selected = all_items

        info = {
            "dataset_id": dataset_id,
            "name": ds_row.get("name", dataset_id),
            "domain": ds_row.get("domain", "knowledge"),
            "version": ds_row.get("version", "1.0.0"),
            "release_tag": ds_row.get("release_tag", ""),
            "metric_name": ds_row.get("metric_name", "accuracy"),
            "sha256": ds_row.get("sha256"),
            "mode": mode_clean,
            "questions_selected": len(selected),
            "dataset_total_items": len(all_items),
            "is_full_official": (mode_clean == "full" and len(selected) == len(all_items)),
        }
        return selected, info

    def import_custom_dataset(
        self,
        dataset_id: str,
        name: str,
        domain: str,
        items: List[Dict[str, Any]],
        license_note: str = "User Custom Dataset",
    ) -> Dict[str, Any]:
        """Import a custom JSON/JSONL dataset (explicitly marked custom so it cannot spoof official MQS)."""
        clean_id = f"custom_{dataset_id.lower().replace(' ', '_')}"
        target_path = self._local_jsonl_path(clean_id, "custom_v1")
        with open(target_path, "w", encoding="utf-8") as fh:
            for idx, item in enumerate(items):
                row = {
                    "id": item.get("id", f"{clean_id}_{idx}"),
                    "question": item.get("question") or item.get("prompt", ""),
                    "options": item.get("options"),
                    "answer": str(item.get("answer") or item.get("expected_answer", "")).strip(),
                }
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

        sha = compute_file_sha256(target_path)
        now_iso = datetime.now(timezone.utc).astimezone().isoformat()
        n = len(items)
        with get_db().transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO datasets(
                    dataset_id, name, domain, framework, version, release_tag, metric_name,
                    license, sha256, total_items, quick_subset_size, standard_subset_size,
                    local_path, is_ready, description, verified_at
                ) VALUES (?, ?, ?, 'custom', 'custom_v1', 'user-custom', 'accuracy', ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    clean_id,
                    f"[Custom] {name}",
                    domain if domain in ("knowledge", "reasoning", "instruction", "coding", "chinese") else "knowledge",
                    license_note,
                    sha,
                    n,
                    min(n, 10),
                    min(n, 50),
                    str(target_path),
                    "用户自定义导入测试集（与官方标准排行榜隔离统计）。",
                    now_iso,
                ),
            )
        return {"dataset_id": clean_id, "total_items": n, "sha256": sha}
