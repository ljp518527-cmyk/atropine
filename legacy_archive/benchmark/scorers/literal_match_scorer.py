# Atropine 阿托品 - 字面匹配评分器

"""
literal_match_scorer.py - 基于字面匹配的评分器

适用于有明确参考答案的题目，如：
- MMLU 选择题
- GSM8K 数学题（数值答案）
- IFEval 特定约束检查
"""

import re
from typing import Dict, Any
from dataclasses import dataclass

from .base_scorer import BaseScorer, ScoreResult


@dataclass
class LiteralMatchConfig:
    """字面匹配评分配置"""
    case_sensitive: bool = False        # 是否区分大小写
    normalize_spaces: bool = True       # 是否规范化空格
    trim_whitespace: bool = True        # 是否修剪首尾空白
    allow_partial_match: bool = False   # 是否允许部分匹配
    ignore_punctuation: bool = False    # 是否忽略标点符号


class LiteralMatchScorer(BaseScorer):
    """字面匹配评分器

    实现多种精确匹配策略：
    1. Exact Match (EM) - 完全匹配
    2. Partial Match - 部分匹配（包含关键词）
    3. Regex Match - 正则表达式匹配
    4. Numeric Match - 数值近似匹配

    示例用法：
        scorer = LiteralMatchScorer()

        # 完全匹配
        result = scorer.score("Alice", "alice")  # case_insensitive=True

        # 数值匹配
        result = scorer.score("3.14", "3.14159")  # numeric_match=True

        # 关键词检查
        result = scorer.score("AI is great.", "AI must appear")
        # 检查 predicted 是否包含期望的关键词
    """

    name = "literal_match"

    def __init__(self, config: LiteralMatchConfig = None):
        self.config = config or LiteralMatchConfig()

    def score(self, predicted: str, expected: str) -> ScoreResult:
        """
        执行字面匹配评分

        Args:
            predicted: 模型生成的答案
            expected: 期望的答案或评分规则

        Returns:
            ScoreResult: 评分结果
        """
        question_id = predicted[:20] + "..." if len(predicted) > 20 else predicted
        question_id = f"score_{id(predicted)}"

        # 尝试不同的匹配策略
        score = 0.0
        explanation = ""

        # 策略 1: 完全匹配
        if self._try_exact_match(predicted, expected):
            score = 1.0
            explanation = "完全匹配"
        # 策略 2: 数值匹配
        elif self._try_numeric_match(predicted, expected):
            score = 1.0
            explanation = "数值匹配"
        # 策略 3: 部分匹配/关键词检查
        elif self._try_partial_match(predicted, expected):
            score = 0.5
            explanation = "部分匹配"
        # 策略 4: 正则表达式匹配
        elif self._try_regex_match(predicted, expected):
            score = 1.0
            explanation = "正则匹配成功"
        # 策略 5: 指令遵循检查（IFEval）
        elif self._try_instruction_check(predicted, expected):
            score = self._evaluate_instruction_following(predicted, expected)
            explanation = f"指令遵循得分：{score:.2f}"
        else:
            score = 0.0
            explanation = "无匹配"

        return ScoreResult(
            question_id=question_id,
            score=score,
            normalized_score=self._normalize_score(score),
            is_correct=score >= 0.9,
            explanation=explanation
        )

    def _try_exact_match(self, predicted: str, expected: str) -> bool:
        """尝试完全匹配"""
        if not expected:
            return False

        pred = self._prepare_text(predicted)
        exp = self._prepare_text(expected)

        return pred == exp

    def _try_numeric_match(self, predicted: str, expected: str) -> bool:
        """尝试数值匹配（考虑浮点精度）"""
        try:
            pred_num = float(self._extract_number(predicted))
            exp_num = float(self._extract_number(expected))

            # 允许 1% 的误差
            if exp_num != 0:
                tolerance = abs(exp_num * 0.01)
            else:
                tolerance = 0.01

            return abs(pred_num - exp_num) <= tolerance

        except (ValueError, TypeError):
            return False

    def _try_partial_match(self, predicted: str, expected: str) -> bool:
        """尝试部分匹配（关键词检查）"""
        if not expected:
            return False

        pred = self._prepare_text(predicted)
        exp = self._prepare_text(expected)

        # 检查关键词是否存在
        keywords = [word for word in exp.split() if len(word) > 3]

        if not keywords:
            return False

        matched_keywords = sum(1 for kw in keywords if kw in pred)
        match_ratio = matched_keywords / len(keywords)

        return match_ratio >= 0.5

    def _try_regex_match(self, predicted: str, expected: str) -> bool:
        """尝试正则表达式匹配"""
        if not expected:
            return False

        # 如果 expected 看起来像正则表达式
        if any(c in expected for c in ['[', ']', '*', '+', '?', '{', '}']):
            try:
                return bool(re.search(expected, predicted, re.IGNORECASE))
            except re.error:
                pass

        return False

    def _try_instruction_check(self, predicted: str, expected: str) -> bool:
        """判断是否是 IFEval 类型的指令检查"""
        # 检查 expected 是否包含指令约束关键词
        instruction_keywords = [
            "should appear", "must end", "at least", "exactly",
            "number of times", "include", "use", "format"
        ]

        return any(kw in expected.lower() for kw in instruction_keywords)

    def _evaluate_instruction_following(self, predicted: str, expected: str) -> float:
        """评估指令遵循程度（0-1 之间的分数）"""
        constraints = self._parse_constraints(expected)
        satisfied_count = 0

        for constraint in constraints:
            if self._check_constraint(predicted, constraint):
                satisfied_count += 1

        total_constraints = len(constraints) if constraints else 1
        return min(satisfied_count / total_constraints, 1.0)

    def _parse_constraints(self, instruction: str) -> list:
        """从指令中解析约束条件"""
        constraints = []

        # 数字约束
        import re
        count_matches = re.findall(r'exactly (\d+)', instruction.lower())
        for num in count_matches:
            constraints.append(f"count={num}")

        suffix_matches = re.findall(r'end with ["\']?([^"\']+)["\']?', instruction.lower())
        for suffix in suffix_matches:
            constraints.append(f"suffix={suffix}")

        min_matches = re.findall(r'(?:at\s*least\s*)?(\d+)\s+(?:items?|times?|words?)', instruction.lower())
        for num in min_matches:
            constraints.append(f"min_count={num}")

        return constraints if constraints else ["default"]

    def _check_constraint(self, response: str, constraint: str) -> bool:
        """检查响应是否满足约束"""
        if constraint.startswith("count="):
            target_count = int(constraint[6:])
            keyword = self._detect_keyword(response)
            actual_count = response.lower().count(keyword)
            return actual_count == target_count

        elif constraint.startswith("suffix="):
            suffix = constraint[7:].strip('"')
            return response.strip().endswith(suffix)

        elif constraint.startswith("min_count="):
            min_count = int(constraint[10:])
            words = response.split()
            return len(words) >= min_count

        return True

    def _detect_keyword(self, text: str) -> str:
        """检测文本中需要计数的关键词"""
        # 简单启发式：返回最短单词或最常见单词
        words = re.findall(r'\b\w+\b', text.lower())
        if not words:
            return ""
        return min(set(words), key=len) if len(set(words)) <= 5 else words[0]

    def _prepare_text(self, text: str) -> str:
        """准备文本用于比较"""
        if self.config.trim_whitespace:
            text = text.strip()

        if self.config.normalize_spaces:
            text = re.sub(r'\s+', ' ', text)

        if not self.config.case_sensitive:
            text = text.lower()

        if self.config.ignore_punctuation:
            text = re.sub(r'[^\w\s]', '', text)

        return text

    def _extract_number(self, text: str) -> str:
        """从文本中提取数字"""
        import re
        match = re.search(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', text)
        return match.group(0) if match else "0"


if __name__ == "__main__":
    print("测试字面匹配评分器")
    print("=" * 50)

    scorer = LiteralMatchScorer()

    # 测试 1: 完全匹配
    print("\n【测试 1: 完全匹配】")
    result = scorer.score("Alice", "Alice")
    print(f"预测：Alice, 期望：Alice")
    print(f"得分：{result.normalized_score}, 正确：{result.is_correct}")

    # 测试 2: 数值匹配
    print("\n【测试 2: 数值匹配】")
    result = scorer.score("3.14", "3.14159")
    print(f"预测：3.14, 期望：3.14159")
    print(f"得分：{result.normalized_score}")

    # 测试 3: IFEval 指令检查
    print("\n【测试 3: IFEval 指令检查】")
    instruction = "The word 'hello' should appear exactly 3 times."
    response = "hello hello hello world"
    result = scorer.score(response, instruction)
    print(f"响应：{response}")
    print(f"指令：{instruction}")
    print(f"得分：{result.normalized_score}, 解释：{result.explanation}")
