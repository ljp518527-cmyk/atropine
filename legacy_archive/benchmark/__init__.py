# Atropine 阿托品 - 评测引擎模块

"""
benchmark/ - AI 模型评测引擎

提供：
- 测试集加载器（内置 + 自定义）
- 批量评测调度器
- 结果记录与存储
"""

from .testset_loader import TestSetLoader, TestItem, TestSetConfig
from .evaluation_runner import EvaluationRunner, BenchmarkResult
from .scorers.base_scorer import BaseScorer
from .scorers.literal_match_scorer import LiteralMatchScorer
from .scorers.llm_as_judge_scorer import LLMAsJudgeScorer

__all__ = [
    "TestSetLoader",
    "TestItem",
    "TestSetConfig",
    "EvaluationRunner",
    "BenchmarkResult",
    "BaseScorer",
    "LiteralMatchScorer",
    "LLMAsJudgeScorer"
]
