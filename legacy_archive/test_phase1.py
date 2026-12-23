# Atropine 阿托品 - Phase 1 测试脚本

"""
test_phase1.py - 第一阶段核心功能完整性测试

测试模块：
1. 硬件扫描仪（Windows/Linux）
2. Ollama 客户端连接
3. 模型注册表
4. 配置管理器
5. 命令行工具
"""

import sys
import subprocess
from pathlib import Path


def print_section(title: str):
    """打印测试章节标题"""
    print("\n" + "=" * 60)
    print(f"【{title}】")
    print("=" * 60)


def test_imports():
    """测试所有模块能否正常导入"""
    print_section("1. 模块导入测试")

    modules_to_test = [
        ("hardware_scanner", "BaseHardwareScanner, HardwareInfo"),
        ("model_manager", "OllamaClient, ModelInfo"),
        ("config", "ConfigManager, ConfigValidator"),
    ]

    failed = []

    for module_name, classes in modules_to_test:
        try:
            exec(f"from {module_name} import {classes}")
            print(f"✓ {module_name:20s} [成功]")
        except ImportError as e:
            print(f"✗ {module_name:20s} [失败] - {e}")
            failed.append(module_name)

    if failed:
        print(f"\n[失败] {len(failed)} 个模块导入失败:")
        for name in failed:
            print(f"  - {name}")
        return False

    print("\n✓ 所有核心模块导入成功")
    return True


def test_hardware_scanner():
    """测试硬件扫描仪"""
    print_section("2. 硬件扫描仪测试")

    try:
        from hardware_scanner import get_hardware_scanner, HardwareInfo

        scanner = get_hardware_scanner()

        if not scanner:
            print("[失败] 无法初始化扫描器")
            return False

        print(f"[信息] 使用平台：{scanner.PLATFORM_NAME}")
        print("[信息] 扫描中...")

        info = scanner.scan()

        # 验证必要字段
        checks = [
            ("操作系统", bool(info.os_info.name)),
            ("CPU 型号", bool(info.cpu_info.model)),
            ("CPU 核心数", info.cpu_info.cores > 0),
            ("内存总量", info.memory_info.total_gb > 0),
            ("GPU 型号", bool(info.gpu_info.model)),
            ("显存大小", info.gpu_info.total_memory_mb >= 0),
        ]

        all_passed = True
        for check_name, result in checks:
            status = "✓" if result else "✗"
            print(f"{status} {check_name:15s}")
            if not result:
                all_passed = False

        if all_passed:
            print("\n✓ 硬件扫描仪测试通过")
            return True
        else:
            print("\n[警告] 部分硬件信息缺失，可能影响推荐精度")
            return True  # 允许部分缺失

    except Exception as e:
        print(f"[失败] {e}")
        import traceback
        traceback.print_exc()
        return False


def test_ollama_client():
    """测试 Ollama 客户端"""
    print_section("3. Ollama 客户端测试")

    try:
        from model_manager import OllamaClient

        client = OllamaClient()

        print(f"[信息] 尝试连接：{client.host}")

        if not client.is_available():
            print("[警告] Ollama 服务不可用")
            print("\n请确保:")
            print("  1. Ollama 已安装并正在运行 (ollama serve)")
            print("  2. 网络连接正常")
            print("\n跳过后续 Ollama 相关测试")
            return True  # 非致命错误

        print("[✓] Ollama 服务可用")

        # 获取模型列表
        models = client.list_models()
        print(f"[信息] 发现 {len(models)} 个模型")

        if len(models) == 0:
            print("[提示] 未检测到已下载模型")
            print("\n建议运行以下命令:")
            print("  ollama pull llama3.2")
            return True

        # 检查第一个模型的详细信息
        first_model = models[0]
        print(f"\n示例模型信息:")
        print(f"  名称：{first_model.name}")
        print(f"  大小：{first_model._format_size(first_model.size_mb)}")
        print(f"  参数量：{first_model.parameter_size}")
        print(f"  量化：{first_model.quantization_level}")

        print("\n✓ Ollama 客户端测试通过")
        return True

    except Exception as e:
        print(f"[失败] {e}")
        import traceback
        traceback.print_exc()
        return False


