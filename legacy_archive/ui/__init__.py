# Atropine 阿托品 - Streamlit 图形界面（Phase 3）

"""
ui/ - Web 用户界面

提供：
- 交互式模型评测入口
- 实时评测进度监控
- 结果可视化与对比图表
- 推荐报告展示
- 硬件信息概览
"""

from .app import create_app, AtropineApp


__all__ = [
    "create_app",
    "AtropineApp"
]
