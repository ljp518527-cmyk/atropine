# Atropine 阿托品 - 推荐与部署建议生成器

"""
recommendation.py - 模型推荐与部署建议生成

基于综合评分和硬件约束，为每个场景推荐最优模型并生成部署建议。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
import json


@dataclass
class DeploymentAdvice:
    """单个模型的部署建议"""
    model_name: str                        # 模型名称
    compatibility_status: str              # compatible/warning/incompatible
    recommendations: List[str] = field(default_factory=list)  # 具体建议
    estimated_vram_mb: int = 0             # 估算显存占用 (MB)
    estimated_ram_gb: float = 0.0          # 估算内存占用 (GB)
    quantization_suggestions: List[str] = field(default_factory=list)  # 量化建议

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "compatibility_status": self.compatibility_status,
            "recommendations": self.recommendations,
            "estimated_vram_mb": self.estimated_vram_mb,
            "estimated_ram_gb": self.estimated_ram_gb,
            "quantization_suggestions": self.quantization_suggestions
        }


@dataclass
class ModelRanking:
    """模型排序结果"""
    rank: int                              # 排名
    model_name: str                        # 模型名称
    comprehensive_score: float             # 综合得分 (0-100)
    effect_score: float                    # 效果得分 (0-100)
    efficiency_score: float                # 效率得分 (0-100)
    reason: str                            # 推荐理由
    deployment_advice: Optional[DeploymentAdvice] = None  # 部署建议

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "model_name": self.model_name,
            "comprehensive_score": round(self.comprehensive_score, 2),
            "effect_score": round(self.effect_score, 2),
            "efficiency_score": round(self.efficiency_score, 2),
            "reason": self.reason,
            "deployment_advice": self.deployment_advice.to_dict() if self.deployment_advice else None
        }


@dataclass
class RecommendationReport:
    """完整推荐报告"""
    scenario: str                          # 场景类型
    hardware_summary: Dict[str, Any]       # 硬件摘要
    models_evaluated: int                  # 已评测模型数量
    rankings: List[ModelRanking]           # 模型排序列表
    top_recommendation: ModelRanking       # 首选推荐
    summary: str                           # 总结建议

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario": self.scenario,
            "hardware_summary": self.hardware_summary,
            "models_evaluated": self.models_evaluated,
            "rankings": [r.to_dict() for r in self.rankings],
            "top_recommendation": self.top_recommendation.to_dict(),
            "summary": self.summary
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


class RecommendationEngine:
    """推荐引擎

    根据硬件配置、场景偏好和模型评测结果，生成模型推荐报告和部署建议。

    示例用法：
        engine = RecommendationEngine()

        report = engine.generate(
            models=model_list,
            hardware_profile=hardware,
            scenario="balanced"
        )

        print(report.top_recommendation.reason)
        print(report.summary)
    """

    SCENARIO_NAMES = {
        "speed": "速度优先",
        "quality": "质量优先",
        "balanced": "平衡模式",
        "memory": "低显存优先"
    }

    def generate(self,
                models: List[Any],  # ModelPerformanceProfile 列表
                hardware: Any,      # HardwareProfile
                scenario: str = "balanced") -> RecommendationReport:
        """
        生成推荐报告

        Args:
            models: 模型列表（需包含 benchmark_results）
            hardware: 硬件配置文件
            scenario: 场景偏好 (speed/quality/balanced/memory)

        Returns:
            RecommendationReport: 推荐报告
        """
        from recommender.scoring_engine import ScenarioConfig

        # 获取场景配置
        config = ScenarioConfig.from_scenario(scenario)
        scenario_display = self.SCENARIO_NAMES.get(scenario, scenario)

        # 准备硬件摘要
        hw_summary = hardware.to_dict() if hasattr(hardware, 'to_dict') else {"unknown": True}

        # 计算每个模型的得分
        rankings = []
        all_scores = {}

        for i, model in enumerate(models):
            # 计算综合得分（如果还未计算）
            if not hasattr(model, 'comprehensive_score') or model.comprehensive_score == 0.0:
                model.calculate_comprehensive_score(config)

            score = model.comprehensive_score * 100  # Convert to 0-100
            effect = model.effect_score * 100
            efficiency = model.efficiency_score * 100

            # 生成推荐理由
            reason = self._generate_rank_reason(model, i, hardware)

            # 生成部署建议
            advice = self._generate_deployment_advice(model, hardware)

            ranking = ModelRanking(
                rank=i + 1,
                model_name=model.model_name,
                comprehensive_score=score,
                effect_score=effect,
                efficiency_score=efficiency,
                reason=reason,
                deployment_advice=advice
            )

            rankings.append(ranking)
            all_scores[model.model_name] = score

        # 排序（按综合得分降序）
        rankings.sort(key=lambda r: r.comprehensive_score, reverse=True)

        # 重新分配排名
        for i, r in enumerate(rankings):
            r.rank = i + 1

        # 获取首选推荐
        top_recommendation = rankings[0] if rankings else None

        # 生成总结
        summary = self._generate_summary(top_recommendation, rankings, hw_summary, scenario)

        return RecommendationReport(
            scenario=scenario_display,
            hardware_summary=hw_summary,
            models_evaluated=len(models),
            rankings=rankings,
            top_recommendation=top_recommendation,
            summary=summary
        )

    def _generate_rank_reason(self, model: Any, index: int, hardware: Any) -> str:
        """生成排名理由"""
        reasons = []

        # 兼容性检查
        if hasattr(model, 'is_compatible_with_hardware'):
            is_compat = model.is_compatible_with_hardware(hardware)
            if not is_compat:
                reasons.append(f"⚠️ 显存不足 ({model.min_vram_mb}MB > {hardware.gpu_memory_mb}MB)")
            elif model.min_vram_mb > hardware.gpu_memory_mb * 0.9:
                reasons.append("🔶 显存紧张")
            else:
                reasons.append("✅ 显存充足")
        else:
            reasons.append("ℹ️ 兼容性未评估")

        # 性能特点
        if model.efficiency_score > 0.85:
            reasons.append(f"⚡ 极速响应 ({model.efficiency_score*100:.0f}/100)")
        elif model.efficiency_score < 0.4:
            reasons.append("🐢 速度较慢")

        if model.effect_score > 0.85:
            reasons.append(f"🎯 高精度 ({model.effect_score*100:.0f}/100)")
        elif model.effect_score < 0.5:
            reasons.append("📉 精度一般")

        # 参数规模提示
        if hasattr(model, 'params_gb'):
            params_str = f"{model.params_gb:.1f}B" if model.params_gb >= 1 else f"{int(model.params_gb*1000)}M"
            reasons.append(f"{params_str}参数量")

        return "; ".join(reasons)

    def _generate_deployment_advice(self, model: Any, hardware: Any) -> DeploymentAdvice:
        """生成部署建议"""
        advice = DeploymentAdvice(
            model_name=model.model_name,
            estimated_vram_mb=getattr(model, 'min_vram_mb', 0)
        )

        # 兼容性状态
        if hasattr(model, 'is_compatible_with_hardware'):
            is_compat = model.is_compatible_with_hardware(hardware)
            if not is_compat:
                advice.compatibility_status = "incompatible"
                advice.recommendations.append(f"当前显存不足，需要至少{model.min_vram_mb}MB")
            elif model.min_vram_mb > hardware.gpu_memory_mb * 0.85:
                advice.compatibility_status = "warning"
                advice.recommendations.append("显存使用接近饱和，建议关闭其他 GPU 应用")
            else:
                advice.compatibility_status = "compatible"

        # RAM 估算
        if hasattr(model, 'params_gb'):
            estimated_ram = model.params_gb * 2.5  # Rough estimate: 2.5x params for full context
            advice.estimated_ram_gb = round(estimated_ram, 1)
            advice.recommendations.append(f"需要约{estimated_ram:.1f}GB 系统内存")

        # 量化建议
        quantization_suggestions = self._get_quantization_suggestions(model, hardware)
        advice.quantization_suggestions = quantization_suggestions

        # 通用建议
        if advice.estimated_vram_mb > hardware.gpu_memory_mb * 0.7:
            advice.recommendations.append("建议减少上下文长度以节省显存")

        if not advice.recommendations:
            advice.recommendations.append("可以正常运行，享受流畅体验!")

        return advice

    def _get_quantization_suggestions(self, model: Any, hardware: Any) -> List[str]:
        """生成量化建议"""
        suggestions = []

        current_quant = getattr(model, 'quantization_level', 'Unknown')

        if hardware.system_tier in ["entry_level", "limited"]:
            if not current_quant.startswith('Q'):
                suggestions.append("⚠️ 建议使用 Q4_K_M 或更低精度的量化版本")
            suggestions.append("可以考虑尝试 Q3_K_S 或 Q2_K 进一步节省显存")
        elif hardware.system_tier == "mid_range":
            if not current_quant.startswith('Q'):
                suggestions.append("✅ 当前量化级别适合中端硬件")
            suggestions.append("如需更大上下文，可考虑降级到 Q4_K_S")
        else:
            if current_quant in ['Q2_K', 'Q3_K_S']:
                suggestions.append("👍 硬件配置较高，可以尝试更高精度量化")
            suggestions.append("Q4_K_M 是性价比最优选择")

        return suggestions

    def _generate_summary(self,
                         top: ModelRanking,
                         rankings: List[ModelRanking],
                         hw_summary: Dict,
                         scenario: str) -> str:
        """生成总结文字"""
        if not top:
            return "暂无可用模型进行推荐。请确保已下载模型并完成评测。"

        parts = []

        # 首选推荐
        parts.append(f"【{self.SCENARIO_NAMES[scenario]}】首选推荐：")
        parts.append(f"   🏆 {top.model_name}")
        parts.append(f"   综合得分：{top.comprehensive_score:.1f}/100")

        if top.deployment_advice and top.deployment_advice.compatibility_status == "compatible":
            parts.append("   ✅ 完全兼容，可以流畅运行")
        elif top.deployment_advice:
            parts.append(f"   ⚠️ {top.deployment_advice.recommendations[0]}")

        # 备选推荐
        if len(rankings) > 1:
            runner_up = rankings[1]
            parts.append(f"\n   🥈 备选方案：{runner_up.model_name} (得分：{runner_up.comprehensive_score:.1f})")
            if runner_up.reason:
                parts.append(f"      → {runner_up.reason.split(';')[0]}")

        # 总体统计
        total_models = len(rankings)
        compatible_count = sum(1 for r in rankings if r.deployment_advice and
                              r.deployment_advice.compatibility_status == "compatible")

        parts.append(f"\n\n📊 统计信息:")
        parts.append(f"   • 已评测模型：{total_models}")
        parts.append(f"   • 兼容模型数：{compatible_count}/{total_models}")
        parts.append(f"   • 平均综合得分：{sum(r.comprehensive_score for r in rankings)/len(rankings):.1f}")

        return "\n".join(parts)


def load_benchmark_results_from_json(results_dir: str) -> List[Dict[str, Any]]:
    """从 JSON 文件加载评测结果"""
    import glob
    import os

    results = []

    pattern = os.path.join(results_dir, "*.json")
    files = glob.glob(pattern)

    for filepath in sorted(files, reverse=True)[:10]:  # 最近 10 个结果
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                results.append(data)
        except Exception as e:
            print(f"[警告] 无法读取 {filepath}: {e}")

    return results


if __name__ == "__main__":
    print("测试推荐引擎加载...")
