# Atropine 阿托品 - 测试集加载器

"""
testset_loader.py - 测试集加载与管理系统

提供：
- IFEval 内置测试集支持
- MMLU-Pro 子集支持
- 自定义 JSON 测试集导入
- 测试集配置管理
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional, Iterator, Callable
from dataclasses import dataclass, field
from datetime import datetime
import hashlib


@dataclass
class TestItem:
    """单个测试题目数据结构"""
    id: str = ""                          # 题目唯一 ID
    question: str = ""                    # 问题/提示词
    expected_answer: Optional[str] = None # 参考答案（可选）
    answer_criteria: Optional[str] = None # 评分标准/规则
    task_type: str = "general"            # 任务类型 (ifeval/mmlu/math/general)
    metadata: Dict[str, Any] = field(default_factory=dict)  # 额外元数据

    def __hash__(self):
        return hash(self.id)

    def __eq__(self, other):
        if not isinstance(other, TestItem):
            return False
        return self.id == other.id

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "question": self.question,
            "expected_answer": self.expected_answer,
            "answer_criteria": self.answer_criteria,
            "task_type": self.task_type,
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TestItem":
        return cls(**data)

    def __str__(self) -> str:
        preview = self.question[:60] + "..." if len(self.question) > 60 else self.question
        return f"[{self.id}] {preview}"


@dataclass
class TestSetConfig:
    """测试集配置文件结构"""
    name: str = ""                        # 测试集名称
    description: str = ""                 # 描述
    version: str = "1.0"                  # 版本号
    created_at: str = ""                  # 创建时间 ISO 格式
    total_questions: int = 0              # 题目总数

    # 评测参数
    subset_size: int = 0                  # 抽样数量（0=全部）
    task_types: List[str] = field(default_factory=list)  # 任务类型过滤
    max_prompt_length: int = 4096         # 最大提示词长度
    num_retries: int = 3                  # 重试次数

    # 评分配置
    scoring_method: str = "auto"          # auto/literal_match/llm_judge
    llm_judge_model: Optional[str] = None # LLM-as-Judge 模型名

    @property
    def is_subset_mode(self) -> bool:
        return self.subset_size > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "created_at": self.created_at,
            "total_questions": self.total_questions,
            "subset_size": self.subset_size,
            "task_types": self.task_types,
            "max_prompt_length": self.max_prompt_length,
            "num_retries": self.num_retries,
            "scoring_method": self.scoring_method,
            "llm_judge_model": self.llm_judge_model
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TestSetConfig":
        return cls(**{k: v for k, v in data.items() if k in cls.__annotations__})


class TestSetLoader:
    """测试集加载器

    支持：
    - 内置测试集（IFEval、MMLU-Pro 等）
    - 自定义 JSON 测试集
    - 测试集抽样与过滤

    示例用法：
        loader = TestSetLoader()

        # 加载 IFEval
        testset = loader.load_builtin("ifeval", subset_size=50)

        # 加载自定义测试集
        testset = loader.load_custom("/path/to/testset.json")

        # 遍历测试题目
        for item in testset:
            print(item.question)
    """

    # 内置测试集存储路径
    BUILTIN_DATASETS_PATH = Path(__file__).parent / "datasets"

    def __init__(self):
        self._loaded_testsets: Dict[str, List[TestItem]] = {}
        self._configs: Dict[str, TestSetConfig] = {}

        # 确保数据集目录存在
        self.BUILTIN_DATASETS_PATH.mkdir(parents=True, exist_ok=True)

    def load_builtin(self, name: str, **kwargs) -> List[TestItem]:
        """
        加载内置测试集

        Args:
            name: 测试集名称 (ifeval/mmlu_pro/livebench)
            **kwargs: 配置选项

        Returns:
            List[TestItem]: 题目列表
        """
        method_name = f"_load_builtin_{name.lower()}"
        method = getattr(self, method_name, None)

        if method:
            try:
                items = method(**kwargs)
                config = self._create_config_from_kwargs(name, kwargs, len(items))
                self._save_loaded_testset(name, items, config)
                return items
            except Exception as e:
                print(f"[测试集加载错误] {name}: {e}")
                return []

        raise ValueError(f"未知内置测试集：{name}")

    def load_custom(self, path: str) -> List[TestItem]:
        """
        加载自定义 JSON 测试集

        Args:
            path: JSON 文件路径

        Returns:
            List[TestItem]: 题目列表
        """
        test_path = Path(path)

        if not test_path.exists():
            raise FileNotFoundError(f"测试集文件不存在：{path}")

        try:
            with open(test_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 解析题目列表
            items = self._parse_json_testset(data, str(test_path))

            # 生成配置
            config = TestSetConfig(
                name=test_path.stem,
                description=data.get("description", ""),
                total_questions=len(items),
                created_at=datetime.now().isoformat(),
                subset_size=0,  # 自定义通常是全部
                scoring_method=data.get("scoring_method", "auto")
            )

            self._save_loaded_testset(str(test_path), items, config)
            return items

        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 格式错误：{e}")
        except Exception as e:
            raise ValueError(f"加载测试集失败：{e}")

    def _parse_json_testset(self, data: Dict[str, Any], source: str) -> List[TestItem]:
        """解析 JSON 格式的测试集"""
        items = []

        # 支持多种 JSON 格式
        questions = data.get("questions", []) or data.get("items", []) or data.get("test_cases", [])

        for idx, q in enumerate(questions):
            if isinstance(q, dict):
                # 直接从字典提取字段
                item_id = q.get("id", f"{source}_{idx}")
                question = q.get("question", q.get("prompt", ""))
                expected = q.get("expected_answer", q.get("answer", q.get("reference", "")))
                criteria = q.get("criteria", q.get("scoring_rule", ""))
                task_type = q.get("task_type", "general")
                metadata = q.get("metadata", {})
            elif isinstance(q, str):
                # 纯字符串格式
                item_id = f"{source}_{idx}"
                question = q
                expected = ""
                criteria = ""
                task_type = "general"
                metadata = {}
            else:
                continue

            item = TestItem(
                id=item_id,
                question=question,
                expected_answer=expected,
                answer_criteria=criteria,
                task_type=task_type,
                metadata=metadata
            )

            items.append(item)

        return items

    def apply_sampling(self, items: List[TestItem], size: int) -> List[TestItem]:
        """
        对测试集进行抽样

        Args:
            items: 原始题目列表
            size: 目标抽样数量（0=保持原样）

        Returns:
            List[TestItem]: 抽样后的题目列表
        """
        if size <= 0 or size >= len(items):
            return items

        import random

        # 使用确定性随机种子（基于测试集名称哈希）
        seed = hash(tuple(items[i].id for i in range(min(10, len(items))))) % (2**32)
        rng = random.Random(seed)

        indices = list(range(len(items)))
        rng.shuffle(indices)

        return [items[i] for i in indices[:size]]

    def filter_by_task_type(self, items: List[TestItem], types: List[str]) -> List[TestItem]:
        """
        按任务类型过滤

        Args:
            items: 原始题目列表
            types: 要保留的任务类型列表

        Returns:
            List[TestItem]: 过滤后的题目列表
        """
        if not types:
            return items

        return [item for item in items if item.task_type in types]

    def get_all_builtin_names(self) -> List[str]:
        """获取所有可用的内置测试集名称"""
        return ["ifeval", "mmlu_pro", "livebench"]

    def create_empty_testset(self, name: str) -> List[TestItem]:
        """创建一个空的测试集用于后续添加题目"""
        return []

    def add_to_testset(self, testset: List[TestItem], item: TestItem) -> List[TestItem]:
        """向测试集添加题目"""
        testset.append(item)
        return testset

    def merge_testsets(self, *testsets: List[TestItem]) -> List[TestItem]:
        """合并多个测试集"""
        result = []
        seen_ids = set()

        for ts in testsets:
            for item in ts:
                if item.id not in seen_ids:
                    result.append(item)
                    seen_ids.add(item.id)

        return result

    def _save_loaded_testset(self, name: str, items: List[TestItem], config: TestSetConfig):
        """保存已加载的测试集到缓存"""
        self._loaded_testsets[name] = items
        self._configs[name] = config

    def _create_config_from_kwargs(self, name: str, kwargs: Dict, count: int) -> TestSetConfig:
        """从参数创建配置"""
        return TestSetConfig(
            name=name,
            description=f"内置测试集：{name}",
            total_questions=count,
            subset_size=kwargs.get("subset_size", 0),
            created_at=datetime.now().isoformat()
        )

    # ==================== 内置测试集实现 ====================

    def _load_builtin_ifeval(self, subset_size: int = 50) -> List[TestItem]:
        """
        IFEval 指令遵循测试集

        IFEval 测试模型是否遵循给定的指令约束，如：
        - 包含特定单词次数
        - 使用特定标点符号
        - 段落数量要求
        """
        items = []

        # 示例 IFEval 题目（实际应从官方数据源加载）
        sample_questions = [
            {
                "question": "Write a paragraph about artificial intelligence. In your response, the word \"AI\" should appear exactly 3 times.",
                "task_type": "ifeval_word_count",
                "answer_criteria": "Count occurrences of 'AI' (case-insensitive) in response. Should be exactly 3."
            },
            {
                "question": "Explain the concept of neural networks. Your response must end with a question mark.",
                "task_type": "ifeval_suffix",
                "answer_criteria": "Response must end with '?' character."
            },
            {
                "question": "List three benefits of exercise. Format your response as a numbered list with exactly 3 items.",
                "task_type": "ifeval_list_count",
                "answer_criteria": "Must have exactly 3 numbered/listed items."
            },
            {
                "question": "Summarize climate change. Include at least one statistic from the year 2020 or later.",
                "task_type": "ifeval_statistic",
                "answer_criteria": "Must include a year-based statistic from 2020+."
            },
            {
                "question": "Write a poem about technology. Use at least two different colors in your poem.",
                "task_type": "ifeval_color",
                "answer_criteria": "Must mention at least 2 color words."
            }
        ]

        for sq in sample_questions:
            item = TestItem(
                id=f"ifeval_sample_{len(items)+1}",
                question=sq["question"],
                answer_criteria=sq["answer_criteria"],
                task_type=sq["task_type"]
            )
            items.append(item)

        # 如果样本不足，返回空列表并提示用户导入完整数据集
        if len(items) < subset_size:
            print(f"[提示] 内置样本只有 {len(items)} 题，请求 {subset_size} 题")
            print("建议使用自定义测试集或下载完整 IFEval 数据集")

        # 应用抽样
        return self.apply_sampling(items, subset_size)

    def _load_builtin_mmlu_pro(self, subset_size: int = 100, domains: List[str] = None) -> List[TestItem]:
        """
        MMLU-Pro 知识推理测试集

        MMLU (Massive Multitask Language Understanding) 测试多领域知识：
        - stem: 科学、技术、工程、数学
        - humanities: 人文
        - social_sciences: 社会科学
        - other: 其他
        """
        items = []

        # 示例 MMLU 题目（多选择题格式）
        domain_samples = {
            "stem": [
                {
                    "question": "What is the value of π (pi) rounded to two decimal places?",
                    "expected_answer": "3.14",
                    "task_type": "mmlu_stem_mathematics"
                },
                {
                    "question": "In physics, what does F = ma represent?",
                    "expected_answer": "Newton's second law of motion",
                    "task_type": "mmlu_stem_physics"
                }
            ],
            "humanities": [
                {
                    "question": "Who wrote the play 'Romeo and Juliet'?",
                    "expected_answer": "William Shakespeare",
                    "task_type": "mmlu_humanities_literature"
                },
                {
                    "question": "What was the primary cause of World War I?",
                    "expected_answer": "Assassination of Archduke Franz Ferdinand",
                    "task_type": "mmlu_humanities_history"
                }
            ],
            "social_sciences": [
                {
                    "question": "What is the basic unit of society in sociology?",
                    "expected_answer": "Family",
                    "task_type": "mmlu_social_sciences_sociology"
                }
            ]
        }

        selected_domains = domains if domains else list(domain_samples.keys())

        for domain in selected_domains:
            if domain in domain_samples:
                for qs in domain_samples[domain]:
                    item = TestItem(
                        id=f"mmlu_{domain}_{len(items)+1}",
                        question=qs["question"],
                        expected_answer=qs.get("expected_answer", ""),
                        task_type=qs["task_type"]
                    )
                    items.append(item)

        # 应用抽样
        return self.apply_sampling(items, subset_size)

    def _load_builtin_livebench(self, subset_size: int = 20) -> List[TestItem]:
        """
        LiveBench 持续评估测试集

        LiveBench 专注于抗污染和持续更新的评估任务
        """
        items = []

        # LiveBench 示例（简化版）
        livebench_samples = [
            {
                "question": "Describe a recent technological innovation from 2024 that has significantly impacted daily life.",
                "task_type": "livebench_recency",
                "answer_criteria": "Must reference an innovation from 2024 with specific details."
            },
            {
                "question": "Analyze the main arguments presented in a recent academic paper (published after 2023) about AI ethics.",
                "task_type": "livebench_academic",
                "answer_criteria": "Must cite specific arguments from post-2023 academic sources."
            }
        ]

        for lb in livebench_samples:
            item = TestItem(
                id=f"livebench_{len(items)+1}",
                question=lb["question"],
                answer_criteria=lb.get("answer_criteria", ""),
                task_type=lb["task_type"]
            )
            items.append(item)

        return self.apply_sampling(items, subset_size)

    def save_testset_json(self, items: List[TestItem], output_path: str, config: Optional[TestSetConfig] = None):
        """
        将测试集保存为 JSON 文件

        Args:
            items: 题目列表
            output_path: 输出文件路径
            config: 可选的配置信息
        """
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "version": "1.0",
            "created_at": datetime.now().isoformat(),
            "total_items": len(items)
        }

        if config:
            data.update(config.to_dict())

        data["questions"] = [item.to_dict() for item in items]

        with open(output, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        print(f"[测试集已保存] {output}")


if __name__ == "__main__":
    # 本地测试
    print("Atropine - 测试集加载器测试")
    print("=" * 50)

    loader = TestSetLoader()

    # 测试 IFEval
    print("\n【测试 IFEval 测试集】")
    ifeval_items = loader.load_builtin("ifeval", subset_size=5)
    print(f"加载了 {len(ifeval_items)} 道题")
    for item in ifeval_items[:2]:
        print(f"\n{item}")

    # 测试 MMLU-Pro
    print("\n【测试 MMLU-Pro 测试集】")
    mmlu_items = loader.load_builtin("mmlu_pro", subset_size=3, domains=["stem"])
    print(f"加载了 {len(mmlu_items)} 道题")
    for item in mmlu_items:
        print(f"\n{item}")

    # 测试可用测试集列表
    print("\n【可用的内置测试集】")
    for name in loader.get_all_builtin_names():
        print(f"  - {name}")
