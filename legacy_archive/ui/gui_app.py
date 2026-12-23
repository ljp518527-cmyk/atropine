# Atropine GUI App - Optimized Version

"""
gui_app.py - Atropine Web GUI 主应用（优化版）

提供完整的交互式 Web 界面：
- 即时评测结果显示与可视化
- AI 驱动的智能推荐（基于 DeepSeek API）
- 优雅的硬件信息展示
"""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import json
import sys
import os

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class AtropineGUI:
    def __init__(self):
        self.app_title = "Atropine"
        self.version = "v0.3.0"

        # 状态变量
        self.benchmark_results = []

        # 加载组件
        self._load_components()

    def _load_components(self):
        """加载核心组件"""
        try:
            from hardware_scanner import get_hardware_scanner
            from model_manager import OllamaClient

            self.scanner = get_hardware_scanner()
            self.ollama_client = OllamaClient(host="http://localhost:11434")
            self.components_loaded = True
        except Exception as e:
            self.components_loaded = False
            print(f"[组件加载警告] {e}")

    def run(self):
        """运行应用"""
        # 页面配置
        st.set_page_config(
            page_title=self.app_title,
            page_icon="🎯",
            layout="wide"
        )

        self._apply_styles()
        self._render_header()
        self._check_ollama_status()
        self._render_tabs()

    def _apply_styles(self):
        """应用 CSS 样式"""
        st.markdown("""
            <style>
            /* 全局深色主题 */
            .stApp {
                background-color: #1a1a2e !important;
                color: #eaeaea !important;
            }

            h1 { font-size: 2rem !important; color: #8ecae6 !important; }
            h2 { font-size: 1.5rem !important; color: #8ecae6 !important; }
            h3 { font-size: 1.2rem !important; color: #c7c7c7 !important; }

            /* 侧边栏 */
            [data-testid="sidebar"] { background-color: #0f3460 !important; }
            [data-testid="sidebar"] div,
            [data-testid="sidebar"] span,
            [data-testid="sidebar"] p { color: #eaeaea !important; }

            /* 标签页 */
            [data-testid="stTabs"][aria-label="快速评测 | 智能推荐 | 硬件信息 | 历史记录 | 设置"] {
                height: 50px;
                background-color: #16213e;
                border-radius: 10px 10px 0 0;
            }
            .css-1r6slb0 { background-color: #16213e !important; color: #eaeaea !important; }

            /* 按钮 */
            .stButton > button {
                background-color: #0f3460 !important;
                color: #ffffff !important;
                border: 1px solid #8ecae6 !important;
                border-radius: 8px !important;
            }
            .stButton > button:hover {
                background-color: #8ecae6 !important;
                color: #1a1a2e !important;
            }

            /* 卡片 */
            details {
                background-color: #16213e !important;
                border-radius: 8px !important;
                margin: 10px 0 !important;
            }
            summary {
                padding: 15px !important;
                color: #8ecae6 !important;
                font-weight: bold !important;
                cursor: pointer !important;
            }

            /* 分隔线 */
            hr { border-color: #8ecae6 !important; }

            /* Metric */
            .metric-card {
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                padding: 15px !important;
                border-radius: 10px !important;
            }

            /* JSON 编辑器样式 */
            pre {
                background-color: #1a1a2e !important;
                border: 1px solid #8ecae6 !important;
                border-radius: 8px !important;
            }
            code { color: #c7c7c7 !important; }

            /* 输入框 */
            input[type="text"], input[type="number"] {
                background-color: #16213e !important;
                border: 1px solid #8ecae6 !important;
                color: #eaeaea !important;
            }

            /* Checkbox */
            .stCheckbox label { color: #eaeaea !important; }

            /* Slider */
            .stSlider div { color: #eaeaea !important; }

            /* Expander */
            details > summary { color: #8ecae6 !important; }

            /* Info box */
            .info-box {
                background-color: #16213e;
                border-left: 4px solid #8ecae6;
                padding: 15px;
                border-radius: 5px;
                margin: 10px 0;
            }
            </style>
        """, unsafe_allow_html=True)

    def _render_header(self):
        """渲染标题"""
        col1, col2, col3 = st.columns([1, 3, 1])
        with col2:
            st.title(self.app_title)
            st.caption(f"AI 模型效能评测系统 v{self.version}")

    def _check_ollama_status(self):
        """检查 Ollama 状态"""
        if not self.components_loaded:
            st.error("❌ 组件加载失败")
            return

        if not self.ollama_client:
            st.error("❌ Ollama 客户端未初始化")
            return

        if not self.ollama_client.is_available():
            st.error("❌ **Ollama 服务未运行**")
            st.info("请启动 Ollama：`ollama serve`")
            st.code("ollama pull llama3.2:3b", language="bash")
            return

        self._ollama_connected = True

    def _render_tabs(self):
        """渲染选项卡"""
        tabs = st.tabs(["🚀 快速评测", "💡 智能推荐", "🖥️ 硬件信息", "📊 历史记录", "⚙️ 设置"])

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

    def _render_benchmark_tab(self):
        """渲染快速评测选项卡"""
        st.header("快速评测中心")

        # 左侧：控制面板
        col1, col2 = st.columns([2, 1])

        with col1:
            # 步骤 1：选择模型
            st.subheader("步骤 1: 选择模型")
            models = self._get_models()

            if not models:
                st.warning("未发现已下载模型，请先：`ollama pull llama3.2:3b`")
                return

            selected_model = st.selectbox("选择模型", [m.name for m in models], key="model_select")

            # 步骤 2：选择测试集
            st.subheader("步骤 2: 选择测试集")

            col_a, col_b, col_c = st.columns(3)

            with col_a:
                use_ifeval = st.checkbox("IFEval (指令遵循)", value=True)
                ifeval_n = st.slider("题目数", 1, 10, 5) if use_ifeval else 0

            with col_b:
                use_mmlu = st.checkbox("MMLU-Pro STEM", value=False)
                mmlu_n = st.slider("题目数", 1, 20, 3) if use_mmlu else 0

            with col_c:
                use_custom = st.checkbox("自定义 JSON", value=False)

            total_tests = ifeval_n + mmlu_n

            if total_tests == 0:
                st.warning("请选择至少一个测试集")

            # 步骤 3：开始评测
            st.subheader("步骤 3: 执行评测")

            if st.button("🚀 开始评测", use_container_width=True, type="primary"):
                self._run_benchmark(selected_model, use_ifeval and ifeval_n, use_mmlu and mmlu_n)

        with col2:
            # 控制面板
            st.sidebar.header("控制面板")

            if st.button("🔄 刷新列表"):
                st.rerun()

            st.divider()

            # 状态指示
            c1, c2 = st.columns(2)
            c1.success("✓ 扫描" if self.scanner else "✗ 扫描")
            c2.success("✓ Ollama")

            st.divider()

            st.info(f"**版本**: v{self.version}\n**日期**: 2026-09-01\n**模式**: GUI")

        # 结果展示区（在下方统一显示）
        self._show_benchmark_result(selected_model if 'selected_model' in dir() else "")

    def _show_benchmark_result(self, model_name: str = ""):
        """显示评测结果"""
        if not self.benchmark_results:
            st.info("⏳ 等待评测结果...")
            return

        latest = self.benchmark_results[-1]

        # 顶部指标卡
        cols = st.columns(4)
        cols[0].metric("得分", f"{latest['accuracy']['normalized_score']:.1f}/100")
        cols[1].metric("速度", f"{latest['performance']['avg_tokens_per_second']:.1f} t/s")
        cols[2].metric("延迟", f"{latest['performance']['avg_ttft_ms']:.0f} ms")
        cols[3].metric("完成", f"{latest['testset']['completed']}/{latest['testset']['total_questions']}")

        # GPU/CPU/内存
        st.divider()
        p_cols = st.columns(3)
        p_cols[0].metric("GPU 显存", f"{latest['performance']['peak_gpu_memory_mb']} MB")
        p_cols[1].metric("CPU 使用", f"{latest['performance']['peak_cpu_percent']:.1f}%")
        p_cols[2].metric("内存峰值", f"{latest['performance']['peak_ram_mb']} MB")

        # 每题评分图表
        st.divider()
        st.subheader("每题评分详情")

        items = latest.get('items_evaluated', [])

        if items:
            # DataFrame 表格
            data = []
            for i, item in enumerate(items):
                status = "✅" if item.get('is_correct') else "❌"
                data.append({
                    "题号": f"{i+1}. {status}",
                    "ID": item['question_id'],
                    "得分": f"{item['normalized_score']:.0f}/100",
                    "解释": item.get('explanation', '')[:25]
                })

            import pandas as pd
            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True, hide_index=True)

            # 柱状图
            fig_bar = px.bar(
                x=[f"T{i+1}" for i in range(len(items))],
                y=[item['normalized_score'] for item in items],
                labels={'y': '得分'},
                title='每题得分分布',
                color=[100 if i['is_correct'] else 50 for i in items]
            )
            fig_bar.update_traces(marker_line_color='#fff', marker_line_width=1)
            fig_bar.update_layout(height=300, showlegend=False)
            st.plotly_chart(fig_bar, use_container_width=True)

            # 雷达图
            effect_score = latest['accuracy']['avg_score'] * 100
            eff_score = min(latest['performance']['avg_tokens_per_second'] / 50, 1.0) * 100

            fig_radar = go.Figure()
            fig_radar.add_trace(go.Scatterpolar(
                r=[effect_score, eff_score],
                theta=['效果得分', '效率得分'],
                fill='toself',
                name='本次评测'
            ))
            fig_radar.update_layout(polar=dict(raxis=dict(range=[0, 100])), height=300)
            st.plotly_chart(fig_radar, use_container_width=True)

    def _run_benchmark(self, model_name: str, ifeval_n: int, mmlu_n: int):
        """执行评测并保存结果"""
        test_items = []
        testset_name = ""

        from benchmark.testset_loader import TestSetLoader
        from benchmark.evaluation_runner import EvaluationRunner
        from benchmark.scorers.literal_match_scorer import LiteralMatchScorer
        from benchmark.testset_loader import TestSetConfig

        loader = TestSetLoader()

        if ifeval_n > 0:
            items = loader.load_builtin("ifeval", subset_size=ifeval_n)
            test_items.extend(items)
            testset_name = "IFEval"

        if mmlu_n > 0:
            items = loader.load_builtin("mmlu_pro", subset_size=mmlu_n, domains=["stem"])
            test_items.extend(items)
            testset_name = testset_name + ("+MMLU" if testset_name else "MMLU")

        if not test_items:
            st.warning("请选择至少一个测试集")
            return

        total = len(test_items)

        with st.spinner(f"正在评测... ({total} 题)"):
            runner = EvaluationRunner()

            def on_progress(current, total):
                pct = current / total * 100
                st.progress(pct / 100)
                st.text(f"进度：{current}/{total}")

            runner.set_progress_callback(on_progress)
            scorer = LiteralMatchScorer()
            config = TestSetConfig(name=testset_name, total_questions=len(test_items))

            result = runner.run(
                model_name=model_name,
                testset=test_items,
                scorer=scorer,
                ollama_host="http://localhost:11434",
                testset_config=config
            )

            result_dict = result.to_dict()
            self.benchmark_results.append(result_dict)

            st.success(f"✅ 评测完成！得分：{result.normalized_score:.1f}/100")
            st.rerun()

    def _render_recommendation_tab(self):
        """渲染智能推荐选项卡（使用 DeepSeek API）"""
        st.header("智能推荐引擎")
        st.markdown("**Powered by DeepSeek API**")

        # 获取硬件信息和评测记录
        if not self.scanner:
            st.warning("无法获取硬件信息")
            return

        with st.spinner("采集硬件信息..."):
            hw_info = self.scanner.scan()

        # 收集评测数据
        eval_data = {}
        if self.benchmark_results:
            for i, r in enumerate(self.benchmark_results):
                model_name = r['model']['name']
                eval_data[model_name] = {
                    'score': r['accuracy']['normalized_score'],
                    'speed': r['performance']['avg_tokens_per_second'],
                    'vram': r['performance']['peak_gpu_memory_mb'],
                    'cpu': r['performance']['peak_cpu_percent'],
                    'ram': r['performance']['peak_ram_mb']
                }

        # 场景偏好
        scenario = st.radio(
            "场景偏好",
            ["balanced", "speed", "quality", "memory"],
            index=0,
            horizontal=True
        )

        if st.button("🔍 生成推荐"):
            try:
                prompt = self._build_recommendation_prompt(hw_info, eval_data, scenario)

                response = self._call_deepseek_api(prompt)

                st.divider()
                st.subheader("推荐建议")
                st.markdown(response)

            except Exception as e:
                st.error(f"API 调用失败：{e}")

    def _build_recommendation_prompt(self, hw_info, eval_data: dict, scenario: str) -> str:
        """构建 DeepSeek API 请求提示词"""

        # 转换硬件信息为人类可读格式
        cpu_desc = hw_info.cpu_info.model or "未知 CPU"
        cores = hw_info.cpu_info.cores
        threads = hw_info.cpu_info.threads
        ram_gb = round(hw_info.memory_info.total_gb, 1)

        gpu_desc = hw_info.gpu_info.model or "未知 GPU"
        vram_mb = hw_info.gpu_info.total_memory_mb

        # 构建评测数据摘要
        eval_summary = []
        for model, data in eval_data.items():
            eval_summary.append(f"- {model}: 得分={data['score']}, 速度={data['speed']}t/s, 显存={data['vram']}MB")
        eval_text = "\n".join(eval_summary) if eval_summary else "暂无评测数据"

        # 场景说明
        scenario_descriptions = {
            "balanced": "平衡性能与质量，适合日常使用",
            "speed": "优先响应速度，适合对话机器人、实时交互",
            "quality": "优先准确率，适合专业内容生成、数据分析",
            "memory": "优化显存占用，适合低端设备或大上下文需求"
        }

        optional_eval_header = "\n\n【可选】已进行的评测数据" if eval_data else ""
        return f"""你是一个 AI 模型选型专家，我需要根据我的硬件条件和使用场景，推荐最适合的本地 AI 模型。

我的硬件配置：
- CPU: {cpu_desc} ({cores} 核/{threads} 线程)
- 内存：{ram_gb} GB
- GPU: {gpu_desc}
- 显存：{vram_mb} MB

使用场景：{scenario_descriptions.get(scenario, "通用")}{optional_eval_header}

{eval_text}

请为我分析并给出推荐建议：
1. 最适合我硬件条件的模型参数量范围
2. 推荐的量化级别（Q4_K_M、Q5_K_M、Q8_0 等）
3. 如果有评测数据，对比哪个模型综合表现最好
4. 具体的部署建议

请用中文回答，保持简洁实用。"""

    def _call_deepseek_api(self, prompt: str) -> str:
        """调用 DeepSeek API"""
        import requests

        api_key = os.environ.get("DEEPSEEK_API_KEY", "sk-YOUR_API_KEY")

        response = requests.post(
            "https://api.deepseek.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7,
                "max_tokens": 1000
            },
            timeout=60
        )

        response.raise_for_status()
        data = response.json()

        return data["choices"][0]["message"]["content"]

    def _render_hardware_tab(self):
        """渲染硬件信息选项卡（卡片式布局）"""
        st.header("系统硬件配置")

        if not self.scanner:
            st.warning("无法加载硬件扫描仪")
            return

        with st.spinner("采集信息..."):
            info = self.scanner.scan()

        # CPU & 内存 - 并排卡片
        st.subheader("处理器 & 内存")

        col1, col2 = st.columns(2)

        # 左侧：CPU 卡片
        with col1:
            self._render_info_card(
                title="处理器",
                icon="💻",
                items=[
                    ("型号", info.cpu_info.model or "N/A"),
                    ("核心数", f"{info.cpu_info.cores} / {info.cpu_info.threads}"),
                    ("当前频率", f"{info.cpu_info.current_frequency_mhz:.0f} MHz"),
                ]
            )

        # 右侧：内存卡片
        with col2:
            self._render_info_card(
                title="内存",
                icon="🧠",
                items=[
                    ("总容量", f"{info.memory_info.total_gb:.1f} GB"),
                    ("可用内存", f"{info.memory_info.available_gb:.1f} GB"),
                    ("已用比例", f"{info.memory_info.percent_used:.1f}%"),
                ]
            )

        # GPU 卡片
        st.subheader("显卡 (GPU)")
        self._render_info_card(
            title="显卡",
            icon="🎮",
            items=[
                ("型号", info.gpu_info.model or "N/A"),
                ("厂商", info.gpu_info.vendor or "N/A"),
                ("显存", f"{info.gpu_info.total_memory_mb} MB"),
                ("驱动版本", info.gpu_info.driver_version or "N/A"),
                ("CUDA 支持", info.gpu_info.cuda_version or "N/A"),
                ("加速就绪", "✅ 是" if info.gpu_info.is_accelerated else "❌ 否"),
            ],
            is_full_width=True
        )

        # 操作系统卡片
        st.subheader("操作系统")
        self._render_info_card(
            title="系统",
            icon="🪟",
            items=[
                ("名称", info.os_info.name),
                ("版本", info.os_info.version),
                ("架构", info.os_info.architecture),
                ("位宽", "64 位" if info.os_info.is_64bit else "32 位"),
            ],
            is_full_width=True
        )

    def _render_info_card(self, title: str, icon: str, items: list, is_full_width: bool = False):
        """渲染信息卡片（Windows 风格）"""

        # 容器样式
        card_html = f"""
        <div style="background: #16213e; border-radius: 12px; padding: 20px; margin: 10px 0; border: 1px solid #8ecae6;">
            <h3 style="color: #8ecae6; margin-top: 0; font-size: 1.1em;">
                {icon} {title}
            </h3>
            <table style="width: 100%; color: #eaeaea;">
"""

        for key, value in items:
            card_html += f"""
                <tr style="border-bottom: 1px solid #1a1a2e;">
                    <td style="padding: 10px 0; color: #c7c7c7; width: 120px;">{key}</td>
                    <td style="padding: 10px 0; text-align: right; color: #8ecae6;">{value}</td>
                </tr>
"""

        card_html += """
            </table>
        </div>
        """

        st.markdown(card_html, unsafe_allow_html=True)

    def _render_history_tab(self):
        """渲染历史记录选项卡"""
        st.header("评测历史")

        results_dir = Path(__file__).parent.parent / "data" / "results"

        if not results_dir.exists():
            st.info("暂无历史记录")
            return

        import glob
        files = sorted(glob.glob(str(results_dir / "*.json")), reverse=True)[:10]

        if not files:
            st.info("暂无历史记录")
            return

        # 概览卡片
        for fpath in files:
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    d = json.load(f)

                with st.expander(f"📊 {d.get('timestamp', '')[:16]} - {d.get('model', {}).get('name', '')}", expanded=False):
                    acc = d.get('accuracy', {})
                    perf = d.get('performance', {})

                    cols = st.columns(4)
                    cols[0].metric("得分", f"{acc.get('normalized_score', 0):.1f}/100")
                    cols[1].metric("速度", f"{perf.get('avg_tokens_per_second', 0):.1f} t/s")
                    cols[2].metric("GPU", f"{perf.get('peak_gpu_memory_mb', 0)} MB")
                    cols[3].metric("CPU", f"{perf.get('peak_cpu_percent', 0):.1f}%")

                    # 如果有点评数据，绘制图表
                    items = acc.get('items_evaluated', [])
                    if items:
                        fig = px.bar(
                            x=list(range(len(items))),
                            y=[i['normalized_score'] for i in items],
                            title="每题得分",
                            labels={'y': '得分'}
                        )
                        st.plotly_chart(fig, use_container_width=True)

            except Exception as e:
                st.warning(f"读取失败：{fpath} - {e}")

    def _render_settings_tab(self):
        """渲染设置选项卡"""
        st.header("设置")

        st.subheader("连接配置")
        host = st.text_input("Ollama 地址", "http://localhost:11434")

        if st.button("测试连接"):
            from model_manager import OllamaClient
            client = OllamaClient(host=host)
            if client.is_available():
                st.success("✅ 连接成功!")
                st.write(f"发现 {len(client.list_models())} 个模型")
            else:
                st.error("❌ 连接失败")

        st.divider()
        st.subheader("关于")
        st.info(f"""
        **Atropine** v{self.version}

        AI 模型效能评测与自适应选型推荐系统

        **功能模块:**
        - Phase 1: 硬件采集、Ollama 集成
        - Phase 2: 评测引擎、资源监控
        - Phase 3: 推荐引擎、Web GUI
        """)

    def _get_models(self):
        """获取 Ollama 模型列表"""
        if not self.ollama_client:
            return []
        try:
            return self.ollama_client.list_models()
        except:
            return []


def create_app():
    app = AtropineGUI()
    app.run()


if __name__ == "__main__":
    create_app()
