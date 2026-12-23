# Atropine 阿托品 - 模型注册表

"""
model_registry.py - 本地模型注册与目录管理

提供：
- 本地模型注册（支持 Ollama + 自定义路径）
- 模型元数据持久化
- 快速查询接口
"""

import json
import os
from pathlib import Path
from typing import List, Optional, Dict, Any, Callable
from dataclasses import dataclass, field
from datetime import datetime
import shutil

try:
    import sqlite3
    SQLITE_AVAILABLE = True
except ImportError:
    SQLITE_AVAILABLE = False


@dataclass
class LocalModelInfo:
    """本地模型信息（扩展自 Ollama 模型）"""
    id: str = ""                      # 内部 ID（自动生成）
    name: str = ""                    # 模型名称
    source: str = "ollama"            # 来源 (ollama/custom)
    path_or_tag: str = ""             # Ollama 标签或本地路径
    size_mb: int = 0                  # 模型大小（MB）
    parameter_size: str = ""          # 参数量级
    quantization_level: str = ""      # 量化级别
    family: str = ""                  # 模型家族
    context_length: int = 4096        # 上下文长度
    added_at: str = ""                # 添加时间 ISO 格式
    last_used_at: str = ""            # 最后使用时间 ISO 格式
    usage_count: int = 0              # 使用次数
    tags: List[str] = field(default_factory=list)   # 用户标签
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "source": self.source,
            "path_or_tag": self.path_or_tag,
            "size_mb": self.size_mb,
            "parameter_size": self.parameter_size,
            "quantization_level": self.quantization_level,
            "family": self.family,
            "context_length": self.context_length,
            "added_at": self.added_at,
            "last_used_at": self.last_used_at,
            "usage_count": self.usage_count,
            "tags": self.tags,
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LocalModelInfo":
        return cls(**data)

    def __str__(self) -> str:
        lines = [
            f"【{self.name}]",
            f"  来源：{self.source}",
            f"  标识：{self.path_or_tag}",
            f"  大小：{self._format_size(self.size_mb)}",
            f"  参数量：{self.parameter_size}",
            f"  量化：{self.quantization_level}",
            f"  家族：{self.family}"
        ]

        if self.tags:
            lines.append(f"  标签：{', '.join(self.tags)}")

        return "\n".join(lines)

    @staticmethod
    def _format_size(mb: int) -> str:
        if mb >= 1024 * 1024:
            return f"{mb / (1024 * 1024):.1f} GB"
        elif mb >= 1024:
            return f"{mb / 1024:.1f} MB"
        else:
            return f"{mb} MB"


class ModelRegistryError(Exception):
    """注册表错误"""
    pass


class ModelCatalog:
    """内置模型目录（预定义常用模型配置）"""

    # 预定义模型模板
    MODEL_TEMPLATES = {
        "llama3.2:3b": {
            "family": "llama3",
            "parameter_size": "3B",
            "recommended_for": ["入门评测", "速度优先", "低显存环境"],
            "min_vram_mb": 4096,
            "estimated_speed": "fast"
        },
        "llama3.2:1b": {
            "family": "llama3",
            "parameter_size": "1B",
            "recommended_for": ["极速响应", "极低显存环境"],
            "min_vram_mb": 2048,
            "estimated_speed": "very_fast"
        },
        "llama3.1:8b": {
            "family": "llama3",
            "parameter_size": "8B",
            "recommended_for": ["平衡性能", "通用任务"],
            "min_vram_mb": 6144,
            "estimated_speed": "medium"
        },
        "mistral:7b": {
            "family": "mistral",
            "parameter_size": "7B",
            "recommended_for": ["代码生成", "推理任务"],
            "min_vram_mb": 6144,
            "estimated_speed": "medium"
        },
        "gemma2:2b": {
            "family": "gemma",
            "parameter_size": "2B",
            "recommended_for": ["轻量级任务", "教育用途"],
            "min_vram_mb": 3072,
            "estimated_speed": "fast"
        },
        "phi3:mini": {
            "family": "phi",
            "parameter_size": "3.8B",
            "recommended_for": ["紧凑模型", "高效推理"],
            "min_vram_mb": 4096,
            "estimated_speed": "medium"
        },
    }

    @classmethod
    def get_template(cls, model_name: str) -> Optional[Dict[str, Any]]:
        """获取预定义模型配置"""
        return cls.MODEL_TEMPLATES.get(model_name.lower())

    @classmethod
    def list_templates(cls) -> List[str]:
        """列出所有预定义模型"""
        return list(cls.MODEL_TEMPLATES.keys())


