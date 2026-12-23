# Atropine 阿托品 - Ollama 客户端

"""
ollama_client.py - Ollama API 客户端封装

提供与 Ollama 服务的完整交互能力：
- 连接状态检测
- 模型列表获取
- 模型详情查询（参数量、量化方式等）
- 基础推理接口（预留）
"""

import requests
from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass
import json


@dataclass
class ModelInfo:
    """模型信息数据结构"""
    name: str = ""                    # 模型名称（含标签）
    size_mb: int = 0                  # 模型大小（MB）
    digest: str = ""                  # 模型摘要（SHA256）
    modified_at: str = ""             # 修改时间 ISO 格式
    details: Dict[str, Any] = None    # 详细元数据

    def __post_init__(self):
        if self.details is None:
            self.details = {}

    @property
    def family(self) -> str:
        """模型家族（如 llama3、mistral）"""
        return self.details.get("family", "unknown")

    @property
    def parameter_size(self) -> str:
        """参数量级（如 8B、7B、1.5B）"""
        return self.details.get("parameter_size", "unknown")

    @property
    def quantization_level(self) -> str:
        """量化级别（如 Q4_0、Q8_0、FP16）"""
        return self.details.get("quantization_level", "unknown")

    @property
    def context_length(self) -> int:
        """上下文长度"""
        return self.details.get("context_length", 4096)

    @property
    def license(self) -> str:
        """开源协议"""
        return self.details.get("license", "")

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "name": self.name,
            "size_mb": self.size_mb,
            "digest": self.digest,
            "modified_at": self.modified_at,
            "details": self.details,
            "family": self.family,
            "parameter_size": self.parameter_size,
            "quantization_level": self.quantization_level,
            "context_length": self.context_length,
            "license": self.license
        }

    def __str__(self) -> str:
        """格式化显示"""
        lines = [
            f"【{self.name}]",
            f"  大小：{self._format_size(self.size_mb)}",
            f"  家族：{self.family}",
            f"  参数量：{self.parameter_size}",
            f"  量化：{self.quantization_level}",
            f"  上下文：{self.context_length} tokens",
            f"  修改时间：{self.modified_at}"
        ]
        return "\n".join(lines)

    @staticmethod
    def _format_size(mb: int) -> str:
        """格式化大小显示"""
        if mb >= 1024 * 1024:
            return f"{mb / (1024 * 1024):.1f} GB"
        elif mb >= 1024:
            return f"{mb / 1024:.1f} GB"
        else:
            return f"{mb} MB"


class OllamaClientError(Exception):
    """Ollama 客户端错误基类"""
    pass


class ConnectionError(OllamaClientError):
    """连接错误"""
    pass


class ModelNotFoundError(OllamaClientError):
    """模型未找到"""
    pass


