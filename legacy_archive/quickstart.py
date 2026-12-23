# Atropine 阿托品 - Phase 1 快速启动脚本

"""
quickstart.py - 第一阶段的轻量级启动器

提供命令行模式运行，用于测试硬件扫描、模型管理等核心功能
"""

import sys
import argparse
from pathlib import Path


def show_menu():
    """显示主菜单"""
    print("\n" + "=" * 60)
    print("     Atropine 阿托品 - AI 模型评测系统")
    print("     Phase 1 (基础) | Phase 2 (评测引擎)")
    print("=" * 60)
    print("""
可选操作:

【Phase 1 基础功能】
  1.  查看硬件信息 (scan_hardware)
  2.  列出可用模型 (list_models)
  3.  验证配置 (validate_config)
  4.  创建配置文件 (create_config)

【Phase 2 评测引擎】
  5.  运行模型评测 (run_benchmark) ⭐
  6.  测试集管理 (manage_testsets)

【其他】
  7.  运行完整性测试 (run_tests)
  8.  退出程序 (exit)
""")
    print("=" * 60)


def scan_hardware():
    """执行硬件扫描"""
    print("\n[正在扫描硬件...]")

    try:
        from hardware_scanner import get_hardware_scanner

        scanner = get_hardware_scanner()

        if not scanner:
            print("[错误] 无法初始化硬件扫描器")
            return False

        info = scanner.scan()
        print(info)
        return True

    except ImportError as e:
        print(f"[错误] 缺少依赖模块：{e}")
        print("请先运行：pip install -r requirements.txt")
        return False
    except Exception as e:
        print(f"[错误] {e}")
        import traceback
        traceback.print_exc()
        return False


def list_models():
    """列出 Ollama 可用模型"""
    print("\n[连接 Ollama 服务...]")

    try:
        from model_manager import OllamaClient

        client = OllamaClient()

        if not client.is_available():
            print("[警告] Ollama 服务不可用")
            print("\n请确保:")
            print("  1. Ollama 已安装并运行：ollama serve")
            print("  2. 至少下载一个模型：ollama pull llama3.2")
            return False

        models = client.list_models()

        if not models:
            print("[提示] 未检测到已下载的模型")
            print("\n建议运行：ollama pull llama3.2")
            return False

        print(f"\n发现 {len(models)} 个模型:\n")
        for model in models:
            print(model)
            print()

        return True

    except ImportError as e:
        print(f"[错误] 缺少依赖模块：{e}")
        return False
    except Exception as e:
        print(f"[错误] {e}")
        import traceback
        traceback.print_exc()
        return False


def validate_config():
    """验证配置文件"""
    print("\n[检查配置文件...]")

    from config.config_manager import ConfigManager

    config = ConfigManager()

    # 尝试加载配置
    if not config.load():
        print("[提示] 未找到配置文件，是否创建默认配置？(y/n)")
        response = input("> ").strip().lower()

        if response == 'y':
            if config.create_default_config():
                print("[✓] 配置已创建")
                return True
            else:
                print("[✗] 创建配置失败")
                return False
        else:
            print("[i] 跳过配置创建")
            return False

    # 验证配置
    errors = config.validate()

    if errors:
        print("\n[配置问题]:")
        for error in errors:
            print(f"  ⚠ {error}")
        return len(errors) == 0
    else:
        print("[✓] 配置有效")
        return True


def create_config():
    """创建默认配置"""
    print("\n[创建默认配置...]")

    from config.config_manager import ConfigManager

    config = ConfigManager()

    if config.create_default_config():
        print("[✓] 配置文件已创建：config.yaml")
        print("\n请根据需要修改配置后再使用系统。")
        return True
    else:
        print("[✗] 创建配置失败")
        return False


