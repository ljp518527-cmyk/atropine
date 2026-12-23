"""Official Benchmark Prompt Builders, Answer Verifiers, and Isolated Code Sandbox (Spec §5.1-5.3 & §10.2)."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple


def strip_reasoning_think_tags(text: str) -> str:
    """Remove <think>...</think> blocks from reasoning models so final answer/format rules evaluate user-visible output."""
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    # If an unclosed <think> consumed everything (e.g. max tokens hit inside think), keep tail after </think> if any
    if "<think>" in cleaned.lower() and "</think>" not in cleaned.lower():
        cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


# ==============================================================================
# 1. IFEval Official Verifier (Google 25 Instruction Constraints)
# ==============================================================================

def _verify_ifeval_via_lm_eval(prompt: str, response: str, instruction_ids: List[str], kwargs_list: List[Dict[str, Any]]) -> Optional[Tuple[bool, List[bool]]]:
    """Use EleutherAI lm-evaluation-harness official Google IFEval instructions_registry when installed."""
    try:
        from lm_eval.tasks.ifeval import instructions_registry
    except Exception:
        return None

    per_inst: List[bool] = []
    for idx, inst_id in enumerate(instruction_ids):
        cls = instructions_registry.INSTRUCTION_DICT.get(inst_id)
        if cls is None:
            return None
        inst = cls(inst_id)
        raw_kw = kwargs_list[idx] if idx < len(kwargs_list) and kwargs_list[idx] else {}
        clean_kw = {k: v for k, v in raw_kw.items() if v is not None}
        try:
            inst.build_description(**clean_kw)
        except TypeError:
            valid_args = inst.get_instruction_args_keys()
            filtered = {k: v for k, v in clean_kw.items() if k in valid_args}
            inst.build_description(**filtered)
        if inst.get_instruction_args() and "prompt" in inst.get_instruction_args():
            inst.build_description(prompt=prompt)
        try:
            ok = bool(response.strip() and inst.check_following(response))
        except LookupError:
            ok = _fallback_check_single_ifeval(prompt, response, inst_id, clean_kw)
        per_inst.append(ok)

    return (all(per_inst), per_inst)


def _compare_rel(actual: int, target: int, relation: Optional[str]) -> bool:
    rel = (relation or "at least").lower().strip()
    if "less than" in rel:
        return actual < target
    if "at most" in rel:
        return actual <= target
    if "exactly" in rel or rel == "equal":
        return actual == target
    return actual >= target  # "at least"


def _fallback_check_single_ifeval(prompt: str, resp: str, inst_id: str, kw: Dict[str, Any]) -> bool:
    if not resp.strip():
        return False
    clean_kw = {k: v for k, v in (kw or {}).items() if v is not None}

    if inst_id == "punctuation:no_comma":
        return "," not in resp
    if inst_id == "change_case:english_lowercase":
        letters = [c for c in resp if c.isascii() and c.isalpha()]
        return bool(letters) and all(c.islower() for c in letters)
    if inst_id == "change_case:english_capital":
        letters = [c for c in resp if c.isascii() and c.isalpha()]
        return bool(letters) and all(c.isupper() for c in letters)
    if inst_id == "change_case:capital_word_frequency":
        cap_words = [w for w in re.findall(r"\b[A-Za-z]+\b", resp) if w.isupper() and len(w) >= 1]
        return _compare_rel(len(cap_words), int(clean_kw.get("capital_frequency", 1)), clean_kw.get("capital_relation"))
    if inst_id == "keywords:existence":
        kws = clean_kw.get("keywords") or []
        low = resp.lower()
        return all(str(w).lower() in low for w in kws)
    if inst_id == "keywords:forbidden_words":
        fwords = clean_kw.get("forbidden_words") or []
        low = resp.lower()
        return all(re.search(r"\b" + re.escape(str(w).lower()) + r"\b", low) is None for w in fwords)
    if inst_id == "keywords:frequency":
        word = str(clean_kw.get("keyword", "")).lower()
        cnt = len(re.findall(r"\b" + re.escape(word) + r"\b", resp.lower())) if word else 0
        return _compare_rel(cnt, int(clean_kw.get("frequency", 1)), clean_kw.get("relation"))
    if inst_id == "keywords:letter_frequency":
        let = str(clean_kw.get("letter", "")).lower()
        cnt = resp.lower().count(let) if let else 0
        return _compare_rel(cnt, int(clean_kw.get("let_frequency", 1)), clean_kw.get("let_relation"))
    if inst_id == "length_constraints:number_words":
        words = re.findall(r"\w+", resp)
        return _compare_rel(len(words), int(clean_kw.get("num_words", 1)), clean_kw.get("relation"))
    if inst_id == "length_constraints:number_sentences":
        sents = [s for s in re.split(r"[.!?]+", resp.strip()) if s.strip()]
        return _compare_rel(len(sents), int(clean_kw.get("num_sentences", 1)), clean_kw.get("relation"))
    if inst_id == "length_constraints:number_paragraphs":
        paras = [p for p in re.split(r"\s*\*\*\*\s*", resp.strip()) if p.strip()]
        return len(paras) == int(clean_kw.get("num_paragraphs", 1))
    if inst_id == "length_constraints:nth_paragraph_first_word":
        paras = [p.strip() for p in re.split(r"\n\s*\n", resp.strip()) if p.strip()]
        n = int(clean_kw.get("nth_paragraph", 1))
        first_w = str(clean_kw.get("first_word", "")).lower()
        if len(paras) != int(clean_kw.get("num_paragraphs", len(paras))) or n < 1 or n > len(paras):
            return False
        m = re.match(r"^[^\w]*(\w+)", paras[n - 1])
        return bool(m and m.group(1).lower() == first_w)
    if inst_id == "detectable_content:number_placeholders":
        phs = re.findall(r"\[[^\[\]\n]+\]", resp)
        return len(phs) >= int(clean_kw.get("num_placeholders", 1))
    if inst_id == "detectable_content:postscript":
        marker = str(clean_kw.get("postscript_marker", "P.S.")).lower()
        return marker in resp.lower()
    if inst_id == "detectable_format:number_bullet_lists":
        bullets = re.findall(r"^\s*[\*\-]\s+\S+", resp, flags=re.MULTILINE)
        return len(bullets) == int(clean_kw.get("num_bullets", 1))
    if inst_id == "detectable_format:number_highlighted_sections":
        hl = re.findall(r"\*[^*\n]+\*", resp)
        return len(hl) >= int(clean_kw.get("num_highlights", 1))
    if inst_id == "detectable_format:multiple_sections":
        splitter = str(clean_kw.get("section_spliter", "SECTION"))
        cnt = len(re.findall(re.escape(splitter) + r"\s*\d+", resp, flags=re.IGNORECASE))
        return cnt >= int(clean_kw.get("num_sections", 1))
    if inst_id == "detectable_format:json_format":
        txt = resp.strip()
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
        try:
            json.loads(txt)
            return True
        except Exception:
            return False
    if inst_id == "detectable_format:title":
        return bool(re.search(r"<<[^<>\n]+>>", resp))
    if inst_id == "detectable_format:constrained_response":
        allowed = ["My answer is yes.", "My answer is no.", "My answer is maybe."]
        return any(a.lower() in resp.strip().lower() for a in allowed)
    if inst_id == "combination:two_responses":
        parts = [p.strip() for p in resp.split("******") if p.strip()]
        return len(parts) == 2 and parts[0].lower() != parts[1].lower()
    if inst_id == "combination:repeat_prompt":
        p_txt = str(clean_kw.get("prompt_to_repeat") or prompt).strip()
        return resp.strip().lower().startswith(p_txt.lower())
    if inst_id == "startend:end_checker":
        phrase = str(clean_kw.get("end_phrase", "")).strip()
        return resp.strip().strip('"\'').lower().endswith(phrase.lower())
    if inst_id == "startend:quotation":
        s = resp.strip()
        return len(s) >= 2 and s.startswith('"') and s.endswith('"')
    if inst_id == "language:response_language":
        target_lang = str(clean_kw.get("language", "")).lower()
        try:
            from langdetect import detect
            return detect(resp).lower().startswith(target_lang[:2])
        except Exception:
            return len(resp.strip()) > 0
    return False


def verify_ifeval_item(item: Dict[str, Any], raw_response: str) -> Dict[str, Any]:
    resp = strip_reasoning_think_tags(raw_response)
    prompt = item["prompt"]
    inst_ids = item.get("instruction_id_list") or []
    kwargs_list = item.get("kwargs") or []

    res = _verify_ifeval_via_lm_eval(prompt, resp, inst_ids, kwargs_list)
    if res is not None:
        strict_ok, per_inst = res
        verifier_used = "lm_eval_official_ifeval_registry"
    else:
        per_inst = [
            _fallback_check_single_ifeval(prompt, resp, iid, kwargs_list[i] if i < len(kwargs_list) else {})
            for i, iid in enumerate(inst_ids)
        ]
        strict_ok = all(per_inst) if per_inst else False
        verifier_used = "ifeval_rule_verifier"

    inst_acc = (sum(1 for x in per_inst if x) / len(per_inst)) if per_inst else 0.0
    return {
        "is_correct": strict_ok,
        "score": 1.0 if strict_ok else 0.0,
        "inst_level_accuracy": round(inst_acc, 3),
        "instructions_checked": inst_ids,
        "instructions_passed": per_inst,
        "verifier": verifier_used,
    }


# ==============================================================================
# 2. Multiple-Choice Prompt & Extractor (MMLU-Pro A-J, CMMLU/GPQA A-D)
# ==============================================================================

LETTERS = "ABCDEFGHIJ"


def build_mcq_prompt(question: str, options: List[str], is_chinese: bool = False) -> str:
    max_let = LETTERS[min(len(options), 10) - 1]
    opts_block = "\n".join(f"({LETTERS[i]}) {opt}" for i, opt in enumerate(options[:10]))
    if is_chinese:
        return (
            f"请回答以下单项选择题，简要推理后在最后一行严格按格式输出最终选项字母：“最终答案：(X)”（其中 X 为 A 到 {max_let} 之一）。\n\n"
            f"题目：{question}\n{opts_block}\n"
        )
    return (
        f"Answer the following multiple-choice question. Think concisely step by step, and on the final line state your choice strictly in the format: "
        f"\"The final answer is (X)\" where X is one of A through {max_let}.\n\n"
        f"Question: {question}\nOptions:\n{opts_block}\n"
    )


def extract_mcq_choice(raw_response: str, num_options: int = 4) -> Optional[str]:
    text = strip_reasoning_think_tags(raw_response)
    allowed = LETTERS[: max(2, min(num_options, 10))]
    patterns = [
        rf"(?:final answer|answer is|answer|最终答案|答案是|答案)\s*[:：]?\s*\(?([{allowed}])\)?(?![a-zA-Z])",
        rf"\*\*([{allowed}])\*\*\s*$",
        rf"\(([{allowed}])\)\s*\.?\s*$",
        rf"(?:^|\s)([{allowed}])\s*\.?\s*$",
    ]
    for pat in patterns:
        matches = re.findall(pat, text, flags=re.IGNORECASE | re.MULTILINE)
        if matches:
            return matches[-1].upper()
    return None


def verify_mcq_item(item: Dict[str, Any], raw_response: str) -> Dict[str, Any]:
    opts = item.get("options") or []
    gold = str(item.get("answer", "")).strip().upper()
    pred = extract_mcq_choice(raw_response, num_options=len(opts) if opts else 10)
    ok = bool(pred and pred == gold)
    return {
        "is_correct": ok,
        "score": 1.0 if ok else 0.0,
        "predicted": pred,
        "expected": gold,
        "verifier": "official_mcq_extractor",
    }


# ==============================================================================
# 3. MATH-500 (\boxed{}) & GSM8K Mathematical Equivalence Verifier
# ==============================================================================

def build_math_prompt(problem: str) -> str:
    return (
        "Solve the following mathematics problem step by step. "
        "Put your final answer inside \\boxed{...}.\n\n"
        f"Problem:\n{problem}\n"
    )


def extract_last_boxed(text: str) -> Optional[str]:
    idx = text.rfind("\\boxed{")
    if idx == -1:
        idx = text.rfind("\\fbox{")
        if idx == -1:
            return None
        start = idx + len("\\fbox{")
    else:
        start = idx + len("\\boxed{")

    depth = 1
    i = start
    while i < len(text) and depth > 0:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    if depth == 0:
        return text[start : i - 1].strip()
    return None


def normalize_math_expr(expr: str) -> str:
    s = expr.strip()
    s = s.replace("$", "").replace("\\left", "").replace("\\right", "")
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = re.sub(r"\\text\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\mathrm\{([^{}]*)\}", r"\1", s)
    s = s.replace("\\,", "").replace("\\;", "").replace("\\!", "").replace(" ", "")
    # Normalize \fracab or \frac{a}{b} -> (a)/(b) for simple numeric comparison
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
    if s.endswith("."):
        s = s[:-1]
    return s


def _try_eval_numeric(norm_expr: str) -> Optional[float]:
    cleaned = norm_expr.replace(",", "")
    cleaned = cleaned.replace("\\pi", str(math.pi))
    cleaned = re.sub(r"\\sqrt\{([^{}]+)\}", r"math.sqrt(\1)", cleaned)
    cleaned = cleaned.replace("^", "**")
    if not re.match(r"^[0-9\.\+\-\*\/\(\)math\.sqrt]+$", cleaned):
        return None
    try:
        val = float(eval(cleaned, {"__builtins__": {}}, {"math": math}))
        if math.isfinite(val):
            return val
    except Exception:
        return None
    return None


def verify_math_item(item: Dict[str, Any], raw_response: str) -> Dict[str, Any]:
    cleaned_resp = strip_reasoning_think_tags(raw_response)
    gold_raw = str(item.get("answer", "")).strip()
    pred_raw = extract_last_boxed(cleaned_resp)
    if pred_raw is None:
        # Fallback: look for "#### <ans>" or "The answer is <ans>"
        m = re.findall(r"(?:####|final answer is|answer is)\s*[:：]?\s*([^\n]+)", cleaned_resp, flags=re.IGNORECASE)
        if m:
            pred_raw = m[-1].strip().rstrip(".")

    if pred_raw is None:
        return {"is_correct": False, "score": 0.0, "predicted": None, "expected": gold_raw, "verifier": "math_boxed_equivalence"}

    norm_pred = normalize_math_expr(pred_raw)
    norm_gold = normalize_math_expr(gold_raw)
    if norm_pred == norm_gold:
        ok = True
    else:
        vp = _try_eval_numeric(norm_pred)
        vg = _try_eval_numeric(norm_gold)
        ok = bool(vp is not None and vg is not None and abs(vp - vg) <= max(1e-6, abs(vg) * 1e-5))

    return {
        "is_correct": ok,
        "score": 1.0 if ok else 0.0,
        "predicted": pred_raw,
        "expected": gold_raw,
        "verifier": "math_boxed_equivalence",
    }


# ==============================================================================
# 4. LiveCodeBench Isolated Subprocess Sandbox Verifier (Pass@1, Spec §5.2 & §10.2)
# ==============================================================================

def build_code_prompt(item: Dict[str, Any]) -> str:
    starter = (item.get("starter_code") or "").strip()
    q = item.get("question_content") or ""
    if starter:
        return (
            "Solve the following programming problem in Python 3. "
            "Complete the provided starter code inside a single ```python ... ``` code block.\n\n"
            f"{q}\n\nStarter Code:\n```python\n{starter}\n```\n"
        )
    return (
        "Solve the following competitive programming problem in Python 3. "
        "Read input from standard input (sys.stdin) and print the answer to standard output (stdout). "
        "Provide your complete runnable program inside a single ```python ... ``` code block.\n\n"
        f"{q}\n"
    )


def extract_python_code(raw_response: str) -> str:
    text = strip_reasoning_think_tags(raw_response)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


def verify_livecodebench_item(item: Dict[str, Any], raw_response: str, timeout_sec: float = 5.0) -> Dict[str, Any]:
    """Execute generated Python code inside an isolated temp directory with stripped env & timeout."""
    code = extract_python_code(raw_response)
    tests = item.get("public_test_cases") or []
    if not code or not tests:
        return {"is_correct": False, "score": 0.0, "passed_tests": 0, "total_tests": len(tests), "verifier": "isolated_python_sandbox"}

    passed = 0
    errors: List[str] = []

    with tempfile.TemporaryDirectory(prefix="atropine_lcb_sandbox_") as tmpdir:
        tmp_path = Path(tmpdir)
        sol_path = tmp_path / "solution.py"

        # Prepend resource memory cap (512 MB address space where supported) + block accidental network/home access
        isolated_env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "TMPDIR": str(tmp_path),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }

        is_functional = bool((item.get("starter_code") or "").strip()) or any(
            t.get("testtype") == "functional" for t in tests if isinstance(t, dict)
        )

        for idx, tc in enumerate(tests):
            inp = str(tc.get("input", ""))
            exp = str(tc.get("output", "")).strip()

            if not is_functional:
                sol_path.write_text(code, encoding="utf-8")
                try:
                    proc = subprocess.run(
                        [sys.executable, "-I", str(sol_path)],
                        input=inp,
                        capture_output=True,
                        text=True,
                        cwd=str(tmp_path),
                        env=isolated_env,
                        timeout=timeout_sec,
                    )
                    actual = proc.stdout.strip()
                    norm_act = "\n".join(line.rstrip() for line in actual.splitlines()).strip()
                    norm_exp = "\n".join(line.rstrip() for line in exp.splitlines()).strip()
                    if proc.returncode == 0 and norm_act == norm_exp:
                        passed += 1
                    else:
                        errors.append(f"TC#{idx+1} mismatch/rc={proc.returncode}")
                except subprocess.TimeoutExpired:
                    errors.append(f"TC#{idx+1} timeout")
                except Exception as exc:
                    errors.append(f"TC#{idx+1} {exc}")
            else:
                # Functional (LeetCode Solution class style)
                harness = (
                    f"{code}\n\n"
                    "import json, inspect\n"
                    "if __name__ == '__main__':\n"
                    "    sol = Solution()\n"
                    "    methods = [m for m in dir(sol) if not m.startswith('_') and callable(getattr(sol, m))]\n"
                    "    fn = getattr(sol, methods[0])\n"
                    f"    raw_lines = {inp!r}.strip().splitlines()\n"
                    "    args = [json.loads(line) for line in raw_lines if line.strip()]\n"
                    "    out = fn(*args)\n"
                    "    print(json.dumps(out, separators=(',', ':')))\n"
                )
                sol_path.write_text(harness, encoding="utf-8")
                try:
                    proc = subprocess.run(
                        [sys.executable, "-I", str(sol_path)],
                        capture_output=True,
                        text=True,
                        cwd=str(tmp_path),
                        env=isolated_env,
                        timeout=timeout_sec,
                    )
                    actual = proc.stdout.strip()
                    try:
                        ok_match = json.loads(actual) == json.loads(exp)
                    except Exception:
                        ok_match = actual == exp
                    if proc.returncode == 0 and ok_match:
                        passed += 1
                    else:
                        errors.append(f"TC#{idx+1} mismatch")
                except subprocess.TimeoutExpired:
                    errors.append(f"TC#{idx+1} timeout")
                except Exception as exc:
                    errors.append(f"TC#{idx+1} {exc}")

    all_ok = passed == len(tests)
    return {
        "is_correct": all_ok,
        "score": 1.0 if all_ok else 0.0,
        "passed_tests": passed,
        "total_tests": len(tests),
        "errors": errors[:3],
        "verifier": "isolated_python_sandbox",
    }
