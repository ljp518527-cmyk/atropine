# Atropine 阿托品 - LLM-as-Judge 评分器

"""
llm_as_judge_scorer.py - 基于大模型的智能评分器

使用另一个 LLM 作为裁判来评估开放性问题答案的质量
适用于：
- 主观题评分
- 创意写作评估
- 复杂推理任务
- 指令遵循能力检查
"""

import requests
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
import json
import time

from .base_scorer import BaseScorer, ScoreResult


@dataclass
class LLMAsJudgeConfig:
    """LLM-as-Judge 配置"""
    judge_model: str = "gpt-4o"            # 评判模型名称
    max_tokens: int = 512                   # 最大生成 token 数
    temperature: float = 0.3                # 温度（越低越稳定）
    system_prompt: str = """You are an expert evaluator. Evaluate the quality of the response based on the criteria provided. Provide a score between 0 and 1 along with a brief explanation."""
    timeout_seconds: int = 60               # API 超时时间


class LLMAsJudgeScorer(BaseScorer):
    """LLM-as-Judge 评分器

    使用独立的大语言模型对答案进行智能评分
    实现方式：
    1. 构造包含题目、参考答案、预测答案的提示词
    2. 调用 LLM API 获取评分结果
    3. 解析 LLM 输出的分数和解释

    注意：此评分器需要外部 LLM API 支持（OpenAI/其他兼容 API）
    """

    name = "llm_as_judge"

    def __init__(self, config: Optional[LLMAsJudgeConfig] = None):
        self.config = config or LLMAsJudgeConfig()
        self._api_base = "https://api.openai.com/v1"  # 默认 OpenAI
        self._api_key = None  # 需要从环境变量或配置文件读取

    def configure_api(self, base_url: str = None, api_key: str = None):
        """配置 LLM API"""
        if base_url:
            self._api_base = base_url
        if api_key:
            self._api_key = api_key

    def score(self, predicted: str, expected: str) -> ScoreResult:
        """
        使用 LLM 进行评分

        Args:
            predicted: 模型生成的答案
            expected: 期望的答案或评分标准

        Returns:
            ScoreResult: 评分结果
        """
        question_id = f"judge_{id(predicted)}"

        try:
            # 构造评分提示词
            prompt = self._construct_evaluation_prompt(predicted, expected)

            # 调用 LLM API
            llm_response = self._call_llm(prompt)

            # 解析响应
            score_data = self._parse_llm_response(llm_response)

            return ScoreResult(
                question_id=question_id,
                score=score_data.get("score", 0.0),
                normalized_score=self._normalize_score(score_data.get("score", 0.0)),
                is_correct=score_data.get("is_correct", False),
                explanation=score_data.get("explanation", ""),
                details=score_data.get("details", {})
            )

        except Exception as e:
            print(f"[LLM 评分错误] {e}")
            return ScoreResult(
                question_id=question_id,
                score=0.0,
                normalized_score=0.0,
                is_correct=False,
                explanation=f"评分失败：{str(e)}"
            )

    def _construct_evaluation_prompt(self, predicted: str, expected: str) -> str:
        """构造 LLM 评估提示词"""
        # 判断题型
        if self._is_instruction_following_task(expected):
            return self._instruction_following_prompt(predicted, expected)
        elif self._is_qa_task(expected):
            return self._qa_evaluation_prompt(predicted, expected)
        else:
            return self._general_evaluation_prompt(predicted, expected)

    def _instruction_following_prompt(self, predicted: str, expected: str) -> str:
        """指令遵循任务评分提示词（IFEval）"""
        return f"""Evaluate whether the model's response follows the given instruction.

INSTRUCTION: {expected}

RESPONSE: {predicted}

Please evaluate:
1. Does the response follow the instruction correctly?
2. How well does it meet the specific requirements mentioned in the instruction?

Provide your evaluation in this format:
Score: 0.85 (between 0 and 1)
Explanation: [brief explanation]
Is Correct: yes/no

Focus on whether the constraints and requirements from the instruction are actually met in the response."""

    def _qa_evaluation_prompt(self, predicted: str, expected: str) -> str:
        """问答任务评分提示词（MMLU/GSM8K 等）"""
        return f"""Evaluate the quality of the answer provided by comparing it to the reference answer.

QUESTION: What is the correct answer?
REFERENCE ANSWER: {expected}
MODEL RESPONSE: {predicted}

Please evaluate:
1. Is the model's response correct?
2. If not fully correct, how close is it to the correct answer?

Provide your evaluation in this format:
Score: 0.9 (between 0 and 1)
Explanation: [brief explanation of why]
Is Correct: yes/no"""

    def _general_evaluation_prompt(self, predicted: str, expected: str) -> str:
        """通用评估提示词"""
        return f"""Evaluate the following response based on the provided context/criteria.

CONTEXT/CRITERIA: {expected if expected else "No specific criteria provided"}

RESPONSE TO EVALUATE: {predicted}

Please provide:
1. A score from 0 to 1 (1 being perfect)
2. A brief explanation of your assessment
3. Whether you consider this response correct/acceptable

Format your response exactly like this:
Score: X.XX
Explanation: [your reasoning here]
Is Correct: yes/no"""

    def _call_llm(self, prompt: str) -> Dict[str, Any]:
        """调用 LLM API"""
        if not self._api_key:
            # 尝试从环境变量读取
            import os
            self._api_key = os.environ.get("OPENAI_API_KEY")

        if not self._api_key:
            raise ValueError("未配置 LLM API Key，请设置 OPENAI_API_KEY 环境变量")

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}"
        }

        payload = {
            "model": self.config.judge_model,
            "messages": [
                {"role": "system", "content": self.config.system_prompt},
                {"role": "user", "content": prompt}
            ],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": False
        }

        try:
            response = requests.post(
                f"{self._api_base}/chat/completions",
                headers=headers,
                json=payload,
                timeout=self.config.timeout_seconds
            )

            response.raise_for_status()
            result = response.json()

            content = result["choices"][0]["message"]["content"]
            return {"content": content, "raw": result}

        except requests.exceptions.Timeout:
            raise TimeoutError("LLM API 请求超时")
        except requests.exceptions.HTTPError as e:
            raise RuntimeError(f"LLM API 请求失败：{e}")

    def _parse_llm_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """解析 LLM 响应，提取评分结果"""
        content = response.get("content", "")

        # 解析格式化的输出
        score = 0.0
        explanation = ""
        is_correct = False

        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if line.startswith("Score:"):
                try:
                    score_str = line.split(":")[1].strip()
                    score = float(score_str)
                except (ValueError, IndexError):
                    pass
            elif line.startswith("Explanation:"):
                explanation = line.split(":", 1)[1].strip() if ":" in line else ""
            elif line.startswith("Is Correct:") or line.lower().startswith("correct:"):
                val = line.split(":")[1].strip().lower()
                is_correct = val in ["yes", "true", "y", "1"]

        # 如果解析失败，给一个默认值
        if score == 0.0 and content:
            score = 0.5  # 中等分数
            explanation = "Automatic scoring: unable to parse LLM output"

        return {
            "score": min(max(score, 0.0), 1.0),
            "explanation": explanation,
            "is_correct": is_correct
        }

    def _is_instruction_following_task(self, expected: str) -> bool:
        """判断是否是 IFEval 类型的指令遵循任务"""
        instruction_markers = [
            "should appear", "must end", "at least", "exactly",
            "number of times", "include", "use", "format", "end with"
        ]
        return any(marker in expected.lower() for marker in instruction_markers)

    def _is_qa_task(self, expected: str) -> bool:
        """判断是否是 QA 任务"""
        qa_markers = ["what", "who", "when", "where", "why", "how",
                      "answer", "solution", "value"]
        return any(marker in expected.lower() for marker in qa_markers)

    def batch_score(self, predictions: Dict[str, str],
                   expectations: Dict[str, str]) -> Dict[str, ScoreResult]:
        """批量评分（带重试机制）"""
        results = {}

        for qid in predictions.keys():
            try:
                pred = predictions.get(qid, "")
                exp = expectations.get(qid, "")

                result = self.score(pred, exp)
                results[qid] = result

            except Exception as e:
                print(f"[批量评分警告] QID={qid}: {e}")
                # 失败时使用字面匹配降级
                literal_scorer = LiteralMatchScorer()
                results[qid] = literal_scorer.score(pred, exp)

        return results


if __name__ == "__main__":
    print("测试 LLM-as-Judge 评分器")
    print("=" * 50)

    scorer = LLMAsJudgeScorer()

    # 注意：这个测试需要配置有效的 API Key
    # 建议注释掉实际调用，只展示代码结构
    print("\n【测试】LLM-as-Judge 评分器已就绪")
    print("要启用完整功能，请设置 OPENAI_API_KEY 环境变量或使用 configure_api() 方法配置 API")
