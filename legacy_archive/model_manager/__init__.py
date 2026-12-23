# Atropine 阿托品 - 模型管理模块

"""
model_manager/ - 本地模型管理与 Ollama 集成

功能：
- 连接 Ollama 服务并列出可用模型
- 显示模型详细信息（参数量、量化方式等）
- 支持手动添加自定义模型路径
- 模型元数据缓存与管理
"""

from .ollama_client import OllamaClient, ModelInfo
from .model_registry import ModelRegistry, ModelCatalog

__all__ = [
    "OllamaClient",
    "ModelInfo",
    "ModelRegistry",
    "ModelCatalog"
]
