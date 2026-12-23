# Atropine 阿托品 - 综合评分引擎

"""
scoring_engine.py - 模型综合评分计算引擎

实现核心评分公式：
    综合得分 = 效果得分 × α + 效率得分 × β

支持多种场景偏好配置：
- speed: 速度优先（侧重响应时间）
- quality: 质量优先（侧重准确率）
- balanced: 平衡模式（默认）
- memory: 低显存优先（考虑显存占用）
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum


class Scenario(Enum):
    """场景偏好枚举"""
    SPEED = "speed"           # 速度优先
    QUALITY = "quality"       # 质量优先
    BALANCED = "balanced"     # 平衡模式
    MEMORY = "memory"         # 低显存优先


@dataclass
class ScoreWeights:
    """评分权重配置"""
    effect_weight: float = 0.6      # α: 效果得分权重
    efficiency_weight: float = 0.4  # β: 效率得分权重

    def __post_init__(self):
        if not (0 <= self.effect_weight <= 1 and 0 <= self.efficiency_weight <= 1):
            raise ValueError("权重必须在 0-1 之间")
        if abs(self.effect_weight + self.efficiency_weight - 1.0) > 0.01:
            raise ValueError(f"权重之和必须为 1.0，当前为 {self.effect_weight + self.efficiency_weight}")


@dataclass
class ScenarioConfig:
    """场景配置文件"""
    scenario: Scenario                  # 场景类型
    weights: ScoreWeights               # 对应权重
    description: str = ""               # 描述
    recommended_for: List[str] = field(default_factory=list)  # 推荐用于的场景

    @classmethod
    def from_scenario(cls, scenario: Scenario) -> "ScenarioConfig":
        """根据场景类型创建配置"""
        configs = {
            Scenario.SPEED: ScenarioConfig(
                scenario=scenario,
                weights=ScoreWeights(effect_weight=0.3, efficiency_weight=0.7),
                description="速度优先模式 - 适合实时交互、对话机器人等",
                recommended_for=["chat_bots", "real_time_response", "mobile_devices"]
            ),
            Scenario.QUALITY: ScenarioConfig(
                scenario=scenario,
                weights=ScoreWeights(effect_weight=0.85, efficiency_weight=0.15),
                description="质量优先模式 - 适合专业内容生成、数据分析等",
                recommended_for=["content_creation", "data_analysis", "research"]
            ),
            Scenario.BALANCED: ScenarioConfig(
                scenario=scenario,
                weights=ScoreWeights(effect_weight=0.6, efficiency_weight=0.4),
                description="平衡模式 - 通用场景的默认选择",
                recommended_for=["general_usage", "learning", "testing"]
            ),
            Scenario.MEMORY: ScenarioConfig(
                scenario=scenario,
                weights=ScoreWeights(effect_weight=0.5, efficiency_weight=0.5),
                description="低显存优先模式 - 适合显存受限的设备",
                recommended_for=["low_vram", "older_gpu", "shared_memory"]
            )
        }
        return configs[scenario]


class HardwareProfile:
    """硬件配置文件"""

    def __init__(self,
                 cpu_model: str,
                 gpu_model: str,
                 gpu_memory_mb: int,
                 ram_gb: float):
        self.cpu_model = cpu_model
        self.gpu_model = gpu_model
        self.gpu_memory_mb = gpu_memory_mb
        self.ram_gb = ram_gb

        # 推断系统等级
        self._infer_system_profile()

    def _infer_system_profile(self):
        """推断系统等级"""
        vram_mb = self.gpu_memory_mb

        if vram_mb >= 16384:
            self.system_tier = "high_end"  # 高端 (>=16GB VRAM)
        elif vram_mb >= 8192:
            self.system_tier = "mid_range"  # 中端 (8-16GB VRAM)
        elif vram_mb >= 4096:
            self.system_tier = "entry_level"  # 入门 (4-8GB VRAM)
        else:
            self.system_tier = "limited"  # 受限 (<4GB VRAM)

        # 估算推荐的模型参数规模
        self.recommended_max_params = self._estimate_max_params()

    def _estimate_max_params(self) -> str:
        """估算推荐的模型最大参数量"""
        vram_mb = self.gpu_memory_mb

        # 保守估计：每 GB 显存可运行约 1B 参数的 FP16 模型
        # Q4 量化下可达约 4B 参数/GB
        max_params_gb = vram_mb / 1024  # GB

        if max_params_gb < 2:
            return "<2B"
        elif max_params_gb < 4:
            return "2B-4B"
        elif max_params_gb < 8:
            return "4B-8B"
        elif max_params_gb < 16:
            return "8B-16B"
        else:
            return ">16B"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cpu_model": self.cpu_model,
            "gpu_model": self.gpu_model,
            "gpu_memory_mb": self.gpu_memory_mb,
            "ram_gb": self.ram_gb,
            "system_tier": self.system_tier,
            "recommended_max_params": self.recommended_max_params
        }


class ModelPerformanceProfile:
    """模型性能配置文件"""

    def __init__(self,
                 model_name: str,
                 source: str,
                 total_memory_mb: int,
                 parameter_size: str,
                 quantization_level: str = "Q4_K_M"):
        """
        Args:
            model_name: 模型名称
            source: ollama/custom
            total_memory_mb: 模型文件大小（MB）
            parameter_size: 参数量级 (如 3B, 7B, 8B)
            quantization_level: 量化级别 (默认 Q4_K_M)
        """
        self.model_name = model_name
        self.source = source
        self.total_memory_mb = total_memory_mb
        self.parameter_size = parameter_size
        self.quantization_level = quantization_level

        # 解析参数量
        self.params_gb = self._parse_parameter_size(parameter_size)

        # 估算最低显存需求
        self.min_vram_mb = self._estimate_min_vram()

        # 已评测的性能指标
        self.benchmark_results: List[BenchmarkResult] = []

        # 综合评分
        self.comprehensive_score: float = 0.0
        self.effect_score: float = 0.0
        self.efficiency_score: float = 0.0

    def _parse_parameter_size(self, size_str: str) -> float:
        """将参数字符串转换为数值 (GB)"""
        import re

        match = re.search(r'(\d+(?:\.\d+)?)\s*(B|GB|b)', size_str, re.IGNORECASE)
        if match:
            value = float(match.group(1))
            unit = match.group(2).upper()

            if unit == 'B':
                return value / 1000  # Convert B to GB
            else:
                return value
        return 0.0

    def _estimate_min_vram(self) -> int:
        """估算最低显存需求（基于参数量和量化级别）"""
        # FP16: 2 bytes per parameter
        # Q4_K_M: ~0.7 bytes per parameter
        # Q5_K_M: ~0.9 bytes per parameter
        # Q8_0: ~1.5 bytes per parameter

        quant_multiers = {
            "FP16": 2.0,
            "FP32": 4.0,
            "Q8_0": 1.5,
            "Q5_K_M": 0.9,
            "Q4_K_M": 0.7,
            "Q3_K_M": 0.5,
        }

        multiplier = quant_multiers.get(self.quantization_level.upper(), 0.7)

        # params_gb * multiplier gives approximate GB needed
        # convert to MB
        return int((self.params_gb * multiplier * 1024) * 1.2)  # 1.2 buffer

    def add_benchmark_result(self, result: "BenchmarkResult"):
        """添加评测结果"""
        self.benchmark_results.append(result)

        # 更新平均得分和性能指标
        if self.benchmark_results:
            avg_score = sum(r.avg_score for r in self.benchmark_results) / len(self.benchmark_results)
            self.effect_score = avg_score

            avg_tps = sum(r.avg_tokens_per_second for r in self.benchmark_results if r.avg_tokens_per_second > 0) / \
                     len([r for r in self.benchmark_results if r.avg_tokens_per_second > 0])
            self.efficiency_score = min(1.0, avg_tps / 50)  # Normalize based on 50 tps as target

    def calculate_comprehensive_score(self, config: ScenarioConfig):
        """计算综合得分"""
        self.comprehensive_score = (
            self.effect_score * config.weights.effect_weight +
            self.efficiency_score * config.weights.efficiency_weight
        )

    def is_compatible_with_hardware(self, hardware: HardwareProfile) -> bool:
        """检查与硬件的兼容性"""
        return self.min_vram_mb <= hardware.gpu_memory_mb


@dataclass
class BenchmarkResult:
    """单次评测结果"""
    testset_name: str
    avg_score: float                      # 平均得分 (0-1)
    normalized_score: float               # 归一化得分 (0-100)
    avg_tokens_per_second: float          # tokens/s
    avg_ttft_ms: float                    # 首字延迟
    peak_gpu_memory_mb: int               # GPU 峰值


class ScoringEngine:
    """综合评分引擎

    根据硬件配置、场景偏好和评测结果，计算模型的综合得分。

    示例用法:
        # 初始化
        hardware = HardwareProfile(cpu_model="Ryzen 9", ...)

        engine = ScoringEngine()

        # 添加模型及其评测结果
        model = ModelPerformanceProfile("llama3.2:3b", ...)
        benchmark = BenchmarkResult(...)
        model.add_benchmark_result(benchmark)

        engine.add_model(model)

        # 计算综合得分
        config = ScenarioConfig.from_scenario(Scenario.BALANCED)
        scores = engine.calculate_scores(config, hardware)
    """

    def __init__(self):
        self.models: Dict[str, ModelPerformanceProfile] = {}
        self.default_config = ScenarioConfig.from_scenario(Scenario.BALANCED)
        self.hardware_profile: Optional[HardwareProfile] = None

    def set_hardware_profile(self, profile: HardwareProfile):
        """设置硬件配置"""
        self.hardware_profile = profile

    def add_model(self, model: ModelPerformanceProfile):
        """添加模型及其评测结果"""
        self.models[model.model_name] = model

    def get_model(self, name: str) -> Optional[ModelPerformanceProfile]:
        """获取指定模型的详细信息"""
        return self.models.get(name)

    def list_models(self) -> List[ModelPerformanceProfile]:
        """列出所有已添加的模型"""
        return list(self.models.values())

    def calculate_scores(self,
                        config: ScenarioConfig = None,
                        hardware: HardwareProfile = None) -> Dict[str, float]:
        """
        计算所有模型的综合得分

        Args:
            config: 场景配置文件（使用默认配置如果未提供）
            hardware: 硬件配置文件（可选）

        Returns:
            Dict[str, float]: {model_name: comprehensive_score}
        """
        if config is None:
            config = self.default_config

        results = {}

        for name, model in self.models.items():
            # 计算综合得分
            model.calculate_comprehensive_score(config)

            # 如果是新模型（还未计算过），先计算基本分数
            if model.comprehensive_score == 0.0:
                pass

            results[name] = model.comprehensive_score

        return results

    def get_best_model(self,
                      config: ScenarioConfig = None,
                      hardware: HardwareProfile = None) -> Optional[ModelPerformanceProfile]:
        """获取综合得分最高的模型"""
        scores = self.calculate_scores(config, hardware)

        if not scores:
            return None

        best_name = max(scores.keys(), key=lambda k: scores[k])
        return self.models.get(best_name)

    def filter_by_hardware(self, hardware: HardwareProfile) -> List[ModelPerformanceProfile]:
        """根据硬件过滤兼容的模型"""
        if not hardware:
            return list(self.models.values())

        return [m for m in self.models.values() if m.is_compatible_with_hardware(hardware)]

    def recommend_models(self,
                        config: ScenarioConfig = None,
                        hardware: HardwareProfile = None,
                        num_recommendations: int = 3) -> List[tuple]:
        """
        推荐最适合的模型列表

        Args:
            config: 场景配置
            hardware: 硬件配置
            num_recommendations: 返回推荐数量

        Returns:
            List[tuple]: [(model, score, reason), ...]
        """
        # 过滤兼容的模型
        compatible_models = self.filter_by_hardware(hardware)

        if not compatible_models:
            return []

        # 计算得分
        scores = self.calculate_scores(config, hardware)

        # 排序
        sorted_models = sorted(
            compatible_models,
            key=lambda m: scores.get(m.model_name, 0),
            reverse=True
        )

        # 生成推荐理由
        recommendations = []
        for i, model in enumerate(sorted_models[:num_recommendations]):
            score = scores.get(model.model_name, 0)
            reason = self._generate_reason(model, i + 1, hardware, config)
            recommendations.append((model, score, reason))

        return recommendations

    def _generate_reason(self,
                        model: ModelPerformanceProfile,
                        rank: int,
                        hardware: HardwareProfile,
                        config: ScenarioConfig) -> str:
        """生成推荐理由"""
        reasons = []

        # 排名信息
        tier = ["最佳", "次优", "第三佳", "推荐"][min(rank-1, 3)]
        reasons.append(f"{tier}选择 ({rank}/{len(self.filter_by_hardware(hardware))})")

        # 硬件匹配度
        vram_usage = (model.min_vram_mb / hardware.gpu_memory_mb * 100) if hardware.gpu_memory_mb > 0 else 0
        if vram_usage < 70:
            reasons.append(f"显存占用适中 ({vram_usage:.0f}%)")
        elif vram_usage < 90:
            reasons.append(f"接近满配使用 ({vram_usage:.0f}%)")
        else:
            reasons.append(f"⚠️ 显存紧张 ({vram_usage:.0f}%)")

        # 性能特点
        if model.efficiency_score > 0.8:
            reasons.append("速度快，适合实时交互")
        elif model.effect_score > 0.8:
            reasons.append("精度高，适合高质量任务")

        # 量化建议
        if model.quantization_level != "Q4_K_M":
            if model.quantization_level.startswith("Q"):
                reasons.append(f"已采用{model.quantization_level}量化")
            else:
                reasons.append(f"建议使用 Q4_K_M 量化以节省显存")

        return "; ".join(reasons)


if __name__ == "__main__":
    print("测试评分引擎加载...")

    # 示例：创建一个硬件配置
    hardware = HardwareProfile(
        cpu_model="AMD Ryzen 9 7945HX",
        gpu_model="RTX 4060 Laptop",
        gpu_memory_mb=8192,  # 8GB
        ram_gb=32.0
    )

    print(f"\n硬件配置:")
    print(f"  系统等级：{hardware.system_tier}")
    print(f"  推荐最大参数：{hardware.recommended_max_params}")
