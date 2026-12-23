# Atropine 阿托品 - 评分器基类

"""
base_scorer.py - 评分器抽象接口

所有评分器必须继承此类并实现 score() 方法
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass, field


@dataclass
class ScoreResult:
    """单个题目的评分结果"""
    question_id: str                      # 题目 ID
    score: float = 0.0                    # 得分 (0-1)
    normalized_score: float = 0.0         # 归一化得分 (0-100)
    details: Dict[str, Any] = field(default_factory=dict)  # 详细评分信息
    is_correct: bool = False              # 是否正确
    explanation: str = ""                 # 评分解释（可选）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question_id": self.question_id,
            "score": self.score,
            "normalized_score": self.normalized_score,
            "is_correct": self.is_correct,
            "explanation": self.explanation,
            "details": self.details
        }


class BaseScorer(ABC):
    """评分器抽象基类

    所有评分器必须实现：
    - score(predicted: str, expected: str) -> ScoreResult
    """

    name: str = "base"

    @abstractmethod
    def score(self, predicted: str, expected: str) -> ScoreResult:
        """
        对预测答案进行评分

        Args:
            predicted: 模型生成的答案
            expected: 期望的参考答案

        Returns:
            ScoreResult: 评分结果
        """
        pass

    def batch_score(self, predictions: Dict[str, str],
                   expectations: Dict[str, str]) -> Dict[str, ScoreResult]:
        """
        批量评分

        Args:
            predictions: {question_id: predicted_answer}
            expectations: {question_id: expected_answer}

        Returns:
            Dict[str, ScoreResult]: {question_id: ScoreResult}
        """
        results = {}

        for qid in predictions.keys():
            pred = predictions.get(qid, "")
            exp = expectations.get(qid, "")

            result = self.score(pred, exp)
            results[qid] = result

        return results

    def _normalize_score(self, score: float) -> float:
        """将分数归一化到 0-100 范围"""
        return round(score * 100, 2)

    def _check_exact_match(self, predicted: str, expected: str) -> bool:
        """检查字面完全匹配"""
        pred_clean = self._clean_text(predicted)
        exp_clean = self._clean_text(expected)
        return pred_clean == exp_clean

    def _clean_text(self, text: str) -> str:
        """清理文本用于比较"""
        text = text.lower().strip()
        # 移除多余空格
        import re
        text = re.sub(r'\s+', ' ', text)
        return text


if __name__ == "__main__":
    print("测试评分器基类加载")
