# Atropine 阿托品 - 配置管理器

"""
config_manager.py - 配置文件加载与管理系统

负责：
- YAML 配置文件解析
- 默认值合并
- 环境变量覆盖
- 配置验证与迁移
"""

import os
import yaml
import shutil
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime
import copy


@dataclass
class ConfigSchema:
    """配置结构定义"""

    # Ollama 设置
    ollama_host: str = "http://localhost:11434"
    ollama_timeout: int = 300

    # 硬件扫描设置
    scan_storage_devices: bool = True
    scan_detail_level: str = "full"  # basic/full

    # 评测引擎设置
    benchmark_subset_size: int = 50  # IFEval 子集大小
    max_concurrent_tests: int = 1    # 并发评测数量
    token_cache_path: Optional[str] = None

    # 推荐系统设置
    default_scenario: str = "balanced"  # speed/quality/balanced/memory
    effect_weight: float = 0.6          # 效果得分权重 α
    efficiency_weight: float = 0.4      # 效率得分权重 β

    # 数据保存设置
    results_format: str = "both"  # json/sqlite/both
    auto_backup: bool = True
    backup_retention_days: int = 30

    # UI 设置
    ui_theme: str = "default"
    show_advanced_options: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if not k.startswith('_')}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConfigSchema":
        return cls(**{k: v for k, v in data.items() if k in cls.__annotations__})


