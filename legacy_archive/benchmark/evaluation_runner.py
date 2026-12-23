# Atropine 阿托品 - 评测执行器

"""
evaluation_runner.py - 批量评测执行器

提供：
- 模型推理接口（Ollama）
- 批量评测调度
- 资源监控集成
- 结果持久化
"""

import json
import time
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

try:
    from model_manager.ollama_client import OllamaClient
    from benchmark.testset_loader import TestItem, TestSetConfig
    from benchmark.scorers.base_scorer import BaseScorer
except ImportError:
    pass


@dataclass
class BenchmarkResult:
    """单次评测结果记录"""
    run_id: str = ""                          # 运行 ID
    timestamp: str = ""                       # 时间戳 ISO 格式

    # 硬件信息
    cpu_model: str = ""
    gpu_model: str = ""
    total_memory_mb: int = 0

    # 模型信息
    model_name: str = ""                      # 被评测模型名称
    model_source: str = "ollama"              # ollama/custom

    # 测试集信息
    testset_name: str = ""                    # 测试集名称
    total_questions: int = 0                  # 题目总数
    questions_completed: int = 0              # 已完成的题目数

    # 性能指标
    avg_tokens_per_second: float = 0.0        # 平均速度（tokens/s）
    avg_ttft_ms: float = 0.0                  # 平均首字延迟（毫秒）
    peak_gpu_memory_mb: int = 0               # GPU 显存峰值
    peak_cpu_percent: float = 0.0             # CPU 使用率峰值
    peak_ram_mb: int = 0                      # 内存峰值 (MB)

    # 评分指标
    avg_score: float = 0.0                    # 平均得分 (0-1)
    normalized_score: float = 0.0             # 归一化得分 (0-100)
    items_evaluated: List[Dict[str, Any]] = field(default_factory=list)

    # 错误统计
    error_count: int = 0
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            "hardware": {
                "cpu": self.cpu_model,
                "gpu": self.gpu_model,
                "total_memory_mb": self.total_memory_mb
            },
            "model": {
                "name": self.model_name,
                "source": self.model_source
            },
            "testset": {
                "name": self.testset_name,
                "total_questions": self.total_questions,
                "completed": self.questions_completed
            },
            "performance": {
                "avg_tokens_per_second": self.avg_tokens_per_second,
                "avg_ttft_ms": self.avg_ttft_ms,
                "peak_gpu_memory_mb": self.peak_gpu_memory_mb,
                "peak_cpu_percent": self.peak_cpu_percent,
                "peak_ram_mb": self.peak_ram_mb
            },
            "accuracy": {
                "avg_score": self.avg_score,
                "normalized_score": self.normalized_score,
                "items_evaluated": self.items_evaluated
            },
            "errors": {
                "count": self.error_count,
                "details": self.errors
            }
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


class ResourceMonitor:
    """资源监控器"""

    def __init__(self):
        self._peak_gpu_mb = 0
        self._peak_cpu_percent = 0.0
        self._peak_ram_mb = 0
        self._start_time = None
        self._cpu_samples = []
        self._ram_samples = []

    def start(self):
        """开始监控"""
        self._start_time = time.time()

        # 采样初始 CPU 使用率
        import psutil
        try:
            cpu_pct = psutil.cpu_percent(interval=0.1)
            self._cpu_samples.append(cpu_pct)

            mem = psutil.virtual_memory()
            self._ram_samples.append(mem.used / (1024 * 1024))  # MB

            self._record_ram_usage(mem.used / (1024 * 1024))
        except Exception:
            pass

    def sample(self):
        """采集一次样本 (CPU + 内存 + GPU)"""
        import psutil

        # CPU 使用率
        try:
            cpu_pct = psutil.cpu_percent(interval=0.1)
            self._cpu_samples.append(cpu_pct)
            self._record_cpu(cpu_pct)
        except Exception as e:
            print(f"[CPU 采样错误] {e}")

        # 内存使用
        try:
            mem = psutil.virtual_memory()
            used_mb = mem.used / (1024 * 1024)
            self._ram_samples.append(used_mb)
            self._record_ram_usage(used_mb)
        except Exception as e:
            print(f"[内存采样错误] {e}")

        # GPU 显存使用（通过 nvidia-smi，兼容性好）
        try:
            import subprocess
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                used_mb = int(result.stdout.strip().split('\n')[0].strip())
                self._record_gpu_memory(used_mb)
        except Exception:
            pass

    def _record_cpu(self, percent: float):
        if percent > self._peak_cpu_percent:
            self._peak_cpu_percent = percent

    def _record_ram_usage(self, mb: float):
        if mb > self._peak_ram_mb:
            self._peak_ram_mb = mb

    def _record_gpu_memory(self, mb: int):
        if mb > self._peak_gpu_mb:
            self._peak_gpu_mb = mb

    def get_peak_gpu_mb(self) -> int:
        return self._peak_gpu_mb

    def get_peak_cpu_percent(self) -> float:
        return round(self._peak_cpu_percent, 1)

    def get_peak_ram_mb(self) -> int:
        return int(self._peak_ram_mb)

    def reset(self):
        self._peak_gpu_mb = 0
        self._peak_cpu_percent = 0.0
        self._peak_ram_mb = 0
        self._start_time = None
        self._cpu_samples = []
        self._ram_samples = []


