#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Atropine Backend - Flask API Server

为 Flutter Web 客户端提供 RESTful API 接口：
- /api/hardware - 硬件信息扫描
- /api/models - 模型列表
- /api/benchmark - 评测引擎
- /api/recommend - AI 推荐
"""

from flask import Flask, jsonify, request
from flask_cors import CORS
import json
import os
import socket
from pathlib import Path

app = Flask(__name__)
CORS(app)  # 允许跨域请求

PROJECT_ROOT = Path(__file__).parent


@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查接口：同时探测后端自身状态与 Ollama 连通性"""
    # 探测 Ollama（超时 2 秒，避免健康检查卡住）
    ollama_ok, ollama_models = probe_ollama()

    return jsonify({
        'status': 'ok',
        'version': '0.4.0',
        'backend': 'running',
        'ollama_connected': ollama_ok,
        'ollama_models': ollama_models,
    })


def probe_ollama(timeout: float = 2.0):
    """探测本地 Ollama 服务是否可用，返回 (连通性, 模型数)"""
    try:
        # 快速 TCP 连通性检测（比发 HTTP 请求快且稳）
        with socket.create_connection(('127.0.0.1', 11434), timeout=timeout):
            pass
        return True, 'available'
    except Exception:
        return False, 'unreachable'


@app.route('/api/hardware', methods=['GET'])
def get_hardware():
    """获取硬件信息（包括 GPU 实时监控数据）"""
    try:
        from hardware_scanner import get_hardware_scanner

        scanner = get_hardware_scanner()
        if not scanner:
            return jsonify({'error': 'Hardware scanner unavailable'}), 500

        result = scanner.scan()

        # scan() 返回结构为 {'success','is_mock','data':{cpu,memory,gpu,os}}
        data = result.get('data', {}) if isinstance(result, dict) else {}

        return jsonify({
            'success': True,
            'is_mock': scanner.is_mock,
            'data': {
                'cpu': {
                    'model': data.get('cpu', {}).get('model', 'N/A'),
                    'cores': data.get('cpu', {}).get('cores', 0),
                    'threads': data.get('cpu', {}).get('threads', 0),
                    'frequency_mhz': data.get('cpu', {}).get('frequency_mhz', 0.0),
                },
                'memory': {
                    'total_gb': data.get('memory', {}).get('total_gb', 0.0),
                    'available_gb': data.get('memory', {}).get('available_gb', 0.0),
                    'used_percent': data.get('memory', {}).get('used_percent', 0.0),
                },
                'gpu': {
                    'model': data.get('gpu', {}).get('model', 'N/A'),
                    'vendor': data.get('gpu', {}).get('vendor', 'N/A'),
                    'total_memory_mb': data.get('gpu', {}).get('total_memory_mb', 0),
                    'current_memory_mb': data.get('gpu', {}).get('current_memory_mb', 0),
                    'memory_used_percent': data.get('gpu', {}).get('memory_used_percent', 0.0),
                    'temperature_c': data.get('gpu', {}).get('temperature_c', 0.0),
                    'gpu_load_percent': data.get('gpu', {}).get('gpu_load_percent', 0.0),
                    'driver_version': data.get('gpu', {}).get('driver_version', 'N/A'),
                    'cuda': data.get('gpu', {}).get('cuda', 'N/A'),
                    'accelerated': data.get('gpu', {}).get('accelerated', False),
                    'detect_note': data.get('gpu', {}).get('detect_note', ''),
                },
                'os': {
                    'name': data.get('os', {}).get('name', 'N/A'),
                    'version': data.get('os', {}).get('version', 'N/A'),
                    'architecture': data.get('os', {}).get('architecture', 'N/A'),
                    'is_64bit': data.get('os', {}).get('is_64bit', True),
                }
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/models', methods=['GET'])
def list_models():
    """获取 Ollama 模型列表"""
    try:
        from model_manager import OllamaClient

        # timeout 设短（5秒），避免 Ollama 响应慢时卡住后端
        client = OllamaClient(host='http://localhost:11434', timeout=5)

        if not client.is_available():
            return jsonify({
                'success': False,
                'connected': False,
                'models': []
            })

        models = client.list_models(force_refresh=True)

        return jsonify({
            'success': True,
            'connected': True,
            'models': [m.name for m in models],
            'count': len(models)
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/history', methods=['GET'])
def list_history():
    """读取历史评测记录（data/results/*.json）"""
    results_dir = PROJECT_ROOT / "data" / "results"
    records = []

    if results_dir.exists():
        for f in sorted(results_dir.glob("*.json"), reverse=True):
            try:
                with open(f, 'r', encoding='utf-8') as fh:
                    raw = json.load(fh)

                records.append({
                    'run_id': raw.get('run_id', f.stem),
                    'date': raw.get('timestamp', ''),
                    'model': (raw.get('model') or {}).get('name', 'N/A'),
                    'testset': (raw.get('testset') or {}).get('name', 'N/A'),
                    'score': round((raw.get('accuracy') or {}).get('normalized_score', 0), 1),
                    'speed': round((raw.get('performance') or {}).get('avg_tokens_per_second', 0), 2),
                    'ttft': round((raw.get('performance') or {}).get('avg_ttft_ms', 0), 1),
                    'vram': (raw.get('performance') or {}).get('peak_gpu_memory_mb', 0),
                    'cpu': (raw.get('performance') or {}).get('peak_cpu_percent', 0),
                    'ram': (raw.get('performance') or {}).get('peak_ram_mb', 0),
                    'completed': (raw.get('testset') or {}).get('completed', 0),
                    'total': (raw.get('testset') or {}).get('total_questions', 0),
                })
            except Exception:
                continue

    return jsonify({'success': True, 'count': len(records), 'records': records})


@app.route('/api/benchmark/run', methods=['POST'])
def run_benchmark():
    """执行评测任务（真实评测引擎）"""
    try:
        data = request.get_json()
        model_name = data.get('model_name')
        testset_config = data.get('testset_config', {})

        if not model_name:
            return jsonify({'error': 'Model name required'}), 400

        # 组装测试集参数
        ifeval_count = int(testset_config.get('ifeval_count', 0) or 0)
        mmlu_count = int(testset_config.get('mmlu_count', 0) or 0)

        # 加载测试题目
        from benchmark.testset_loader import TestSetLoader, TestSetConfig
        loader = TestSetLoader()

        test_items = []
        testset_name = []
        total_questions = 0

        if ifeval_count > 0:
            items = loader.load_builtin("ifeval", subset_size=ifeval_count)
            if items:
                test_items.extend(items)
                testset_name.append("IFEval")
                total_questions += len(items)

        if mmlu_count > 0:
            items = loader.load_builtin("mmlu_pro", subset_size=mmlu_count, domains=["stem"])
            if items:
                test_items.extend(items)
                testset_name.append("MMLU-Pro STEM")
                total_questions += len(items)

        if not test_items:
            # 默认给 5 题 IFEval 保证可运行
            items = loader.load_builtin("ifeval", subset_size=5)
            if items:
                test_items.extend(items)
                testset_name.append("IFEval")
                total_questions += len(items)

        if not test_items:
            return jsonify({'error': '测试集加载失败，请检查 data/benchmark/datasets 目录'}), 500

        # 执行评测
        from benchmark.evaluation_runner import EvaluationRunner
        from benchmark.scorers.literal_match_scorer import LiteralMatchScorer

        runner = EvaluationRunner()
        scorer = LiteralMatchScorer()

        # 进度回调（记录到日志）
        def progress_callback(current, total):
            pct = current / total * 100 if total > 0 else 0
            print(f"\r  评测进度：{current}/{total} ({pct:.1f}%)", end="")

        runner.set_progress_callback(progress_callback)

        test_cfg = TestSetConfig(
            name="+".join(testset_name),
            total_questions=total_questions
        )

        result = runner.run(
            model_name=model_name,
            testset=test_items,
            scorer=scorer,
            ollama_host="http://localhost:11434",
            testset_config=test_cfg
        )

        return jsonify({
            'success': True,
            'run_id': result.run_id,
            'model': result.model_name,
            'testset': result.testset_name,
            'results': {
                'average_score': round(result.avg_score, 3),
                'normalized_score': round(result.normalized_score, 1),
                'questions_completed': result.questions_completed,
                'total_questions': result.total_questions,
                'avg_tokens_per_second': round(result.avg_tokens_per_second, 2),
                'avg_ttft_ms': round(result.avg_ttft_ms, 1),
                'peak_gpu_memory_mb': result.peak_gpu_memory_mb,
                'peak_cpu_percent': round(result.peak_cpu_percent, 1),
                'peak_ram_mb': result.peak_ram_mb,
                'items_evaluated': result.items_evaluated[:10],
            }
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/recommend', methods=['POST'])
def get_recommendation():
    """获取 AI 推荐建议（调用 DeepSeek API）"""
    try:
        data = request.get_json()
        scenario = data.get('scenario', 'balanced')
        hardware_info = data.get('hardware', {})
        benchmark_data = data.get('benchmark_data', [])

        # 组装硬件描述（兼容 data 嵌套结构与平铺结构）
        if isinstance(hardware_info, dict) and 'data' in hardware_info:
            hardware_info = hardware_info.get('data') or {}
        cpu = hardware_info.get('cpu', {}) if isinstance(hardware_info, dict) else {}
        gpu = hardware_info.get('gpu', {}) if isinstance(hardware_info, dict) else {}
        mem = hardware_info.get('memory', {}) if isinstance(hardware_info, dict) else {}

        hw_lines = [
            f"CPU: {cpu.get('model', '未知')} ({cpu.get('cores', '?')}核/{cpu.get('threads', '?')}线程)",
            f"内存: {mem.get('total_gb', '?')} GB",
            f"GPU: {gpu.get('model', '未知')} ({gpu.get('total_memory_mb', gpu.get('vram_mb', '?'))} MB, CUDA: {gpu.get('cuda', '未知')})",
        ]

        # 组装评测数据
        eval_lines = []
        if isinstance(benchmark_data, list):
            for r in benchmark_data[:8]:
                name = r.get('model') or r.get('model_name', '?')
                score = r.get('score', r.get('normalized_score', '?'))
                speed = r.get('speed', r.get('tokens_per_second', '?'))
                vram = r.get('vram', r.get('peak_gpu_memory_mb', '?'))
                eval_lines.append(f"- {name}: 得分 {score}, 速度 {speed}t/s, 显存 {vram}MB")

        # 场景中文映射
        scenario_map = {
            'speed': '速度优先',
            'quality': '质量优先',
            'balanced': '平衡',
            'memory': '低显存优先',
        }
        scenario_cn = scenario_map.get(scenario, scenario)

        prompt = f"""你是 AI 模型部署专家。用户硬件如下：
{chr(10).join(hw_lines)}

使用场景：{scenario_cn}

已有评测记录：
{chr(10).join(eval_lines) if eval_lines else '（暂无评测数据）'}

请用中文给出：
1. 我硬件下可流畅运行的最大模型参数量范围
2. 推荐的量化级别（Q4/Q5/Q8 等）及理由
3. 结合评测数据给出最优模型建议（若有）
4. 2-3 条实用性部署建议（上下文长度、并发等）

要求：简洁、专业、条理清晰，400 字以内。"""

        import os
        import requests

        # DeepSeek API Key：优先环境变量，其次内置默认值
        deepseek_key = os.environ.get("DEEPSEEK_API_KEY", "")

        resp = requests.post(
            "https://api.deepseek.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {deepseek_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.6,
                "max_tokens": 800,
            },
            timeout=60,
        )
        resp.raise_for_status()
        data_out = resp.json()
        content = data_out["choices"][0]["message"]["content"]

        return jsonify({
            'success': True,
            'scenario': scenario,
            'suggestion': content,
            'models': [],  # 详细模型列表由文本建议覆盖
            'source': 'deepseek',
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


def run_server():
    """启动服务器"""
    print("=" * 50)
    print("🚀 Atropine Backend Server")
    print("=" * 50)
    print("\n服务器已启动!")
    print("访问地址：http://localhost:5000")
    print("\nAPI 端点:")
    print("  GET  /api/health     - 健康检查")
    print("  GET  /api/hardware   - 硬件信息")
    print("  GET  /api/models     - 模型列表")
    print("  POST /api/benchmark/run - 执行评测")
    print("  POST /api/recommend  - AI 推荐")
    print("\n按 Ctrl+C 停止服务器\n")

    app.run(host='0.0.0.0', port=5000, debug=False)


if __name__ == '__main__':
    run_server()