class ConfigManager:
    """全局配置管理器

    单例模式，提供统一的配置访问接口。

    示例用法：
        config = ConfigManager()

        # 加载配置文件
        config.load("/path/to/config.yaml")

        # 访问配置项
        host = config.ollama.host
        timeout = config.ollama.timeout

        # 修改配置
        config.efficiency_weight = 0.5
        config.save()
    """

    DEFAULT_CONFIG_NAME = "config.yaml"
    CONFIG_TEMPLATE_NAME = "config.template.yaml"

    def __init__(self):
        self._config_path: Optional[Path] = None
        self._schema: ConfigSchema = ConfigSchema()
        self._raw_data: Dict[str, Any] = {}

        # 环境覆盖映射
        self._env_overrides = {
            "OLLAMA_HOST": "ollama_host",
            "OLLAMA_TIMEOUT": "ollama_timeout",
            "DEFAULT_SCENARIO": "default_scenario",
        }

    @property
    def schema(self) -> ConfigSchema:
        """获取当前配置对象"""
        return self._schema

    @property
    def config_path(self) -> Optional[Path]:
        """配置文件路径"""
        return self._config_path

    def load(self, path: Optional[Path] = None) -> bool:
        """
        加载配置文件

        Args:
            path: 配置文件路径，如果为 None 则使用默认路径

        Returns:
            bool: 是否成功加载
        """
        try:
            # 确定文件路径
            if path is None:
                # 默认路径优先级：
                # 1. CWD/config.yaml
                # 2. 项目根目录/config.yaml
                # 3. 用户家目录/.atropine/config.yaml

                search_paths = [
                    Path.cwd() / self.DEFAULT_CONFIG_NAME,
                    Path(__file__).parent.parent / self.DEFAULT_CONFIG_NAME,
                    Path.home() / ".atropine" / self.DEFAULT_CONFIG_NAME,
                ]

                for search_path in search_paths:
                    if search_path.exists():
                        path = search_path
                        break

                if path is None:
                    # 创建默认配置
                    return self.create_default_config()

            # 验证文件存在
            if not path.exists():
                print(f"[配置警告] 配置文件不存在：{path}")
                return self.create_default_config(path)

            # 读取并解析 YAML
            with open(path, 'r', encoding='utf-8') as f:
                self._raw_data = yaml.safe_load(f) or {}

            # 应用环境变量覆盖
            self._apply_env_overrides()

            # 更新 Schema
            self._update_schema_from_raw()

            # 记录配置路径
            self._config_path = path

            print(f"[配置已加载] {path}")
            return True

        except Exception as e:
            print(f"[配置加载错误] {e}")
            self._config_path = None
            return False

    def create_default_config(self, path: Optional[Path] = None) -> bool:
        """
        创建默认配置文件

        Args:
            path: 目标文件路径，None 则使用默认路径

        Returns:
            bool: 是否成功创建
        """
        try:
            # 确定路径
            if path is None:
                path = Path.cwd() / self.DEFAULT_CONFIG_NAME

            # 生成模板内容
            template = self._generate_template()

            # 写入文件
            with open(path, 'w', encoding='utf-8') as f:
                f.write(template)

            # 标记为已创建
            print(f"[配置已创建] {path}")

            # 自动加载刚创建的配置
            return self.load(path)

        except Exception as e:
            print(f"[配置创建错误] {e}")
            return False

    def _generate_template(self) -> str:
        """生成 YAML 模板字符串"""
        template = """# Atropine 阿托品 - 配置文件
# 自动生成于 {timestamp}
# 说明：此行下方的任何注释都会被保留，但其他部分的改动会被覆盖

# ==================== 系统设置 ====================
system:
  # 平台检测：auto (自动)/windows/linux/mac
  platform: auto

  # 日志级别：DEBUG/INFO/WARNING/ERROR
  log_level: INFO

# ==================== Ollama 连接配置 ====================
ollama:
  # Ollama 服务地址
  host: http://localhost:11434

  # API 请求超时时间（秒）
  timeout: 300

  # 是否启用 HTTPS
  # use_https: false

# ==================== 硬件扫描配置 ====================
hardware_scanner:
  # 是否扫描存储设备
  scan_storage_devices: true

  # 扫描详细程度：basic (基本)/full (完整)
  detail_level: full

# ==================== 评测引擎配置 ====================
benchmark:
  # 内置测试集配置
  testsets:
    # IFEval 指令遵循测试
    ifeval:
      enabled: true
      # 抽样数量（0 = 全部）
      subset_size: 50
      # 是否只评测特定任务类型
      task_types: []

    # MMLU-Pro 知识推理测试
    mmlu_pro:
      enabled: false
      # 选择要评测的领域
      domains:
        - stem
        - humanities
        - social_sciences
      subset_size: 100

    # LiveBench 持续评估测试
    livebench:
      enabled: false
      subset_size: 20

  # 自定义测试集路径
  custom_testset_path: null

  # 并发评测数量（建议 1-2）
  max_concurrent_tests: 1

  # 是否缓存推理结果
  enable_result_cache: false

# ==================== 资源监控配置 ====================
monitoring:
  # 采样间隔（秒）
  sample_interval: 1.0

  # 是否记录每个 token 的时间戳
  record_token_timestamps: false

  # 显存阈值警告（百分比）
  gpu_memory_warning_threshold: 90

  # CPU 使用率警告阈值（百分比）
  cpu_warning_threshold: 95

# ==================== 推荐引擎配置 ====================
recommender:
  # 默认场景偏好
  # speed: 速度优先
  # quality: 质量优先
  # balanced: 平衡
  # memory: 低显存优先
  default_scenario: balanced

  # 综合评分权重
  weights:
    # 效果得分权重 α
    effect: 0.6
    # 效率得分权重 β
    efficiency: 0.4

  # 推荐排序字段
  sort_by: "overall_score"  # overall_score/score/speed/memory_usage

# ==================== 数据存储配置 ====================
storage:
  # 结果文件格式：json/sqlite/both
  results_format: both

  # SQLite 数据库文件路径
  sqlite_db_path: null  # null = 自动生成

  # JSON 结果导出路径
  json_export_path: "./data/results"

  # 是否自动备份旧结果
  auto_backup: true

  # 备份保留天数
  backup_retention_days: 30

# ==================== UI 显示配置 ====================
ui:
  # 主题：default/dark/light
  theme: default

  # 是否显示高级选项
  show_advanced_options: false

  # 图表语言：en/zh
  chart_language: zh

  # 单位显示：metric/imperial
  unit_system: metric

# ==================== 扩展功能配置 ====================
extensions:
  # LM Evaluation Harness 集成
  lm_eval_integration:
    enabled: false
    # lm_eval 安装路径
    path: null

  # 模型量化检查
  quantization_check:
    enabled: true
    auto_recommend_quantization: true

# ==================== 隐私与安全 ====================
privacy:
  # 是否发送匿名使用统计
  anonymous_telemetry: false

  # 本地网络暴露限制
  # allow_local_network: false
"""

        return template.format(timestamp=datetime.now().isoformat())

    def _apply_env_overrides(self):
        """应用环境变量覆盖"""
        for env_var, config_key in self._env_overrides.items():
            env_value = os.environ.get(env_var)
            if env_value is not None:
                try:
                    # 尝试转换类型
                    if config_key.endswith("_timeout") or config_key == "subset_size":
                        value = int(env_value)
                    elif config_key.endswith("_weight"):
                        value = float(env_value)
                    else:
                        value = env_value

                    # 更新原始数据
                    self._raw_data[config_key] = value
                    print(f"[配置覆盖] {config_key}={value} (via {env_var})")

                except ValueError:
                    pass  # 类型转换失败，忽略

    def _update_schema_from_raw(self):
        """从原始数据更新 Schema"""
        # 合并原始数据与默认 Schema
        merged = copy.deepcopy(self._raw_data)

        # 从 Schema 获取默认值
        default_dict = ConfigSchema().to_dict()

        # 深度合并
        for key, value in default_dict.items():
            if key not in merged:
                merged[key] = value

        # 重新创建 Schema
        self._schema = ConfigSchema.from_dict(merged)

    def save(self, path: Optional[Path] = None) -> bool:
        """
        保存配置到文件

        Args:
            path: 目标文件路径，None 则覆盖原文件

        Returns:
            bool: 是否成功保存
        """
        try:
            target_path = path or self._config_path

            if target_path is None:
                raise ValueError("未指定配置文件路径")

            # 确保目录存在
            target_path.parent.mkdir(parents=True, exist_ok=True)

            # 准备导出数据
            export_data = self._schema.to_dict()

            # 写入 YAML（保留格式）
            with open(target_path, 'w', encoding='utf-8') as f:
                yaml.dump(export_data, f, default_flow_style=False, allow_unicode=True)

            print(f"[配置已保存] {target_path}")
            return True

        except Exception as e:
            print(f"[配置保存错误] {e}")
            return False

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置项（支持点分语法）

        Args:
            key: 配置键（如 "ollama.host"）
            default: 默认值

        Returns:
            Any: 配置值或默认值
        """
        keys = key.split('.')

        current = self._schema.to_dict()
        for k in keys:
            if isinstance(current, dict) and k in current:
                current = current[k]
            else:
                return default

        return current

    def set(self, key: str, value: Any):
        """
        设置配置项（支持点分语法）

        Args:
            key: 配置键（如 "ollama.host"）
            value: 配置值
        """
        keys = key.split('.')

        # 转换为 Schema 格式
        schema_dict = self._schema.to_dict()

        # 深度设置
        current = schema_dict
        for k in keys[:-1]:
            if k not in current:
                current[k] = {}
            current = current[k]

        current[keys[-1]] = value

        # 重新创建 Schema
        self._schema = ConfigSchema.from_dict(schema_dict)

    def validate(self) -> List[str]:
        """
        验证配置有效性

        Returns:
            List[str]: 错误消息列表（空表示无错误）
        """
        errors = []

        # 验证 Ollama 主机
        host = self._schema.ollama_host
        if not host.startswith(('http://', 'https://')):
            errors.append(f"Ollama 主机地址必须以 http://或 https://开头：{host}")

        # 验证权重和
        total_weight = self._schema.effect_weight + self._schema.efficiency_weight
        if abs(total_weight - 1.0) > 0.01:
            errors.append(f"推荐权重之和应为 1.0，当前为：{total_weight}")

        # 验证场景偏好
        valid_scenarios = ["speed", "quality", "balanced", "memory"]
        if self._schema.default_scenario not in valid_scenarios:
            errors.append(f"无效的场景偏好：{self._schema.default_scenario}")

        return errors

    def clear(self):
        """清除当前配置（恢复到默认状态）"""
        self._raw_data.clear()
        self._schema = ConfigSchema()

    def reset_to_defaults(self):
        """重置为出厂默认值"""
        self.clear()
        self.create_default_config(self._config_path)


if __name__ == "__main__":
    # 本地测试入口
    print("Atropine - 配置管理器测试")
    print("=" * 50)

    config = ConfigManager()

    # 创建默认配置
    config.create_default_config()

    # 查看配置项
    print(f"\nOllama 主机：{config.ollama_host}")
    print(f"超时时间：{config.ollama_timeout}")
    print(f"默认场景：{config.default_scenario}")

    # 验证配置
    errors = config.validate()
    if errors:
        print("\n【配置错误】:")
        for error in errors:
            print(f"  - {error}")
    else:
        print("\n【配置验证通过】")