class OllamaClient:
    """Ollama API 客户端

    示例用法：
        client = OllamaClient(host="http://localhost:11434")

        # 检查连接
        if not client.is_available():
            print("Ollama 服务未运行")

        # 获取模型列表
        models = client.list_models()
        for model in models:
            print(model)

        # 获取模型详情
        model_info = client.get_model_info("llama3.2")
        print(f"参数量：{model_info.parameter_size}")
    """

    def __init__(self, host: str = "http://localhost:11434", timeout: int = 300):
        """
        Args:
            host: Ollama 服务地址
            timeout: 请求超时时间（秒）
        """
        self.host = host.rstrip('/')
        self.timeout = timeout
        self.base_url = f"{self.host}/api"

        # 缓存
        self._model_cache: Dict[str, ModelInfo] = {}
        self._models_list: Optional[List[ModelInfo]] = None

    @property
    def models_endpoint(self) -> str:
        """模型 API 端点"""
        return f"{self.base_url}/tags"

    @property
    def show_endpoint(self) -> str:
        """模型详情 API 端点"""
        return f"{self.base_url}/show"

    def is_available(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            response = requests.get(
                f"{self.host}/api/tags",
                timeout=self.timeout
            )
            return response.status_code == 200
        except requests.exceptions.ConnectionError:
            return False
        except Exception:
            return False

    def list_models(self, force_refresh: bool = False) -> List[ModelInfo]:
        """
        获取所有已下载的模型列表

        Args:
            force_refresh: 是否强制刷新缓存

        Returns:
            List[ModelInfo]: 模型信息列表

        Raises:
            ConnectionError: 无法连接到 Ollama 服务
        """
        if self._models_list is not None and not force_refresh:
            return self._models_list

        try:
            response = requests.get(
                f"{self.host}/api/tags",
                timeout=self.timeout
            )
            response.raise_for_status()

            data = response.json()
            models_data = data.get("models", [])

            models = []
            for model_data in models_data:
                model = self._parse_model_data(model_data)
                models.append(model)

                # 填充缓存
                if model.name:
                    self._model_cache[model.name] = model

            self._models_list = models
            return models

        except requests.exceptions.ConnectionError:
            raise ConnectionError(
                f"无法连接到 Ollama 服务：{self.host}\n"
                "请确保 Ollama 正在运行：ollama serve"
            )
        except Exception as e:
            raise ConnectionError(f"获取模型列表失败：{e}")

    def get_model_info(self, model_name: str, force_refresh: bool = False) -> Optional[ModelInfo]:
        """
        获取特定模型的详细信息

        Args:
            model_name: 模型名称（可选带标签，如 llama3.2:3b）
            force_refresh: 是否强制从服务端获取最新信息

        Returns:
            ModelInfo: 模型信息，如果模型不存在则返回 None

        Raises:
            ModelNotFoundError: 模型未找到
            ConnectionError: 无法连接到 Ollama 服务
        """
        # 检查缓存
        if model_name in self._model_cache and not force_refresh:
            return self._model_cache[model_name]

        try:
            # 调用 Show 端点获取详细信息
            response = requests.post(
                f"{self.host}/api/show",
                json={"name": model_name},
                timeout=self.timeout
            )

            if response.status_code == 404:
                raise ModelNotFoundError(f"模型未找到：{model_name}")

            response.raise_for_status()

            data = response.json()
            model_info = self._parse_show_response(data, model_name)

            # 更新缓存
            self._model_cache[model_name] = model_info

            return model_info

        except requests.exceptions.ConnectionError:
            raise ConnectionError(f"无法连接到 Ollama 服务")
        except ModelNotFoundError:
            raise
        except Exception as e:
            raise ConnectionError(f"获取模型详情失败：{e}")

    def _parse_model_data(self, model_data: Dict[str, Any]) -> ModelInfo:
        """从列表响应解析模型数据"""
        model = ModelInfo()
        model.name = model_data.get("name", "")
        model.size_mb = model_data.get("size", 0) // (1024 * 1024)
        model.digest = model_data.get("digest", "")[:12]  # 只显示前 12 位
        model.modified_at = model_data.get("modified_at", "")

        # 提取模型详细信息
        parent_model = model_data.get("parent_model", "")
        format = model_data.get("format", "")
        family = model_data.get("family", "")

        model.details = {
            "parent_model": parent_model,
            "format": format,
            "family": family
        }

        # 尝试解析参数量（从名称中推断）
        if model.name:
            param_match = self._extract_parameter_size(model.name)
            if param_match:
                model.details["parameter_size"] = param_match

            # 尝试解析量化级别（从名称中推断）
            quant_match = self._extract_quantization(model.name)
            if quant_match:
                model.details["quantization_level"] = quant_match

        return model

    def _parse_show_response(self, data: Dict[str, Any], name: str) -> ModelInfo:
        """从 Show 端点响应解析模型详情"""
        model = ModelInfo()
        model.name = name
        model.digest = data.get("digest", "")[:12]
        model.modified_at = data.get("modified_at", "")

        # 从 info 字段解析详细信息
        info = data.get("details", {})
        model.details.update(info)

        # 大小转换
        if "size" in data:
            model.size_mb = data["size"] // (1024 * 1024)

        # 许可证
        model.license = data.get("license", "")

        # 模型文件列表
        model_details = data.get("details", {})
        if model_details:
            # 更新参数量
            if "parameter_size" not in model.details:
                model.details["parameter_size"] = model_details.get("parameter_size", "unknown")

        return model

    def _extract_parameter_size(self, model_name: str) -> Optional[str]:
        """从模型名称中提取参数量"""
        import re

        # 常见模式：3b, 7b, 13b, 30b, 70b, etc.
        pattern = r':?(\d+)(?:\.?\d*)?b\b'
        match = re.search(pattern, model_name.lower())

        if match:
            param = match.group(1)
            decimal = match.group(2) if len(match.groups()) > 1 else ""

            if decimal:
                return f"{param}.{decimal}B"
            else:
                return f"{param}B"

        return None

    def _extract_quantization(self, model_name: str) -> Optional[str]:
        """从模型名称中提取量化级别"""
        import re

        # 常见模式：q4_0, q5_k_m, q8_0, f16, f32
        patterns = [
            r'q4[_-]?([0-9k_]+)?',
            r'q5[_-]?([0-9k_]+)?',
            r'q6[_-]?([0-9k_]+)?',
            r'q8[_-]?0?',
            r'f16',
            r'f32',
        ]

        for pattern in patterns:
            match = re.search(pattern, model_name.lower())
            if match:
                quant = match.group(0)
                # 标准化格式
                if "q4_" not in quant and "q5_" not in quant:
                    quant = quant.replace("-", "_")
                return quant.upper() if "Q" not in quant else quant

        return None

    def test_inference(self, model_name: str, prompt: str = "Hello", num_predict: int = 32) -> Tuple[bool, str]:
        """
        测试模型推理功能（简单测试）

        Args:
            model_name: 模型名称
            prompt: 测试提示词
            num_predict: 生成 token 数量

        Returns:
            Tuple[bool, str]: (成功标志，响应内容或错误信息)
        """
        try:
            response = requests.post(
                f"{self.host}/api/generate",
                json={
                    "model": model_name,
                    "prompt": prompt,
                    "stream": False,
                    "num_predict": num_predict
                },
                timeout=self.timeout
            )

            if response.status_code == 200:
                data = response.json()
                return True, data.get("response", "")
            else:
                return False, f"HTTP {response.status_code}: {response.text}"

        except Exception as e:
            return False, str(e)

    def clear_cache(self):
        """清除模型缓存"""
        self._model_cache.clear()
        self._models_list = None


if __name__ == "__main__":
    # 本地测试入口
    print("Atropine - Ollama 客户端测试")
    print("=" * 50)

    client = OllamaClient()

    # 检查连接
    if client.is_available():
        print("[✓] Ollama 服务可用")

        # 获取模型列表
        try:
            models = client.list_models()
            print(f"\n发现 {len(models)} 个模型:")

            for model in models:
                print(f"\n{model}")

        except ConnectionError as e:
            print(f"[✗] 获取模型列表失败：{e}")
    else:
        print("[✗] Ollama 服务不可用")
        print("\n请确保 Ollama 正在运行:")
        print("  ollama serve")
