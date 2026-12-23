#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Atropine 阿托品 - AI 模型评测与推荐系统

主入口程序（Phase 1-3 Complete）
当前版本：v0.3.0

支持两种运行模式：
1. GUI 图形界面 (默认)
2. 命令行交互模式 (通过 --cli 参数)
"""

import sys
from pathlib import Path
import subprocess

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


def main():
    """启动 Atropine Phase 1-3"""
    print("=" * 60)
    print("     Atropine 阿托品 - v0.3.0")
    print("     AI 模型效能评测与推荐系统")
    print("=" * 60)
    print()

    # 解析命令行参数
    if '--cli' in sys.argv or '-c' in sys.argv:
        # 命令行模式
        launch_cli()
    else:
        # GUI 模式（默认）
        launch_gui()


def launch_gui():
    """启动 Streamlit 图形界面"""
    try:
        print("正在启动 Streamlit 图形界面...")
        print("如果浏览器没有自动打开，请访问：http://localhost:8501")
        print("按 Ctrl+C 停止服务\n")

        gui_path = str(Path(__file__).parent / "ui" / "gui_app.py")

        # 启动 Streamlit
        subprocess.run([
            sys.executable, "-m", "streamlit", "run",
            gui_path,
            "--server.headless=true",
            "--server.port=8501",
            "--browser.serverAddress=localhost"
        ])

    except ImportError:
        print("[错误] Streamlit 未安装")
        print("请运行：pip install streamlit plotly pandas tqdm")
        sys.exit(1)
    except Exception as e:
        print(f"[错误] GUI 启动失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def launch_cli():
    """启动命令行界面"""
    print("✓ 核心依赖已就绪")
    print("\n【可用功能】")
    print("  • Phase 1: 硬件信息采集")
    print("  • Phase 2: 评测引擎 (IFEval/MMLU-Pro)")
    print("  • Phase 3: 推荐系统与 GUI")
    print("\n【快速开始】")
    print("  • 交互式菜单：python quickstart.py")
    print("  • 图形界面：python main.py（或直接运行，默认启动 GUI）")
    print("  • 命令行工具：python cli.py --help")
    print("  • 运行测试：python test_phase1.py")
    print()

    try:
        from quickstart import interactive_mode
        interactive_mode()
    except Exception as e:
        print(f"\n[错误] 启动失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
