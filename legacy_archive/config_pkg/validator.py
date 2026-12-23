# Atropine 阿托品 - 配置验证器

"""
validator.py - 配置数据验证工具

提供：
- YAML 配置语法检查
- 数据类型验证
- 业务规则验证
- 配置迁移检测
"""

import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
from dataclasses import fields


class ConfigValidationError(Exception):
    """配置验证错误"""
    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(message)
        self.field = field


class ConfigValidator:
    """配置验证器

    示例用法：
        validator = ConfigValidator(config_data)

        # 执行完整验证
        errors = validator.validate_all()

        # 特定字段验证
        errors = validator.validate_field("ollama.host")

        if not errors:
            print("配置有效!")
        else:
            for error in errors:
                print(f"错误：{error}")
    """

    def __init__(self, config_data: Dict[str, Any]):
        """
        Args:
            config_data: 原始配置字典
        """
        self.config_data = config_data
        self.errors: List[Dict[str, Any]] = []
        self.warnings: List[Dict[str, Any]] = []

    @classmethod
    def validate_file(cls, file_path: Path) -> tuple[List[Dict], List[Dict]]:
        """
        验证配置文件

        Args:
            file_path: 配置文件路径

        Returns:
            Tuple[List[Dict], List[Dict]]: (错误列表，警告列表)
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}

            validator = cls(data)
            return validator.validate_all(), validator.warnings

        except yaml.YAMLError as e:
            return [{
                "level": "error",
                "field": "file_format",
                "message": f"YAML 解析错误：{e}"
            }], []

        except FileNotFoundError:
            return [{
                "level": "error",
                "field": "file_exists",
                "message": f"文件不存在：{file_path}"
            }], []

    def validate_all(self) -> List[Dict[str, Any]]:
        """执行所有验证规则"""
        self.errors = []
        self.warnings = []

        # 基础验证
        self._validate_structure()

        # Ollama 配置验证
        self._validate_ollama_config()

        # 硬件扫描配置验证
        self._validate_hardware_config()

        # 评测引擎配置验证
        self._validate_benchmark_config()

        # 推荐系统配置验证
        self._validate_recommender_config()

        # 存储配置验证
        self._validate_storage_config()

        return self.errors

    def _validate_structure(self):
        """验证配置基本结构"""
        if not isinstance(self.config_data, dict):
            self.errors.append({
                "level": "error",
                "field": "root",
                "message": "配置根节点必须是对象"
            })
            return

        # 检查弃用字段
        deprecated_fields = [
            ("use_https", "https"),
            ("token_cache_path", "storage.result_cache_path"),
        ]

        for old_field, new_field in deprecated_fields:
            if old_field in self.config_data:
                self.warnings.append({
                    "level": "warning",
                    "field": old_field,
                    "message": f"字段 '{old_field}' 已弃用，请使用 '{new_field}'",
                    "suggestion": f"将 '{old_field}' 改为 '{new_field}'"
                })

    def _validate_ollama_config(self):
        """验证 Ollama 相关配置"""
        ollama = self.config_data.get("ollama", {})

        # 主机地址
        host = ollama.get("host", "")
        if host:
            if not (host.startswith("http://") or host.startswith("https://")):
                self.errors.append({
                    "level": "error",
                    "field": "ollama.host",
                    "message": f"Ollama 主机地址必须以 http://或 https://开头"
                })

            # 检查端口（可选）
            import re
            port_match = re.search(r':(\d+)(?:/|$)', host)
            if port_match:
                port = int(port_match.group(1))
                if not (0 < port < 65536):
                    self.errors.append({
                        "level": "error",
                        "field": "ollama.host",
                        "message": f"无效的端口号：{port}（必须在 1-65535 之间）"
                    })

        # 超时时间
        timeout = ollama.get("timeout", 300)
        if isinstance(timeout, (int, float)):
            if timeout < 10:
                self.errors.append({
                    "level": "error",
                    "field": "ollama.timeout",
                    "message": f"超时时间不能小于 10 秒"
                })
            elif timeout > 3600:
                self.warnings.append({
                    "level": "warning",
                    "field": "ollama.timeout",
                    "message": f"超时时间超过 1 小时，可能影响用户体验"
                })
        else:
            self.errors.append({
                "level": "error",
                "field": "ollama.timeout",
                "message": f"超时时间必须为数字类型"
            })

    def _validate_hardware_config(self):
        """验证硬件扫描配置"""
        hardware = self.config_data.get("hardware_scanner", {})

        detail_level = hardware.get("detail_level", "full")
        valid_levels = ["basic", "full"]
        if detail_level not in valid_levels:
            self.errors.append({
                "level": "error",
                "field": "hardware_scanner.detail_level",
                "message": f"无效的详细程度：{detail_level}（应为 {valid_levels} 之一）"
            })

    def _validate_benchmark_config(self):
        """验证评测引擎配置"""
        benchmark = self.config_data.get("benchmark", {})

        # 测试集配置
        testsets = benchmark.get("testsets", {})

        # IFEval 验证
        ifeval = testsets.get("ifeval", {})
        subset_size = ifeval.get("subset_size", 0)
        if subset_size < 0:
            self.errors.append({
                "level": "error",
                "field": "benchmark.testsets.ifeval.subset_size",
                "message": f"子集大小不能为负数"
            })
        elif subset_size == 0:
            self.warnings.append({
                "level": "warning",
                "field": "benchmark.testsets.ifeval.subset_size",
                "message": "子集大小为 0，将评测全部题目（可能导致长时间运行）"
            })

        # MMLU-Pro 验证
        mmlu_pro = testsets.get("mmlu_pro", {})
        domains = mmlu_pro.get("domains", [])

        valid_domains = [
            "stem", "humanities", "social_sciences", "other",
            "math", "physics", "chemistry", "biology",
            "computer_science", "philosophy", "history", "law"
        ]

        for domain in domains:
            if domain not in valid_domains:
                self.warnings.append({
                    "level": "warning",
                    "field": f"benchmark.testsets.mmlu_pro.domains",
                    "message": f"未知领域：{domain}"
                })

        # 并发数量
        max_concurrent = benchmark.get("max_concurrent_tests", 1)
        if max_concurrent < 1:
            self.errors.append({
                "level": "error",
                "field": "benchmark.max_concurrent_tests",
                "message": f"并发评测数量至少为 1"
            })

    def _validate_recommender_config(self):
        """验证推荐引擎配置"""
        recommender = self.config_data.get("recommender", {})

        # 默认场景
        default_scenario = recommender.get("default_scenario", "balanced")
        valid_scenarios = ["speed", "quality", "balanced", "memory"]
        if default_scenario not in valid_scenarios:
            self.errors.append({
                "level": "error",
                "field": "recommender.default_scenario",
                "message": f"无效的场景偏好：{default_scenario}（应为 {valid_scenarios} 之一）"
            })

        # 权重验证
        weights = recommender.get("weights", {})
        effect_weight = weights.get("effect", 0.5)
        efficiency_weight = weights.get("efficiency", 0.5)

        if not (0 <= effect_weight <= 1):
            self.errors.append({
                "level": "error",
                "field": "recommender.weights.effect",
                "message": f"效果权重必须在 0-1 之间"
            })

        if not (0 <= efficiency_weight <= 1):
            self.errors.append({
                "level": "error",
                "field": "recommender.weights.efficiency",
                "message": f"效率权重必须在 0-1 之间"
            })

        # 权重和检查
        total_weight = effect_weight + efficiency_weight
        if abs(total_weight - 1.0) > 0.01:
            self.warnings.append({
                "level": "warning",
                "field": "recommender.weights",
                "message": f"权重之和不为 1.0（当前为{total_weight}），这可能不是预期的行为"
            })

    def _validate_storage_config(self):
        """验证数据存储配置"""
        storage = self.config_data.get("storage", {})

        # 结果格式
        results_format = storage.get("results_format", "both")
        valid_formats = ["json", "sqlite", "both"]
        if results_format not in valid_formats:
            self.errors.append({
                "level": "error",
                "field": "storage.results_format",
                "message": f"无效的结果格式：{results_format}（应为 {valid_formats} 之一）"
            })

        # 保留天数
        retention_days = storage.get("backup_retention_days", 30)
        if retention_days < 1:
            self.errors.append({
                "level": "error",
                "field": "storage.backup_retention_days",
                "message": f"备份保留天数不能小于 1"
            })

    def validate_field(self, field_name: str) -> List[Dict[str, Any]]:
        """
        验证特定字段

        Args:
            field_name: 字段名（支持点分语法，如 "ollama.host"）

        Returns:
            List[Dict]: 该字段的错误列表
        """
        self.errors = []
        self.warnings = []

        # 提取所有可能的验证器
        validators = [
            self._validate_ollama_config,
            self._validate_hardware_config,
            self._validate_benchmark_config,
            self._validate_recommender_config,
            self._validate_storage_config,
        ]

        # 执行所有验证器（简单实现）
        for validator_func in validators:
            validator_func()

        # 过滤特定字段的错误
        field_errors = [e for e in self.errors if e["field"].startswith(field_name)]

        return field_errors

    def get_error_summary(self) -> Dict[str, Any]:
        """获取错误摘要"""
        return {
            "total_errors": len(self.errors),
            "total_warnings": len(self.warnings),
            "errors_by_field": self._group_by_field(self.errors),
            "warnings_by_field": self._group_by_field(self.warnings)
        }

    @staticmethod
    def _group_by_field(items: List[Dict]) -> Dict[str, int]:
        """按字段分组统计"""
        groups = {}
        for item in items:
            field = item.get("field", "unknown")
            groups[field] = groups.get(field, 0) + 1
        return groups


if __name__ == "__main__":
    # 本地测试入口
    print("Atropine - 配置验证器测试")
    print("=" * 50)

    # 测试 1：有效配置
    valid_config = {
        "ollama": {
            "host": "http://localhost:11434",
            "timeout": 300
        },
        "hardware_scanner": {
            "detail_level": "full"
        },
        "benchmark": {
            "testsets": {
                "ifeval": {"subset_size": 50}
            },
            "max_concurrent_tests": 1
        },
        "recommender": {
            "default_scenario": "balanced",
            "weights": {
                "effect": 0.6,
                "efficiency": 0.4
            }
        },
        "storage": {
            "results_format": "both",
            "backup_retention_days": 30
        }
    }

    print("\n【测试 1：有效配置】")
    validator = ConfigValidator(valid_config)
    errors = validator.validate_all()

    if errors:
        print("错误:")
        for error in errors:
            print(f"  - {error['field']}: {error['message']}")
    else:
        print("✓ 配置有效")

    # 测试 2：无效配置
    invalid_config = {
        "ollama": {
            "host": "invalid-url",  # 错误
            "timeout": 5  # 太小
        },
        "recommender": {
            "default_scenario": "invalid",  # 错误
            "weights": {
                "effect": 1.5,  # 超出范围
                "efficiency": 0.0  # 权重和不等于 1
            }
        }
    }

    print("\n【测试 2：无效配置】")
    validator = ConfigValidator(invalid_config)
    errors = validator.validate_all()

    if errors:
        print("错误:")
        for error in errors:
            print(f"  - [{error['level']}] {error['field']}: {error['message']}")
    else:
        print("✓ 配置有效")