def run_tests():
    """运行完整性测试"""
    print("\n[启动测试...]")

    import subprocess
    import locale

    # 设置正确的编码处理
    env = subprocess.os.environ.copy()

    try:
        result = subprocess.run(
            [sys.executable, 'test_phase1.py'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore'
        )
    except Exception:
        # fallback for different Python versions
        result = subprocess.run(
            [sys.executable, 'test_phase1.py'],
            capture_output=True,
            text=True,
            cwd=str(Path(__file__).parent)
        )

    print(result.stdout)

    if result.stderr:
        print("\n--- 错误输出 ---")
        print(result.stderr)

    return result.returncode == 0


def run_benchmark():
    """运行模型评测（Phase 2）"""
    print("\n[模型评测引擎 - Phase 2]")
    print("=" * 50)

    try:
        from model_manager import OllamaClient
        from benchmark.testset_loader import TestSetLoader
        from benchmark.scorers.literal_match_scorer import LiteralMatchScorer
        from benchmark.evaluation_runner import EvaluationRunner

        # 初始化组件
        print("[1/5] 检查 Ollama 连接...")
        ollama_client = OllamaClient()

        if not ollama_client.is_available():
            print("[错误] Ollama 服务不可用")
            print("请确保 Ollama 正在运行：ollama serve")
            return False

        # 获取可用模型
        models = ollama_client.list_models()
        if not models:
            print("[提示] 未检测到已下载的模型")
            print("请先下载一个模型：ollama pull llama3.2")
            return False

        print(f"[✓] Ollama 就绪，发现 {len(models)} 个模型")

        # 选择模型
        print("\n请选择要评测的模型:")
        for i, model in enumerate(models):
            print(f"  {i+1}. {model.name}")

        try:
            choice = input("\n请输入编号 (或 q 退出): ").strip()
            if choice.lower() == 'q':
                print("[已取消]")
                return True

            model_idx = int(choice) - 1
            if model_idx < 0 or model_idx >= len(models):
                print("[错误] 无效的选项")
                return False

            selected_model = models[model_idx].name
            print(f"\n[2/5] 选定模型：{selected_model}")

        except ValueError:
            print("[错误] 请输入有效数字")
            return False

        # 选择测试集
        print("\n[3/5] 选择测试集类型:")
        print("  1. IFEval (指令遵循) - 5 题")
        print("  2. MMLU-Pro STEM (科学数学) - 3 题")
        print("  3. 自定义测试集")

        ts_choice = input("\n请输入编号：").strip()

        testset_loader = TestSetLoader()

        if ts_choice == '1':
            test_items = testset_loader.load_builtin("ifeval", subset_size=5)
            testset_name = "IFEval"
        elif ts_choice == '2':
            test_items = testset_loader.load_builtin("mmlu_pro", subset_size=3, domains=["stem"])
            testset_name = "MMLU-Pro STEM"
        elif ts_choice == '3':
            path = input("请输入 JSON 文件路径：").strip()
            test_items = testset_loader.load_custom(path)
            testset_name = Path(path).stem
        else:
            print("[错误] 无效的选择")
            return False

        if not test_items:
            print("[错误] 无法加载测试集")
            return False

        print(f"[✓] 测试集：{testset_name} ({len(test_items)} 题)")

        # 运行评测
        print("\n[4/5] 开始评测...")
        runner = EvaluationRunner()

        # 创建进度回调
        def progress_callback(current, total):
            pct = current / total * 100 if total > 0 else 0
            print(f"\r  进度：{current}/{total} ({pct:.1f}%)", end="")

        runner.set_progress_callback(progress_callback)

        scorer = LiteralMatchScorer()

        from benchmark.testset_loader import TestSetConfig
        import sys as _sys
        # 构建测试集配置，传入名称
        testset_config = TestSetConfig(
            name=testset_name,
            total_questions=len(test_items)
        )

        # 注意：run() 方法已新增 ollama_host 参数
        result = runner.run(
            model_name=selected_model,
            testset=test_items,
            scorer=scorer,
            ollama_host="http://localhost:11434",
            testset_config=testset_config
        )

        # 显示结果摘要
        print("\n[5/5] 评测完成!")
        print("\n" + "=" * 50)
        print("评测结果摘要")
        print("=" * 50)
        print(f"\n模型：{result.model_name}")
        print(f"测试集：{result.testset_name}")
        print(f"完成题目：{result.questions_completed}/{result.total_questions}")
        print(f"平均得分：{result.avg_score:.3f} ({result.normalized_score:.1f}/100)")
        print(f"平均速度：{result.avg_tokens_per_second:.1f} tokens/s")

        if result.items_evaluated:
            print("\n详细评分:")
            for item in result.items_evaluated[:3]:
                status = "✓" if item.get('is_correct') else "✗"
                print(f"\n  [{status}] {item['question_id']}")
                print(f"     得分：{item['normalized_score']:.1f}")
                print(f"     解释：{item.get('explanation', '')}")

        print(f"\n结果已保存到：{runner.output_dir}")
        print("\n查看完整报告:")
        for f in sorted(runner.output_dir.glob("*.json"))[-1:]:
            print(f"  → {f}")

        return True

    except ImportError as e:
        print(f"[错误] 缺少依赖模块：{e}")
        print("\n请安装完整依赖:")
        print("  pip install -r requirements.txt")
        return False
    except KeyboardInterrupt:
        print("\n\n[已中断]")
        return True
    except Exception as e:
        print(f"[错误] {e}")
        import traceback
        traceback.print_exc()
        return False


def interactive_mode():
    """交互式菜单模式"""
    while True:
        show_menu()

        choice = input("请选择操作 (输入数字或命令): ").strip()

        actions = {
            '1': ('scan_hardware', scan_hardware),
            'scan_hardware': scan_hardware,
            '2': ('list_models', list_models),
            'list_models': list_models,
            '3': ('validate_config', validate_config),
            'validate_config': validate_config,
            '4': ('create_config', create_config),
            'create_config': create_config,
            '5': ('run_benchmark', run_benchmark),
            'run_benchmark': run_benchmark,
            '6': ('manage_testsets', None),  # Placeholder for future feature
            '7': ('run_tests', run_tests),
            'run_tests': run_tests,
            '8': None,  # 退出选项
            'exit': None,
            'q': None,
        }

        action = actions.get(choice.lower())

        if action is None:
            print("\n[再见]")
            break
        elif callable(action):
            success = action()
            if not success:
                print("\n[操作未完成，请检查错误信息后重试]")
        else:
            name, func = action
            success = func()
            if not success:
                print(f"\n[{name} 失败，请检查错误信息后重试]")

        input("\n按回车键继续...")


def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        prog='atropine-quickstart',
        description='Atropine Phase 1 快速启动'
    )

    parser.add_argument(
        '--no-interactive', '-n',
        action='store_true',
        help='不使用交互式菜单'
    )

    parser.add_argument(
        '--command', '-c',
        choices=['scan', 'models', 'validate', 'create', 'test'],
        help='指定要执行的命令'
    )

    args = parser.parse_args()

    if hasattr(args, 'command') and args.command:
        # 单命令模式
        commands = {
            'scan': scan_hardware,
            'models': list_models,
            'validate': validate_config,
            'create': create_config,
            'test': run_tests,
        }

        success = commands[args.command]()
        sys.exit(0 if success else 1)
    else:
        # 交互模式
        interactive_mode()


if __name__ == "__main__":
    main()