class ModelRegistry:
    """本地模型注册表

    示例用法：
        registry = ModelRegistry()

        # 同步 Ollama 模型到本地注册表
        registry.sync_from_ollama(client)

        # 添加自定义模型
        registry.add_custom_model(
            name="my-model",
            path="/path/to/model",
            tags=["private", "testing"]
        )

        # 查询模型列表
        models = registry.get_models(source="ollama")

        # 更新使用计数
        registry.increment_usage("llama3.2:3b")
    """

    DB_NAME = "model_registry.db"

    def __init__(self, db_path: Optional[str] = None):
        """
        Args:
            db_path: 数据库文件路径，默认在配置文件目录
        """
        # 确定数据库路径
        if db_path:
            self.db_path = Path(db_path)
        else:
            # 默认在项目根目录
            project_root = Path(__file__).parent.parent
            self.db_path = project_root / self.DB_NAME

        # 确保目录存在
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # 初始化数据库
        self._init_database()

    def _init_database(self):
        """初始化 SQLite 数据库"""
        if not SQLITE_AVAILABLE:
            print("[警告] SQLite 不可用，使用 JSON 后备方案")
            return

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS models (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source TEXT,
                    path_or_tag TEXT,
                    size_mb INTEGER,
                    parameter_size TEXT,
                    quantization_level TEXT,
                    family TEXT,
                    context_length INTEGER,
                    added_at TEXT,
                    last_used_at TEXT,
                    usage_count INTEGER,
                    tags TEXT,
                    metadata TEXT,
                    UNIQUE(name, source)
                )
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_source ON models(source)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_family ON models(family)
            """)

            conn.commit()
            conn.close()

        except Exception as e:
            print(f"[注册表错误] 数据库初始化失败：{e}")
            raise ModelRegistryError(f"无法初始化数据库：{e}")

    def sync_from_ollama(self, ollama_client) -> int:
        """
        从 Ollama 同步已下载的模型到本地注册表

        Args:
            ollama_client: OllamaClient 实例

        Returns:
            int: 新增的模型数量
        """
        count = 0

        try:
            models = ollama_client.list_models()

            for model in models:
                existing = self.get_model_by_name(model.name)

                if existing:
                    # 更新现有模型信息
                    self.update_model_metadata(existing.id, model.to_dict())
                else:
                    # 添加新模型
                    model_info = LocalModelInfo(
                        id=f"ollama_{model.name.replace(':', '_')}",
                        name=model.name,
                        source="ollama",
                        path_or_tag=model.name,
                        size_mb=model.size_mb,
                        parameter_size=model.parameter_size,
                        quantization_level=model.quantization_level,
                        family=model.family,
                        context_length=model.context_length,
                        added_at=datetime.now().isoformat(),
                        tags=["auto-synchronized"]
                    )

                    # 检查预定义模板
                    template = ModelCatalog.get_template(model.name.lower())
                    if template:
                        model_info.metadata.update(template)
                        model_info.tags.append("preset-recommended")

                    self.add_model(model_info)
                    count += 1

        except Exception as e:
            raise ModelRegistryError(f"同步 Ollama 模型失败：{e}")

        return count

    def add_model(self, model: LocalModelInfo, force: bool = False) -> bool:
        """
        添加模型到注册表

        Args:
            model: 模型信息对象
            force: 如果模型已存在则覆盖

        Returns:
            bool: 是否成功
        """
        if not SQLITE_AVAILABLE:
            # JSON 后备方案（简化实现）
            return self._add_model_json(model, force)

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            if force:
                cursor.execute("""
                    INSERT OR REPLACE INTO models VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    model.id, model.name, model.source, model.path_or_tag,
                    model.size_mb, model.parameter_size, model.quantization_level,
                    model.family, model.context_length, model.added_at,
                    model.last_used_at, model.usage_count,
                    json.dumps(model.tags), json.dumps(model.metadata)
                ))
            else:
                cursor.execute("""
                    INSERT OR IGNORE INTO models VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    model.id, model.name, model.source, model.path_or_tag,
                    model.size_mb, model.parameter_size, model.quantization_level,
                    model.family, model.context_length, model.added_at,
                    model.last_used_at, model.usage_count,
                    json.dumps(model.tags), json.dumps(model.metadata)
                ))

            conn.commit()
            conn.close()
            return True

        except Exception as e:
            raise ModelRegistryError(f"添加模型失败：{e}")

    def update_model_metadata(self, model_id: str, metadata: Dict[str, Any]) -> bool:
        """更新模型元数据"""
        if not SQLITE_AVAILABLE:
            return self._update_model_json(model_id, metadata)

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                UPDATE models SET
                    size_mb=?, parameter_size=?, quantization_level=?,
                    family=?, context_length=?, metadata=?
                WHERE id=?
            """, (
                metadata.get("size_mb"),
                metadata.get("parameter_size"),
                metadata.get("quantization_level"),
                metadata.get("family"),
                metadata.get("context_length"),
                json.dumps(metadata.get("details", {})),
                model_id
            ))

            conn.commit()
            conn.close()
            return True

        except Exception as e:
            raise ModelRegistryError(f"更新模型元数据失败：{e}")

    def increment_usage(self, model_id: str) -> bool:
        """增加模型使用次数并更新时间"""
        if not SQLITE_AVAILABLE:
            return self._increment_usage_json(model_id)

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                UPDATE models SET
                    usage_count = usage_count + 1,
                    last_used_at = ?
                WHERE id = ?
            """, (datetime.now().isoformat(), model_id))

            conn.commit()
            conn.close()
            return True

        except Exception as e:
            raise ModelRegistryError(f"更新使用计数失败：{e}")

    def get_model_by_id(self, model_id: str) -> Optional[LocalModelInfo]:
        """通过 ID 获取模型"""
        if not SQLITE_AVAILABLE:
            return self._get_model_json(model_id)

        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM models WHERE id = ?", (model_id,))
            row = cursor.fetchone()

            conn.close()

            if row:
                return self._row_to_model(row)
            return None

        except Exception as e:
            raise ModelRegistryError(f"查询模型失败：{e}")

    def get_model_by_name(self, name: str, source: Optional[str] = None) -> Optional[LocalModelInfo]:
        """通过名称获取模型"""
        if not SQLITE_AVAILABLE:
            return self._get_model_json_by_name(name)

        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            query = "SELECT * FROM models WHERE name = ?"
            params = [name]

            if source:
                query += " AND source = ?"
                params.append(source)

            cursor.execute(query, params)
            row = cursor.fetchone()

            conn.close()

            if row:
                return self._row_to_model(row)
            return None

        except Exception as e:
            raise ModelRegistryError(f"查询模型失败：{e}")

    def get_models(self, source: Optional[str] = None, limit: Optional[int] = None) -> List[LocalModelInfo]:
        """
        获取模型列表

        Args:
            source: 按来源过滤 (ollama/custom)
            limit: 限制返回数量

        Returns:
            List[LocalModelInfo]: 模型列表
        """
        if not SQLITE_AVAILABLE:
            return self._get_all_models_json()

        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            query = "SELECT * FROM models WHERE 1=1"
            params = []

            if source:
                query += " AND source = ?"
                params.append(source)

            if limit:
                query += " LIMIT ?"
                params.append(limit)

            query += " ORDER BY added_at DESC"

            cursor.execute(query, params)
            rows = cursor.fetchall()

            models = [self._row_to_model(row) for row in rows]

            conn.close()
            return models

        except Exception as e:
            raise ModelRegistryError(f"查询模型列表失败：{e}")

    def delete_model(self, model_id: str) -> bool:
        """删除模型"""
        if not SQLITE_AVAILABLE:
            return self._delete_model_json(model_id)

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("DELETE FROM models WHERE id = ?", (model_id,))
            conn.commit()
            conn.close()
            return True

        except Exception as e:
            raise ModelRegistryError(f"删除模型失败：{e}")

    def search_models(self, query: str) -> List[LocalModelInfo]:
        """搜索模型（名称、标签、参数规模）"""
        if not SQLITE_AVAILABLE:
            return self._search_models_json(query)

        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            query_pattern = f"%{query}%"

            sql = """
                SELECT * FROM models
                WHERE name LIKE ? OR tags LIKE ? OR parameter_size LIKE ?
                ORDER BY usage_count DESC
            """

            cursor.execute(sql, (query_pattern, query_pattern, query_pattern))
            rows = cursor.fetchall()

            models = [self._row_to_model(row) for row in rows]

            conn.close()
            return models

        except Exception as e:
            raise ModelRegistryError(f"搜索模型失败：{e}")

    def _row_to_model(self, row: sqlite3.Row) -> LocalModelInfo:
        """将数据库行转换为 LocalModelInfo"""
        data = dict(row)
        data["tags"] = json.loads(data.get("tags", "[]"))
        data["metadata"] = json.loads(data.get("metadata", "{}"))

        return LocalModelInfo.from_dict(data)

    # ==================== JSON 后备方案 ====================

    def _json_file(self) -> Path:
        """JSON 数据存储文件"""
        return self.db_path.with_suffix('.json')

    def _load_json(self) -> Dict[str, Any]:
        """加载 JSON 数据"""
        json_path = self._json_file()
        if json_path.exists():
            with open(json_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"models": {}}

    def _save_json(self, data: Dict[str, Any]):
        """保存 JSON 数据"""
        json_path = self._json_file()
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _add_model_json(self, model: LocalModelInfo, force: bool = False) -> bool:
        data = self._load_json()
        if model.id not in data["models"] or force:
            data["models"][model.id] = model.to_dict()
            self._save_json(data)
            return True
        return False

    def _update_model_json(self, model_id: str, metadata: Dict[str, Any]) -> bool:
        data = self._load_json()
        if model_id in data["models"]:
            data["models"][model_id].update(metadata)
            self._save_json(data)
            return True
        return False

    def _get_model_json(self, model_id: str) -> Optional[LocalModelInfo]:
        data = self._load_json()
        if model_id in data["models"]:
            return LocalModelInfo.from_dict(data["models"][model_id])
        return None

    def _get_model_json_by_name(self, name: str) -> Optional[LocalModelInfo]:
        data = self._load_json()
        for model_data in data["models"].values():
            if model_data.get("name") == name:
                return LocalModelInfo.from_dict(model_data)
        return None

    def _get_all_models_json(self) -> List[LocalModelInfo]:
        data = self._load_json()
        return [LocalModelInfo.from_dict(m) for m in data["models"].values()]

    def _delete_model_json(self, model_id: str) -> bool:
        data = self._load_json()
        if model_id in data["models"]:
            del data["models"][model_id]
            self._save_json(data)
            return True
        return False

    def _increment_usage_json(self, model_id: str) -> bool:
        data = self._load_json()
        if model_id in data["models"]:
            data["models"][model_id]["usage_count"] = \
                data["models"][model_id].get("usage_count", 0) + 1
            data["models"][model_id]["last_used_at"] = datetime.now().isoformat()
            self._save_json(data)
            return True
        return False

    def _search_models_json(self, query: str) -> List[LocalModelInfo]:
        data = self._load_json()
        results = []
        query_lower = query.lower()

        for model_data in data["models"].values():
            if (query_lower in model_data.get("name", "").lower() or
                any(query_lower in tag.lower() for tag in model_data.get("tags", [])) or
                query_lower in model_data.get("parameter_size", "").lower()):
                results.append(LocalModelInfo.from_dict(model_data))

        return sorted(results, key=lambda x: x.usage_count, reverse=True)


if __name__ == "__main__":
    # 本地测试入口
    print("Atropine - 模型注册表测试")
    print("=" * 50)

    registry = ModelRegistry()

    # 显示预定义模板
    print("\n【预定义推荐模板】:")
    templates = ModelCatalog.list_templates()
    for template in templates[:5]:  # 只显示前 5 个
        print(f"  - {template}")

    # 尝试同步 Ollama 模型
    print("\n【尝试同步 Ollama 模型】:")
    try:
        from ollama_client import OllamaClient

        client = OllamaClient()
        if client.is_available():
            count = registry.sync_from_ollama(client)
            print(f"同步完成，新增 {count} 个模型")

            # 显示已注册模型
            models = registry.get_models()
            print(f"\n已注册模型总数：{len(models)}")

            for model in models[:3]:
                print(f"\n{model}")
        else:
            print("Ollama 服务未运行")

    except ImportError:
        print("Ollama 客户端未导入")