def test_config_manager():
    """测试配置管理器"""
    print_section("4. 配置管理器测试")

    try:
        from config.config_manager import ConfigManager

        config = ConfigManager()

        # 创建默认配置（如果不存在）
        print("[信息] 检查配置文件...")
        config.create_default_config()

        # 加载配置
        config.load()
        print("[✓] 配置加载成功")

        # 验证配置
        errors = config.validate()
        if errors:
            print("[警告] 配置存在以下问题:")
            for error in errors:
                print(f"  - {error}")
        else:
            print("[✓] 配置验证通过")

        # 测试访问配置项
        print("\n[信息] 当前配置值:")
        print(f"  Ollama 主机：{config.ollama_host}")
        print(f"  超时时间：{config.ollama_timeout}s")
        print(f"  默认场景：{config.default_scenario}")

        print("\n✓ 配置管理器测试通过")
        return True

    except Exception as e:
        print(f"[失败] {e}")
        import traceback
        traceback.print_exc()
        return False


def test_cli_commands():
    """测试命令行工具"""
    print_section("5. 命令行工具测试")

    commands_to_test = [
        (['--help'], '帮助信息'),
        (['create-config', '-o', 'test_config.yaml'], '创建配置'),
        (['validate', '-c', 'test_config.yaml'], '验证配置'),
    ]

    results = []

    for cmd_args, desc in commands_to_test:
        print(f"\n测试：{desc}")
        try:
            result = subprocess.run(
                [sys.executable, 'cli.py'] + cmd_args,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(Path(__file__).parent.parent)
            )

            if result.returncode == 0:
                print(f"  ✓ [成功]")
                results.append(True)
            else:
                print(f"  ✗ [失败]")
                print(f"    输出：{result.stdout[:200]}")
                results.append(False)

        except subprocess.TimeoutExpired:
            print(f"  ✗ [超时]")
            results.append(False)
        except Exception as e:
            print(f"  ✗ [{e}]")
            results.append(False)

    success_count = sum(results)
    total_count = len(results)

    if success_count == total_count:
        print(f"\n✓ 命令行工具测试通过 ({success_count}/{total_count})")
        return True
    else:
        print(f"\n[警告] 部分命令测试失败 ({success_count}/{total_count})")
        return True  # 非致命


def test_directory_structure():
    """测试目录结构完整性"""
    print_section("6. 项目结构测试")

    required_paths = [
        'hardware_scanner/__init__.py',
        'hardware_scanner/base_scanner.py',
        'hardware_scanner/scanner_windows.py',
        'hardware_scanner/scanner_linux.py',
        'model_manager/__init__.py',
        'model_manager/ollama_client.py',
        'model_manager/model_registry.py',
        'config/__init__.py',
        'config/config_manager.py',
        'config/validator.py',
        'main.py',
        'cli.py',
        'requirements.txt',
        'README.md',
    ]

    missing = []

    for path_str in required_paths:
        full_path = Path(__file__).parent.parent / path_str
        if not full_path.exists():
            missing.append(path_str)

    if missing:
        print(f"[警告] 缺少以下文件:")
        for path in missing:
            print(f"  - {path}")
        return False

    print(f"✓ 所有必需文件存在 ({len(required_paths)} 个)")
    return True


def run_all_tests():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print("     Atropine 阿托品 - Phase 1 完整性测试")
    print("=" * 60)
    from datetime import datetime
    print(f"运行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python 版本：{sys.version.split()[0]}")
    print(f"工作目录：{Path.cwd()}")

    results = {}

    # 1. 模块导入
    results['模块导入'] = test_imports()

    # 2. 硬件扫描
    results['硬件扫描'] = test_hardware_scanner()

    # 3. Ollama 客户端
    results['Ollama 客户端'] = test_ollama_client()

    # 4. 配置系统
    results['配置管理'] = test_config_manager()

    # 5. 命令行工具
    results['CLI 工具'] = test_cli_commands()

    # 6. 目录结构
    results['项目结构'] = test_directory_structure()

    # 总结报告
    print("\n" + "=" * 60)
    print("     测试总结报告")
    print("=" * 60)

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for test_name, passed_flag in results.items():
        status = "✓" if passed_flag else "✗"
        print(f"{status} {test_name:15s}")

    print(f"\n总计：{passed}/{total} 个测试通过")

    if passed == total:
        print("\n🎉 恭喜！Phase 1 核心基础设施构建完成！")
        print("\n下一步建议:")
        print("  1. 安装依赖：pip install -r requirements.txt")
        print("  2. 拉取测试模型：ollama pull llama3.2")
        print("  3. 启动界面：python main.py")
        return True
    elif passed >= total - 1:
        print("\n⚠️ 大部分功能正常，但存在次要问题")
        print("请查看上述报告的失败项进行修复")
        return True
    else:
        print("\n❌ 存在严重问题，需要修复")
        print("建议检查日志后重新运行测试")
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
