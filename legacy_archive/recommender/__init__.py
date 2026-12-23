# Atropine 阿托品 - 推荐引擎模块

"""
recommender/ - AI 模型推荐与部署建议系统

提供：
- 综合评分算法（效果×α + 效率×β）
- 场景偏好匹配（速度优先/质量优先/平衡/低显存）
- 硬件约束评估与部署建议生成
- 多模型排序与对比分析
"""

from .scoring_engine import ScoringEngine, ScoreWeights, ScenarioConfig
from .recommendation import RecommendationEngine, ModelRanking, DeploymentAdvice


__all__ = [
    "ScoringEngine",
    "ScoreWeights",
    "ScenarioConfig",
    "RecommendationEngine",
    "ModelRanking",
    "DeploymentAdvice"
]