class EvaluationRunner:
    """评测执行器

    负责协调整个评测流程：
    1. 加载模型和测试集
    2. 逐个题目进行推理
    3. 采集性能指标
    4. 评分并生成报告

    示例用法：
        runner = EvaluationRunner()

        result = runner.run(
            model_name="llama3.2",
            testset=test_items,
            scorer=scorer
        )

        print(result.to_json())
    """

    def __init__(self, output_dir: Optional[str] = None):
        """
        Args:
            output_dir: 结果输出目录，默认为当前目录/data/results
        """
        self.output_dir = Path(output_dir) if output_dir else Path(__file__).parent.parent / "data" / "results"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.ollama_client: Optional[OllamaClient] = None
        self.resource_monitor = ResourceMonitor()

        self._running = False
        self._progress_callback: Optional[Callable[[int, int], None]] = None

    def initialize_ollama(self, host: str = "http://localhost:11434"):
        """初始化 Ollama 客户端"""
        try:
            self.ollama_client = OllamaClient(host=host)
            return self.ollama_client.is_available()
        except Exception as e:
            print(f"[评测引擎警告] Ollama 初始化失败：{e}")
            return False

    def set_progress_callback(self, callback: Callable[[int, int], None]):
        """设置进度回调函数

        Args:
            callback: (current, total) -> None
        """
        self._progress_callback = callback

    def run(self,
            model_name: str,
            testset: List[TestItem],
            scorer: BaseScorer,
            ollama_host: str = "http://localhost:11434",
            testset_config: Optional[TestSetConfig] = None) -> BenchmarkResult:
        """
        执行完整评测流程

        Args:
            model_name: 要评测的模型名称
            testset: 测试题目列表
            scorer: 评分器实例
            ollama_host: Ollama 服务地址
            testset_config: 测试集配置

        Returns:
            BenchmarkResult: 评测结果对象
        """
        # 首先初始化 Ollama 客户端
        if not self.initialize_ollama(ollama_host):
            raise RuntimeError("Ollama 客户端初始化失败，请确保 Ollama 正在运行")

        self._running = True
        self.resource_monitor.reset()

        # 生成运行 ID
        run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        result = BenchmarkResult(
            run_id=run_id,
            timestamp=datetime.now().isoformat(),
            model_name=model_name,
            testset_name=testset_config.name if testset_config else "Unknown"
        )

        # 尝试获取硬件信息
        if self.ollama_client and hasattr(self.ollama_client, 'list_models'):
            try:
                models = self.ollama_client.list_models()
                for m in models:
                    if m.name == model_name or model_name in m.name:
                        result.gpu_model = m.model if hasattr(m, 'model') else "N/A"
                        break
            except Exception:
                pass

        # 开始资源监控
        self.resource_monitor.start()

        total_questions = len(testset)
        completed = 0
        scores = []
        tokens_per_second_list = []
        ttft_list = []
        errors = []

        print(f"\n[{run_id}] 开始评测模型：{model_name}")
        print(f"[{run_id}] 题目数量：{total_questions}")

        try:
            for idx, item in enumerate(testset):
                if not self._running:
                    break

                # 采样资源使用情况
                self.resource_monitor.sample()

                current = idx + 1
                if self._progress_callback:
                    self._progress_callback(current, total_questions)

                # 执行单题评测
                item_result = self._evaluate_single_item(model_name, item, scorer)

                if item_result["success"]:
                    completed += 1
                    scores.append(item_result["score"])
                    tokens_per_second_list.append(item_result.get("tokens_per_second", 0))
                    ttft_list.append(item_result.get("ttft_ms", 0))
                    result.items_evaluated.append(item_result)

                else:
                    errors.append(f"Q{idx+1}: {item_result['error']}")
                    result.error_count += 1

                # 计算进度百分比
                progress = (completed / total_questions * 100) if total_questions > 0 else 0
                print(f"\r[{run_id}] 进度：{completed}/{total_questions} ({progress:.1f}%)", end="")

        finally:
            self._running = False

        # 计算汇总指标
        if scores:
            result.avg_score = sum(scores) / len(scores)
            result.normalized_score = self._normalize_score(result.avg_score)
            result.questions_completed = completed

        if tokens_per_second_list:
            result.avg_tokens_per_second = sum(tokens_per_second_list) / len(tokens_per_second_list)

        if ttft_list:
            result.avg_ttft_ms = sum(ttft_list) / len(ttft_list)

        # 记录资源监控数据
        result.peak_gpu_memory_mb = self.resource_monitor.get_peak_gpu_mb()
        result.peak_cpu_percent = self.resource_monitor.get_peak_cpu_percent()
        result.peak_ram_mb = self.resource_monitor.get_peak_ram_mb()

        result.total_questions = total_questions
        result.errors = errors[:10]  # 限制错误列表长度

        # 保存结果
        self._save_result(result)

        print("\n")
        print(f"[{run_id}] 评测完成！")
        print(f"  完成题目：{completed}/{total_questions}")
        print(f"  平均得分：{result.avg_score:.3f} ({result.normalized_score:.1f})")
        print(f"  平均速度：{result.avg_tokens_per_second:.1f} tokens/s")
        print(f"  CPU 峰值：{result.peak_cpu_percent}%")
        print(f"  内存峰值：{result.peak_ram_mb} MB")

        return result

    def _evaluate_single_item(self, model_name: str, item: TestItem,
                              scorer: BaseScorer) -> Dict[str, Any]:
        """评估单个题目"""
        start_time = time.time()

        try:
            # 调用 Ollama API
            response_text, tokens_generated, ttft_ms = self._generate_response(model_name, item.question)

            # 使用评分器评分
            score_result = scorer.score(response_text, item.expected_answer or item.answer_criteria or "")

            elapsed_time = time.time() - start_time
            tokens_per_second = tokens_generated / elapsed_time if elapsed_time > 0 else 0

            # 资源监控已在 run() 循环中通过 sample() 采样
            return {
                "success": True,
                "question_id": item.id,
                "question": item.question[:50] + "...",
                "response": response_text[:100] + "...",
                "score": score_result.score,
                "normalized_score": score_result.normalized_score,
                "is_correct": score_result.is_correct,
                "explanation": score_result.explanation,
                "tokens_generated": tokens_generated,
                "tokens_per_second": round(tokens_per_second, 2),
                "ttft_ms": round(ttft_ms, 2),
                "elapsed_seconds": round(elapsed_time, 3)
            }

        except Exception as e:
            return {
                "success": False,
                "question_id": item.id,
                "error": str(e)
            }

    def _generate_response(self, model_name: str, prompt: str) -> tuple:
        """
        调用 Ollama 生成响应

        Returns:
            Tuple[str, int, float]: (response_text, tokens_count, ttft_ms)
        """
        if not self.ollama_client:
            raise RuntimeError("Ollama 客户端未初始化")

        url = f"{self.ollama_client.host}/api/generate"

        start_time = time.time()
        first_token_time = None

        # 流式生成
        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": 0.7,
                "num_predict": 1024
            }
        }

        collected_tokens = []

        try:
            with requests.post(url, json=payload, stream=True, timeout=300) as response:
                response.raise_for_status()

                for chunk in response.iter_lines():
                    if chunk:
                        try:
                            data = json.loads(chunk.decode('utf-8'))
                            token_text = data.get("response", "")
                            collected_tokens.append(token_text)

                            # 记录首字延迟
                            if first_token_time is None and token_text:
                                first_token_time = time.time()

                        except json.JSONDecodeError:
                            continue

        except Exception as e:
            raise RuntimeError(f"生成失败：{e}")

        response_text = "".join(collected_tokens)
        tokens_count = len(collected_tokens)
        ttft_ms = (first_token_time - start_time) * 1000 if first_token_time else 0

        return response_text, tokens_count, ttft_ms

    def _save_result(self, result: BenchmarkResult):
        """保存评测结果到文件"""
        timestamp = result.timestamp.replace(":", "-")
        filename = f"{result.run_id}.json"
        filepath = self.output_dir / filename

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(result.to_json(indent=2))
            print(f"[结果已保存] {filepath}")
        except Exception as e:
            print(f"[保存失败] {e}")

    def _normalize_score(self, score: float) -> float:
        """将分数归一化到 0-100"""
        return round(max(0, min(score, 1)) * 100, 2)

    def stop(self):
        """停止当前评测任务"""
        self._running = False


if __name__ == "__main__":
    print("测试评测引擎加载")
