# Atropine 阿托品 - Streamlit 主应用

"""
app.py - Atropine 图形用户界面

提供完整的交互式 Web 界面：
- 硬件信息展示
- 模型选择与评测管理
- 实时进度监控
- 结果可视化与对比
- 推荐报告生成
"""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
from pathlib import Path
import json
import os
import sys

# 添加项目根目录到路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class AtropineApp:
    """Atropine Web 应用程序类"""

    def __init__(self):
        self.app_title = "🎯 Atropine 阿托品"
        self.app_subtitle = "AI 模型效能评测与自适应选型推荐系统"

        # 初始化组件
        self._init_components()

        # 状态变量
        self.hardware_info = None
        self.available_models = []
        self.benchmark_results = []
        self.recommendation_report = None

    def _init_components(self):
        """初始化各功能模块"""
        try:
            from hardware_scanner import get_hardware_scanner
            from model_manager import OllamaClient, ModelRegistry
            from benchmark.testset_loader import TestSetLoader
            from recommender.scoring_engine import HardwareProfile, ScoringEngine
            from recommender.recommendation import RecommendationEngine

            # 尝试加载组件（失败时不阻断程序）
            self.scanner = get_hardware_scanner()
            self.ollama_client = OllamaClient()
            self.model_registry = ModelRegistry()
            self.testset_loader = TestSetLoader()
            self.scoring_engine = ScoringEngine()
            self.recommendation_engine = RecommendationEngine()

            self.components_loaded = True

        except Exception as e:
            st.error(f"初始化组件失败：{e}")
            self.components_loaded = False

    def run(self):
        """运行 Streamlit 应用"""
        # 页面配置
        st.set_page_config(
            page_title=self.app_title,
            page_icon="🎯",
            layout="wide",
            initial_sidebar_state="expanded"
        )

        # 自定义 CSS
        self._apply_custom_css()

        # 主布局
        self._render_main_layout()

    def _apply_custom_css(self):
        """应用自定义样式"""
        st.markdown("""
            <style>
            .main {
                background-color: #f8f9fa;
            }
            .stTabs [data-rowindex="0"] {
                font-weight: bold;
            }
            .metric-card {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                padding: 20px;
                border-radius: 10px;
                color: white;
                margin-bottom: 20px;
            }
            .success-box {
                background-color: #d4edda;
                border: 1px solid #c3e6cb;
                border-radius: 5px;
                padding: 10px;
            }
            </style>
        """, unsafe_allow_html=True)

    def _render_main_layout(self):
        """渲染主界面布局"""
        # 顶部标题
        self._render_header()

        # 侧边栏
        with st.sidebar:
            self._render_sidebar()

        # 选项卡式布局
        tabs = st.tabs([
            "📊 评测中心",
            "💡 智能推荐",
            "🖥️ 硬件信息",
            "📁 评测历史",
            "⚙️ 设置"
        ])

        with tabs[0]:
            self._render_benchmark_tab()

        with tabs[1]:
            self._render_recommendation_tab()

        with tabs[2]:
            self._render_hardware_tab()

        with tabs[3]:
            self._render_history_tab()

        with tabs[4]:
            self._render_settings_tab()

    def _render_header(self):
        """渲染页眉"""
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            st.title(self.app_title)
            st.subheader(self.app_subtitle)

    def _render_sidebar(self):
        """渲染侧边栏"""
        st.header("功能菜单")

        # 当前状态
        status_col1, status_col2 = st.columns(2)

        if hasattr(self, 'scanner') and self.scanner:
            status_col1.success("✓ 硬件扫描可用")
        else:
            status_col1.warning("✗ 硬件扫描未就绪")

        if hasattr(self, 'ollama_client'):
            connected = self.ollama_client.is_available() if self.ollama_client else False
            status_col2.success("✓ Ollama 已连接") if connected else status_col2.error("✗ Ollama 未连接")

        st.divider()

        # 操作按钮
        if st.button("🔄 刷新模型列表"):
            self._refresh_models()
            st.rerun()

        if st.button("📈 重新计算推荐"):
            self._compute_recommendations()
            st.rerun()

        st.divider()

        # 版本信息
        st.info(f"""
        **版本**: v0.3.0 (Phase 3)
        **日期**: 2026-09-01
        """)

    def _render_benchmark_tab(self):
        """渲染评测中心选项卡"""
        st.header("📊 模型评测中心")

        # 第一步：检查 Ollama 连接
        if not hasattr(self, 'ollama_client') or not self.ollama_client:
            st.error("Ollama 客户端未初始化，请检查安装。")
            return

        if not self.ollama_client.is_available():
            st.error("❌ 无法连接到 Ollama 服务")
            st.help("""
            请确保：
            1. Ollama 正在运行：`ollama serve`
            2. 至少下载一个模型：`ollama pull llama3.2`
            """)
            return

        # 第二步：获取可用模型
        models_col1, models_col2 = st.columns([3, 1])

        with models_col1:
            try:
                models = self.ollama_client.list_models()
                if not models:
                    st.warning("未发现已下载的模型")
                    st.code("ollama pull llama3.2")
                    return

                # 显示模型下拉框
                model_names = [m.name for m in models]
                selected_model = st.selectbox(
                    "选择要评测的模型:",
                    model_names,
                    index=0
                )
            except Exception as e:
                st.error(f"获取模型列表失败：{e}")
                return

        with models_col2:
            # 模型详情卡片
            if models:
                selected_idx = model_names.index(selected_model)
                model_detail = models[selected_idx]
                with st.expander("📋 模型信息"):
                    st.write(f"**名称**: {model_detail.name}")
                    if hasattr(model_detail, 'size_mb'):
                        st.write(f"**大小**: {model_detail.size_mb / 1024:.1f} MB")
                    if hasattr(model_detail, 'parameter_size'):
                        st.write(f"**参数**: {model_detail.parameter_size}")

        st.divider()

        # 第三步：选择测试集
        st.subheader("选择测试集")

        col_ts1, col_ts2, col_ts3 = st.columns(3)

        with col_ts1:
            if st.checkbox("IFEval (指令遵循)", value=True):
                ifeval_size = st.slider("题目数量", 1, 50, 5, key="ifeval_size")
            else:
                ifeval_size = 0

        with col_ts2:
            if st.checkbox("MMLU-Pro STEM (科学)", value=False):
                mmlu_size = st.slider("题目数量", 1, 100, 3, key="mmlu_size")
            else:
                mmlu_size = 0

        with col_ts3:
            use_custom = st.checkbox("自定义测试集", value=False)
            custom_path = ""
            if use_custom:
                custom_path = st.text_input("JSON 文件路径")

        st.divider()

        # 第四步：开始评测按钮
        col_start, col_clear = st.columns([1, 1])

        with col_start:
            if st.button("🚀 开始评测", type="primary", use_container_width=True):
                self._run_benchmark(selected_model, ifeval_size, mmlu_size, custom_path)

        with col_clear:
            if st.button("🗑️ 清空结果", use_container_width=True):
                self.benchmark_results.clear()
                st.rerun()

        st.divider()

        # 第五步：显示评测结果/进度
        self._render_benchmark_results(selected_model)

    def _render_benchmark_results(self, model_name: str):
        """渲染评测结果"""
        if not self.benchmark_results:
            st.info("等待评测...")
            return

        results = self.benchmark_results[-1] if isinstance(self.benchmark_results[-1], dict) else self.benchmark_results[0]

        with st.expander("📊 详细评测报告", expanded=True):
            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("平均得分", f"{results.get('normalized_score', 0):.1f}/100")

            with col2:
                st.metric("平均速度", f"{results.get('avg_tokens_per_second', 0):.1f} tokens/s")

            with col3:
                st.metric("首字延迟", f"{results.get('avg_ttft_ms', 0):.1f} ms")

            with col4:
                st.metric("完成题目", f"{results.get('questions_completed', 0)}/{results.get('total_questions', 0)}")

        # 可视化图表
        if self.benchmark_results:
            latest_result = self.benchmark_results[-1]

            # 柱状图：各科得分
            if 'items_evaluated' in latest_result and len(latest_result['items_evaluated']) > 0:
                fig_bar = px.bar(
                    x=[i['question_id'][:15] for i in latest_result['items_evaluated']],
                    y=[i['normalized_score'] for i in latest_result['items_evaluated']],
                    labels={'x': '题目', 'y': '得分'},
                    title='每题得分分布',
                    color=[100 if i['is_correct'] else 50 for i in latest_result['items_evaluated']]
                )
                fig_bar.update_layout(showlegend=False, height=300)
                st.plotly_chart(fig_bar, use_container_width=True)

            # 雷达图：综合能力分析
            fig_radar = go.Figure()

            metrics = ['effect_score', 'efficiency_score']
            metric_names = {'effect_score': '效果得分', 'efficiency_score': '效率得分'}

            fig_radar.add_trace(go.Scatterpolar(
                r=[latest_result.get(m, 0) * 100 for m in metrics],
                theta=list(metric_names.values()),
                fill='toself',
                name='得分'
            ))

            fig_radar.update_layout(
                polar=dict(raxis=dict(range=[0, 100])),
                showlegend=False,
                height=300
            )
            st.plotly_chart(fig_radar, use_container_width=True)

    def _run_benchmark(self, model_name: str, ifeval_size: int, mmlu_size: int, custom_path: str):
        """执行评测任务"""
        from tqdm import tqdm

        # 收集测试集
        test_items = []

        if eval_size := st.session_state.get("ifeval_size", 5):
            items = self.testset_loader.load_builtin("ifeval", subset_size=ifeval_size)
            test_items.extend(items)

        if mmlu_size := st.session_state.get("mmlu_size", 3):
            items = self.testset_loader.load_builtin("mmlu_pro", subset_size=mmlu_size, domains=["stem"])
            test_items.extend(items)

        if custom_path and os.path.exists(custom_path):
            items = self.testset_loader.load_custom(custom_path)
            test_items.extend(items)

        if not test_items:
            st.error("请选择至少一个测试集！")
            return

        total = len(test_items)
        progress_bar = st.progress(0)
        status_text = st.empty()

        try:
            from benchmark.evaluation_runner import EvaluationRunner
            from benchmark.scorers.literal_match_scorer import LiteralMatchScorer

            runner = EvaluationRunner()

            def progress_callback(current, total):
                pct = current / total * 100 if total > 0 else 0
                progress_bar.progress(pct)
                status_text.text(f"进度：{current}/{total} ({pct:.1f}%)")

            runner.set_progress_callback(progress_callback)

            scorer = LiteralMatchScorer()

            result = runner.run(model_name, test_items, scorer)

            # 保存结果
            result_dict = result.to_dict()
            self.benchmark_results.append(result_dict)

            progress_bar.progress(100)
            status_text.text("✓ 评测完成!")

            st.success(f"评测完成！共 {len(test_items)} 题，平均得分：{result.normalized_score:.1f}")

        except Exception as e:
            progress_bar.empty()
            status_text.empty()
            st.error(f"评测失败：{e}")
            import traceback
            st.code(traceback.format_exc())

    def _render_recommendation_tab(self):
        """渲染智能推荐选项卡"""
        st.header("💡 智能推荐")

        if not self.benchmark_results:
            st.info("请先进行模型评测以获得推荐。")
            return

        # 场景偏好选择
        scenario = st.selectbox(
            "选择场景偏好:",
            ["speed", "quality", "balanced", "memory"],
            index=2,
            help="速度优先适合实时交互，质量优先适合专业内容生成"
        )

        # 计算并显示推荐
        if st.button("🔍 生成推荐"):
            self._compute_recommendations(scenario)

        if self.recommendation_report:
            st.divider()

            # 首选推荐卡片
            top = self.recommendation_report.top_recommendation
            if top:
                st.success(f"🏆 首选推荐：**{top.model_name}**")
                st.markdown(f"**综合得分**: {top.comprehensive_score:.1f}/100")
                st.markdown(f"**推荐理由**: {top.reason}")

                # 部署建议
                if top.deployment_advice:
                    with st.expander("📝 部署建议"):
                        advice = top.deployment_advice
                        st.write(f"**兼容状态**: {advice.compatibility_status.upper()}")
                        for rec in advice.recommendations:
                            st.write(f"• {rec}")

            # 排行榜
            st.subheader("📈 模型排序")

            ranking_data = [(r.rank, r.model_name, r.comprehensive_score, r.effect_score, r.efficiency_score)
                           for r in self.recommendation_report.rankings]

            df = __import__('pandas').DataFrame(
                ranking_data,
                columns=['排名', '模型', '综合得分', '效果得分', '效率得分']
            )

            st.dataframe(df, use_container_width=True, hide_index=True)

            # 总结
            st.divider()
            st.markdown(f"**总体建议**:\n\n{self.recommendation_report.summary}")

    def _compute_recommendations(self, scenario: str = "balanced"):
        """计算推荐"""
        from recommender.scoring_engine import ScenarioConfig

        # 从评测结果构建模型性能档案
        # 这里简化处理，实际应该从更详细的数据构建

        # 暂用硬编码示例
        st.info("推荐引擎正在计算...（需要更多评测数据）")

    def _render_hardware_tab(self):
        """渲染硬件信息选项卡"""
        st.header("🖥️ 硬件信息")

        if hasattr(self, 'scanner') and self.scanner:
            try:
                info = self.scanner.scan()

                cols = st.columns(2)

                with cols[0]:
                    st.subheader("处理器")
                    st.json({
                        "型号": info.cpu_info.model,
                        "核心/线程": f"{info.cpu_info.cores}/{info.cpu_info.threads}",
                        "频率": f"{info.cpu_info.current_frequency_mhz:.1f} MHz"
                    })

                with cols[1]:
                    st.subheader("内存")
                    st.json({
                        "总量": f"{info.memory_info.total_gb:.1f} GB",
                        "可用": f"{info.memory_info.available_gb:.1f} GB",
                        "已用": f"{info.memory_info.percent_used:.1f}%"
                    })

                st.subheader("显卡")
                st.json({
                    "厂商": info.gpu_info.vendor,
                    "型号": info.gpu_info.model,
                    "显存": f"{info.gpu_info.total_memory_mb} MB",
                    "驱动版本": info.gpu_info.driver_version,
                    "CUDA": info.gpu_info.cuda_version or "N/A",
                    "加速支持": "✅ 是" if info.gpu_info.is_accelerated else "❌ 否"
                })

                st.subheader("操作系统")
                st.json({
                    "名称": info.os_info.name,
                    "版本": info.os_info.version,
                    "架构": info.os_info.architecture,
                    "64 位": "✅" if info.os_info.is_64bit else "❌"
                })

            except Exception as e:
                st.error(f"获取硬件信息失败：{e}")
        else:
            st.info("硬件扫描仪未就绪")

    def _render_history_tab(self):
        """渲染评测历史选项卡"""
        st.header("📁 评测历史记录")

        results_dir = Path(__file__).parent.parent / "data" / "results"

        if not results_dir.exists():
            st.info("暂无评测记录")
            return

        json_files = sorted(results_dir.glob("*.json"), reverse=True)

        if not json_files:
            st.info("暂无评测记录")
            return

        # 表格显示
        data = []
        for filepath in json_files[:20]:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data_json = json.load(f)
                    data.append({
                        "时间": data_json.get('timestamp', '')[:16],
                        "模型": data_json.get('model', {}).get('name', ''),
                        "测试集": data_json.get('testset', {}).get('name', ''),
                        "得分": f"{data_json.get('accuracy', {}).get('normalized_score', 0):.1f}",
                        "速度": f"{data_json.get('performance', {}).get('avg_tokens_per_second', 0):.1f}"
                    })
            except:
                continue

        if data:
            df = __import__('pandas').DataFrame(data)
            st.dataframe(df, use_container_width=True, hide_index=True)

            # 点击查看详情
            st.subheader("查看详情")
            selected_idx = st.number_input("选择报告序号", min_value=0, max_value=len(data)-1, value=0)

            if selected_idx < len(json_files):
                with open(json_files[selected_idx], 'r', encoding='utf-8') as f:
                    full_report = json.load(f)

                st.json(full_report)
        else:
            st.info("没有可用的历史记录")

    def _render_settings_tab(self):
        """渲染设置选项卡"""
        st.header("⚙️ 设置")

        # Ollama 配置
        st.subheader("Ollama 连接")
        ollama_host = st.text_input("Ollama 地址", "http://localhost:11434")

        if st.button("测试连接"):
            client = self.ollama_client.__class__(host=ollama_host)
            if client.is_available():
                st.success("连接成功!")
                models = client.list_models()
                st.write(f"发现 {len(models)} 个模型:")
                for m in models[:5]:
                    st.write(f"  • {m.name}")
            else:
                st.error("连接失败，请检查 Ollama 是否运行")

        st.divider()

        # 评分权重
        st.subheader("综合评分权重")
        effect_weight = st.slider("效果得分权重 α", 0.0, 1.0, 0.6, 0.1)
        efficiency_weight = st.slider("效率得分权重 β", 0.0, 1.0, 0.4, 0.1)

        st.info(f"权重之和：{effect_weight + efficiency_weight:.2f} (应为 1.0)")

        st.divider()

        # 关于
        st.subheader("关于 Atropine")
        st.markdown("""
        **Atropine 阿托品** - AI 模型效能评测与自适应选型推荐系统

        版本：v0.3.0 (Phase 3)
        开发日期：2026-09-01

        **功能模块:**
        - ✅ 硬件信息采集
        - ✅ Ollama 模型管理
        - ✅ 内置测试集 (IFEval/MMLU-Pro)
        - ✅ 自动评测流水线
        - ✅ 综合评分算法
        - ✅ 智能推荐引擎
        - ✅ 可视化结果展示

        **下一步计划:**
        - LM-Evaluation-Harness 集成
        - LLM-as-Judge 评分器完善
        - 自定义测试集模板生成器
        """)

    def _refresh_models(self):
        """刷新模型列表"""
        try:
            self.available_models = self.ollama_client.list_models()
            st.success(f"刷新成功，发现 {len(self.available_models)} 个模型")
        except Exception as e:
            st.error(f"刷新失败：{e}")

    def _load_testsets(self):
        """加载可用测试集"""
        return {
            "ifeval": self.testset_loader.load_builtin("ifeval", subset_size=50),
            "mmlu_pro": self.testset_loader.load_builtin("mmlu_pro", subset_size=100, domains=["stem"]),
            "livebench": self.testset_loader.load_builtin("livebench", subset_size=20)
        }


def create_app():
    """创建 Streamlit 应用实例并返回"""
    app = AtropineApp()
    return app


if __name__ == "__main__":
    # 直接运行用于测试
    st.set_page_config(page_title="Atropine", page_icon="🎯", layout="wide")

    app = AtropineApp()
    app.run()
