# Atropine 阿托品 - 命令行工具

"""
cli.py - 命令行接口工具

提供：
- 硬件扫描命令
- 模型管理命令
- 配置验证命令
- 批量评测命令（预留）
"""

import sys
import argparse
import json
from pathlib import Path
from datetime import datetime


def cmd_scan_hardware(args):
    """执行硬件扫描"""
    from hardware_scanner import get_hardware_scanner, HardwareInfo

    print("Atropine - 硬件扫描")
    print("=" * 50)

    scanner = get_hardware_scanner()

    if not scanner:
        print("[错误] 无法初始化硬件扫描器")
        sys.exit(1)

    try:
        info = scanner.scan()

        # 格式化输出
        output_format = args.format if hasattr(args, 'format') else 'text'

        if output_format == 'json':
            print(json.dumps(info.to_dict(), indent=2, ensure_ascii=False))
        else:
            print(info)

    except Exception as e:
        print(f"[错误] 扫描失败：{e}")
        sys.exit(1)


def cmd_list_models(args):
    """列出可用模型"""
    from model_manager import OllamaClient

    print("Atropine - 可用模型列表")
    print("=" * 50)

    host = getattr(args, 'host', None) or "http://localhost:11434"

    try:
        client = OllamaClient(host=host)

        if not client.is_available():
            print(f"[错误] 无法连接到 Ollama 服务：{host}")
            print("\n请确保 Ollama 正在运行:")
            print("  ollama serve")
            sys.exit(1)

        models = client.list_models()

        if not models:
            print("[提示] 未检测到已下载的模型")
            print("\n建议使用以下命令下载模型:")
            print("  ollama pull llama3.2")
            sys.exit(0)

        output_format = getattr(args, 'format', 'text')

        if output_format == 'json':
            data = [m.to_dict() for m in models]
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            print(f"\n发现 {len(models)} 个模型:\n")
            for model in models:
                print(model)
                print()

    except Exception as e:
        print(f"[错误] {e}")
        sys.exit(1)


def cmd_add_model(args):
    """添加本地模型"""
    from model_manager import ModelRegistry, LocalModelInfo
    from datetime import datetime

    print("Atropine - 添加本地模型")
    print("=" * 50)

    registry = ModelRegistry()

    model = LocalModelInfo(
        name=args.name,
        source="custom",
        path_or_tag=args.path,
        added_at=datetime.now().isoformat(),
        tags=getattr(args, 'tags', '').split(',') if hasattr(args, 'tags') else []
    )

    try:
        registry.add_model(model, force=True)
        print(f"✓ 模型 '{model.name}' 已成功添加到注册表")
    except Exception as e:
        print(f"[错误] 添加模型失败：{e}")
        sys.exit(1)


def cmd_validate_config(args):
    """验证配置文件"""
    from config.validator import ConfigValidator
    from pathlib import Path

    print("Atropine - 配置验证")
    print("=" * 50)

    config_path = Path(getattr(args, 'path', 'config.yaml'))

    errors, warnings = ConfigValidator.validate_file(config_path)

    if errors or warnings:
        print(f"\n【错误】{len(errors)} 个:")
        for error in errors:
            print(f"  ✗ [{error['field']}] {error['message']}")

        print(f"\n【警告】{len(warnings)} 个:")
        for warning in warnings:
            print(f"  ⚠ [{warning['field']}] {warning['message']}")

        if errors:
            sys.exit(1)
    else:
        print("\n✓ 配置文件有效")


def cmd_create_config(args):
    """创建默认配置文件"""
    from config.config_manager import ConfigManager

    print("Atropine - 创建配置文件")
    print("=" * 50)

    config_manager = ConfigManager()

    output_path = Path(getattr(args, 'output', 'config.yaml'))

    if config_manager.create_default_config(output_path):
        print(f"\n✓ 配置文件已创建：{output_path}")
        print("\n请根据需要修改配置后再使用系统。")
    else:
        print("\n[错误] 创建配置文件失败")
        sys.exit(1)


def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        prog='atropine',
        description='Atropine 阿托品 - AI 模型效能评测与推荐系统',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    # 硬件扫描命令
    scan_parser = subparsers.add_parser('scan', help='扫描系统硬件信息')
    scan_parser.add_argument(
        '--format', '-f',
        choices=['text', 'json'],
        default='text',
        help='输出格式 (default: text)'
    )
    scan_parser.set_defaults(func=cmd_scan_hardware)

    # 模型列表命令
    models_parser = subparsers.add_parser('models', help='列出可用模型')
    models_parser.add_argument(
        '--host', '-H',
        help='Ollama 服务地址 (default: http://localhost:11434)'
    )
    models_parser.add_argument(
        '--format', '-f',
        choices=['text', 'json'],
        default='text',
        help='输出格式 (default: text)'
    )
    models_parser.set_defaults(func=cmd_list_models)

    # 添加模型命令
    add_parser = subparsers.add_parser('add-model', help='添加本地模型到注册表')
    add_parser.add_argument('--name', '-n', required=True, help='模型名称')
    add_parser.add_argument('--path', '-p', required=True, help='模型标签或路径')
    add_parser.add_argument('--tags', '-t', help='标签列表（逗号分隔）')
    add_parser.set_defaults(func=cmd_add_model)

    # 配置验证命令
    validate_parser = subparsers.add_parser('validate', help='验证配置文件')
    validate_parser.add_argument(
        '--path', '-c',
        help='配置文件路径 (default: config.yaml)'
    )
    validate_parser.set_defaults(func=cmd_validate_config)

    # 创建配置命令
    create_parser = subparsers.add_parser('create-config', help='创建默认配置文件')
    create_parser.add_argument(
        '--output', '-o',
        help='输出文件路径 (default: config.yaml)'
    )
    create_parser.set_defaults(func=cmd_create_config)

    # 解析参数
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    # 执行命令
    args.func(args)


if __name__ == "__main__":
    main()
