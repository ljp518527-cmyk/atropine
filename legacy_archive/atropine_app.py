# Atropine Desktop - Tkinter GUI Client
"""
atropine_app.py - Atropine 桌面客户端（Tkinter 实现）

纯 Python GUI 应用，无需额外依赖，开箱即用。
提供完整功能：
- 硬件信息采集展示（卡片式布局）
- 模型评测执行与结果可视化
- DeepSeek API 智能推荐
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import sys
from pathlib import Path
import json
import threading
import time

# 添加项目路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class Theme:
    """深色主题配色"""
    BG_PRIMARY = "#1a1a2e"
    BG_SECONDARY = "#16213e"
    BG_TERTIARY = "#0f3460"
    TEXT_MAIN = "#eaeaea"
    TEXT_DIM = "#c7c7c7"
    ACCENT = "#8ecae6"
    SUCCESS = "#25d366"
    ERROR = "#f87171"


class HardwareTab(ttk.Frame):
    """硬件信息选项卡"""

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.setup_ui()

    def setup_ui(self):
        # 标题
        title_frame = ttk.Frame(self)
        title_frame.pack(fill='x', padx=20, pady=(20, 10))

        label = ttk.Label(
            title_frame,
            text="系统硬件配置",
            font=("Segoe UI", 18),
            foreground=Theme.ACCENT
        )
        label.pack(side=tk.LEFT)

        refresh_btn = ttk.Button(
            title_frame,
            text="🔄 刷新",
            command=self.refresh_hardware
        )
        refresh_btn.pack(side=tk.RIGHT)

        # CPU & 内存区域
        header = ttk.Label(
            self,
            text="处理器 & 内存",
            font=("Segoe UI", 14, "bold"),
            foreground=Theme.TEXT_MAIN
        )
        header.pack(fill='x', padx=20, pady=(20, 10))

        hw_frame = ttk.Frame(self, style="Card.TFrame")
        hw_frame.pack(fill='x', padx=20)

        self.cpu_card = CardWidget(hw_frame, "💻 处理器", theme=Theme.BG_SECONDARY)
        self.cpu_card.grid(row=0, column=0, padx=10, sticky="news")

        self.ram_card = CardWidget(hw_frame, "🧠 内存", theme=Theme.BG_SECONDARY)
        self.ram_card.grid(row=0, column=1, padx=10, sticky="news")

        # GPU 区域
        header2 = ttk.Label(
            self,
            text="显卡 (GPU)",
            font=("Segoe UI", 14, "bold"),
            foreground=Theme.TEXT_MAIN
        )
        header2.pack(fill='x', padx=20, pady=(20, 10))

        self.gpu_card = CardWidget(self, "🎮 显卡", theme=Theme.BG_SECONDARY, width=80)
        self.gpu_card.pack(fill='x', padx=20, pady=5)

        # OS 区域
        header3 = ttk.Label(
            self,
            text="操作系统",
            font=("Segoe UI", 14, "bold"),
            foreground=Theme.TEXT_MAIN
        )
        header3.pack(fill='x', padx=20, pady=(20, 10))

        self.os_card = CardWidget(self, "🪟 系统", theme=Theme.BG_SECONDARY, width=80)
        self.os_card.pack(fill='x', padx=20, pady=5)

    def refresh_hardware(self):
        """刷新硬件信息"""
        from hardware_scanner import get_hardware_scanner

        self.controller.show_loading("正在采集硬件信息...")

        def scan_task():
            try:
                scanner = get_hardware_scanner()
                if not scanner:
                    self.controller.after(0, lambda: messagebox.showerror("错误", "无法加载硬件扫描仪"))
                    return

                info = scanner.scan()

                self.controller.after(0, lambda: self.update_display(info))

            except Exception as e:
                self.controller.after(0, lambda: messagebox.showerror("错误", f"采集失败：{e}"))

        threading.Thread(target=scan_task, daemon=True).start()

    def update_display(self, info):
        """更新显示内容"""
        self.cpu_card.clear()
        self.cpu_card.add_row("型号", info.cpu_info.model or "N/A")
        self.cpu_card.add_row("物理核心", str(info.cpu_info.cores))
        self.cpu_card.add_row("逻辑线程", str(info.cpu_info.threads))
        self.cpu_card.add_row("当前频率", f"{info.cpu_info.current_frequency_mhz:.0f} MHz")

        self.ram_card.clear()
        self.ram_card.add_row("总容量", f"{info.memory_info.total_gb:.1f} GB")
        self.ram_card.add_row("可用内存", f"{info.memory_info.available_gb:.1f} GB")
        self.ram_card.add_row("已用比例", f"{info.memory_info.percent_used:.1f}%")

        self.gpu_card.clear()
        self.gpu_card.add_row("厂商", info.gpu_info.vendor or "N/A")
        self.gpu_card.add_row("型号", info.gpu_info.model or "N/A")
        self.gpu_card.add_row("显存", f"{info.gpu_info.total_memory_mb} MB")
        self.gpu_card.add_row("驱动版本", info.gpu_info.driver_version or "N/A")
        self.gpu_card.add_row("CUDA 支持", info.gpu_info.cuda_version or "N/A")
        acc = "✅ 是" if info.gpu_info.is_accelerated else "❌ 否"
        self.gpu_card.add_row("加速就绪", acc)

        self.os_card.clear()
        self.os_card.add_row("名称", info.os_info.name)
        self.os_card.add_row("版本", info.os_info.version)
        self.os_card.add_row("架构", info.os_info.architecture)
        wb = "64 位" if info.os_info.is_64bit else "32 位"
        self.os_card.add_row("位宽", wb)

        self.controller.show_message(f"硬件信息采集成功!")


class CardWidget(ttk.Frame):
    """信息卡片组件"""

    def __init__(self, parent, title, theme="#16213e", rows=10, width=None):
        super().__init__(parent, style="Card.TFrame")

        # 外部容器
        outer = ttk.Frame(self, style="OuterCard.TFrame")
        outer.pack(fill='both', expand=True, padx=2, pady=2)

        # 标题栏
        title_frame = ttk.Frame(outer, style="TitleBar.TFrame")
        title_frame.pack(fill='x', padx=10, pady=(10, 5))

        self.title_label = ttk.Label(
            title_frame,
            text=title,
            font=("Segoe UI", 10, "bold"),
            foreground=Theme.ACCENT
        )
        self.title_label.pack(anchor='w')

        # 数据表格区域
        inner = ttk.Frame(outer, style="InnerCard.TFrame")
        inner.pack(fill='both', expand=True, padx=10, pady=5)

        self.data_frame = ttk.Frame(inner)
        self.data_frame.pack(fill='both', expand=True)

        # 滚动条
        if rows > 3:
            scrollbar = ttk.Scrollbar(self.data_frame, orient='vertical')
            scrollbar.pack(side='right', fill='y')
            self.text_area = scrolledtext.ScrolledText(
                self.data_frame,
                wrap=tk.WORD,
                height=rows,
                background=Theme.BG_TERTIARY,
                foreground=Theme.TEXT_MAIN,
                insertbackground=Theme.TEXT_MAIN,
                yscrollcommand=scrollbar.set,
                state='disabled'
            )
            self.text_area.pack(fill='both', expand=True)
            scrollbar.config(command=self.text_area.yview)
        else:
            self.text_area = scrolledtext.ScrolledText(
                self.data_frame,
                wrap=tk.WORD,
                height=rows,
                background=Theme.BG_TERTIARY,
                foreground=Theme.TEXT_MAIN,
                insertbackground=Theme.TEXT_MAIN,
                state='disabled'
            )
            self.text_area.pack(fill='both', expand=True)

        self.rows_list = []

    def clear(self):
        """清空内容"""
        self.rows_list.clear()

    def add_row(self, key, value):
        """添加一行"""
        self.rows_list.append((key, value))

    def display(self):
        """显示内容"""
        self.text_area.config(state='normal')
        content = ""
        for key, value in self.rows_list:
            content += f"{key:<15}: {value}\n"
        self.text_area.delete('1.0', tk.END)
        self.text_area.insert('1.0', content.strip())
        self.text_area.config(state='disabled')


class BenchmarkTab(ttk.Frame):
    """评测选项卡"""

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.benchmark_results = []
        self.setup_ui()

    def setup_ui(self):
        # 步骤 1：模型选择
        step1 = ttk.LabelFrame(self, text="步骤 1: 选择模型", padding=10)
        step1.pack(fill='x', padx=20, pady=10)

        self.model_var = tk.StringVar()
        models = ["llama3.1:8b", "llama3.2:3b"]  # 示例
        model_combo = ttk.Combobox(
            step1,
            textvariable=self.model_var,
            values=models,
            state="readonly",
            width=40
        )
        model_combo.pack(pady=5)

        # 步骤 2：测试集选择
        step2 = ttk.LabelFrame(self, text="步骤 2: 选择测试集", padding=10)
        step2.pack(fill='x', padx=20, pady=10)

        frame = ttk.Frame(step2)
        frame.pack()

        self.use_ifeval = tk.BooleanVar(value=True)
        cb_ifeval = ttk.Checkbutton(frame, text="IFEval (指令遵循)", variable=self.use_ifeval)
        cb_ifeval.grid(row=0, column=0, sticky='w', pady=5)

        self.ifeval_n = tk.IntVar(value=5)
        scale_ifeval = ttk.Scale(frame, from_=1, to=10, variable=self.ifeval_n)
        scale_ifeval.grid(row=0, column=1, sticky='w')

        self.use_mmlu = tk.BooleanVar(value=False)
        cb_mmlu = ttk.Checkbutton(frame, text="MMLU-Pro STEM", variable=self.use_mmlu)
        cb_mmlu.grid(row=1, column=0, sticky='w', pady=5)

        self.mmlu_n = tk.IntVar(value=3)
        scale_mmlu = ttk.Scale(frame, from_=1, to=20, variable=self.mmlu_n)
        scale_mmlu.grid(row=1, column=1, sticky='w')

        # 步骤 3：执行按钮
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=10)

        btn_run = ttk.Button(
            btn_frame,
            text="🚀 开始评测",
            command=self.run_benchmark,
            width=20
        )
        btn_run.pack(pady=5)

        # 进度条
        self.progress = ttk.Progressbar(self, mode='indeterminate')
        self.progress.pack(fill='x', padx=20, pady=10)

        # 结果显示区
        result_header = ttk.Label(
            self,
            text="评测结果",
            font=("Segoe UI", 14, "bold"),
            foreground=Theme.ACCENT
        )
        result_header.pack(fill='x', padx=20, pady=(20, 10))

        self.result_text = scrolledtext.ScrolledText(
            self,
            height=20,
            background=Theme.BG_TERTIARY,
            foreground=Theme.TEXT_MAIN,
            insertbackground=Theme.TEXT_MAIN
        )
        self.result_text.pack(fill='both', expand=True, padx=20, pady=5)

    def run_benchmark(self):
        """运行评测"""
        model = self.model_var.get()

        if not model:
            messagebox.showwarning("警告", "请选择模型")
            return

        ifeval_n = self.ifeval_n.get() if self.use_ifeval.get() else 0
        mmlu_n = self.mmlu_n.get() if self.use_mmlu.get() else 0

        if ifeval_n == 0 and mmlu_n == 0:
            messagebox.showwarning("警告", "请至少选择一个测试集")
            return

        total = ifeval_n + mmlu_n

        self.progress.start()
        self.result_text.config(state='disabled')
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert('1.0', f"正在评测 {model}... ({total} 题)\n\n")

        def benchmark_task():
            try:
                from benchmark.testset_loader import TestSetLoader
                from benchmark.evaluation_runner import EvaluationRunner
                from benchmark.scorers.literal_match_scorer import LiteralMatchScorer
                from benchmark.testset_loader import TestSetConfig

                loader = TestSetLoader()
                test_items = []
                testset_name = ""

                if ifeval_n > 0:
                    items = loader.load_builtin("ifeval", subset_size=ifeval_n)
                    test_items.extend(items)
                    testset_name = "IFEval"

                if mmlu_n > 0:
                    items = loader.load_builtin("mmlu_pro", subset_size=mmlu_n, domains=["stem"])
                    test_items.extend(items)
                    testset_name = testset_name + ("+MMLU" if testset_name else "MMLU")

                runner = EvaluationRunner()
                scorer = LiteralMatchScorer()
                config = TestSetConfig(name=testset_name, total_questions=len(test_items))

                result = runner.run(
                    model_name=model,
                    testset=test_items,
                    scorer=scorer,
                    ollama_host="http://localhost:11434",
                    testset_config=config
                )

                # 保存结果
                result_dict = result.to_dict()
                self.benchmark_results.append(result_dict)

                # 更新界面
                self.controller.after(0, lambda: self.show_result(result))

            except Exception as e:
                import traceback
                error_msg = f"评测失败：{e}\n\n{traceback.format_exc()}"
                self.controller.after(0, lambda: messagebox.showerror("错误", error_msg))

        threading.Thread(target=benchmark_task, daemon=True).start()

    def show_result(self, result):
        """显示评测结果"""
        self.progress.stop()

        self.result_text.config(state='normal')
        self.result_text.delete('1.0', tk.END)

        lines = [
            "=" * 50,
            f"模型：{result.model_name}",
            f"测试集：{result.testset_name}",
            "=" * 50,
            "",
            "关键指标:",
            f"  • 平均得分：{result.avg_score:.3f} ({result.normalized_score:.1f}/100)",
            f"  • 平均速度：{result.avg_tokens_per_second:.1f} tokens/s",
            f"  • 首字延迟：{result.avg_ttft_ms:.0f} ms",
            f"  • GPU 峰值：{result.peak_gpu_memory_mb} MB",
            f"  • CPU 峰值：{result.peak_cpu_percent:.1f}%",
            f"  • 内存峰值：{result.peak_ram_mb} MB",
            "",
            "-" * 50,
            "每题评分详情:",
            "-" * 50,
        ]

        for i, item in enumerate(result.items_evaluated[:10], 1):
            status = "✅" if item.get('is_correct') else "❌"
            lines.extend([
                f"{i}. {status} {item['question_id']}",
                f"   得分：{item['normalized_score']:.0f}/100",
                f"   解释：{item.get('explanation', '')}",
            ])

        self.result_text.insert('1.0', '\n'.join(lines))
        self.result_text.config(state='disabled')


class RecommendationTab(ttk.Frame):
    """智能推荐选项卡"""

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.setup_ui()

    def setup_ui(self):
        ttk.Label(self, text="智能推荐引擎", font=("Segoe UI", 18)).pack(pady=10)

        ttk.Label(self, text="使用 DeepSeek API 进行智能推荐分析", font=("Segoe UI", 10)).pack()

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill='both', expand=True)

        ttk.Label(frame, text="场景偏好:").grid(row=0, column=0, sticky='w', pady=5)

        self.scenario_var = tk.StringVar(value="balanced")
        scenarios = [
            ("平衡模式", "balanced"),
            ("速度优先", "speed"),
            ("质量优先", "quality"),
            ("低显存优先", "memory"),
        ]
        for i, (label, value) in enumerate(scenarios):
            rb = ttk.Radiobutton(frame, text=label, variable=self.scenario_var, value=value)
            rb.grid(row=0, column=i+1, sticky='w', padx=10)

        btn_gen = ttk.Button(
            frame,
            text="🔍 生成推荐",
            command=self.generate_recommendation,
            width=20
        )
        btn_gen.grid(row=1, column=0, pady=20)

        self.recommend_output = scrolledtext.ScrolledText(
            frame,
            height=15,
            background=Theme.BG_TERTIARY,
            foreground=Theme.TEXT_MAIN,
            insertbackground=Theme.TEXT_MAIN
        )
        self.recommend_output.grid(row=2, column=0, columnspan=4, pady=10, sticky='news')

    def generate_recommendation(self):
        """生成推荐建议"""
        from hardware_scanner import get_hardware_scanner

        scenario = self.scenario_var.get()

        # 获取硬件信息
        try:
            scanner = get_hardware_scanner()
            if not scanner:
                raise Exception("硬件扫描器不可用")

            info = scanner.scan()

            prompt = self.build_prompt(info, scenario)

            self.recommend_output.config(state='normal')
            self.recommend_output.delete('1.0', tk.END)
            self.recommend_output.insert('1.0', "正在调用 DeepSeek API...\n")
            self.recommend_output.config(state='disabled')

            def api_task():
                try:
                    import requests
                    response = requests.post(
                        "https://api.deepseek.com/v1/chat/completions",
                        headers={
                            "Authorization": "Bearer sk-YOUR_API_KEY",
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
                    result = data["choices"][0]["message"]["content"]

                    self.controller.after(0, lambda: self.show_result(result))

                except Exception as e:
                    self.controller.after(0, lambda: messagebox.showerror("API 错误", str(e)))

            threading.Thread(target=api_task, daemon=True).start()

        except Exception as e:
            messagebox.showerror("错误", f"无法获取硬件信息：{e}")

    def build_prompt(self, hw_info, scenario: str):
        """构建提示词"""
        cpu = hw_info.cpu_info.model or "未知"
        cores = hw_info.cpu_info.cores
        threads = hw_info.cpu_info.threads
        ram = round(hw_info.memory_info.total_gb, 1)

        gpu = hw_info.gpu_info.model or "未知"
        vram = hw_info.gpu_info.total_memory_mb

        desc = "平衡性能与质量"
        if scenario == "speed":
            desc = "优先响应速度，适合对话机器人"
        elif scenario == "quality":
            desc = "优先准确率，适合专业任务"
        elif scenario == "memory":
            desc = "优化显存占用，适合低端设备"

        return f"""你是一个 AI 模型选型专家。我需要根据以下硬件和使用场景推荐最适合的本地 AI 模型。

我的配置:
- CPU: {cpu} ({cores}核/{threads}线程)
- 内存：{ram} GB
- GPU: {gpu}
- 显存：{vram} MB

使用场景：{desc}

请为我给出:
1. 推荐的模型参数量范围
2. 量化级别建议
3. 部署建议

请用中文简洁回答。"""

    def show_result(self, result: str):
        """显示结果"""
        self.recommend_output.config(state='normal')
        self.recommend_output.delete('1.0', tk.END)
        self.recommend_output.insert('1.0', result)
        self.recommend_output.config(state='disabled')


class MainApp(tk.Tk):
    """主应用程序窗口"""

    def __init__(self):
        super().__init__()

        self.title("Atropine - AI 模型效能评测系统")
        self.geometry("900x700")

        # 设置样式
        self.style = ttk.Style()
        self.style.theme_use('clam')

        # 配置颜色
        self.style.configure("Card.TFrame", background=Theme.BG_SECONDARY)
        self.style.configure("OuterCard.TFrame", background=Theme.BG_TERTIARY)
        self.style.configure("TitleBar.TFrame", background=Theme.BG_SECONDARY)
        self.style.configure("InnerCard.TFrame", background=Theme.BG_TERTIARY)
        self.style.configure("TButton", background=Theme.BG_TERTIARY, foreground=Theme.TEXT_MAIN)
        self.style.map("TButton", background=[('active', Theme.ACCENT)])

        # 创建标签页控制器
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(expand=True, fill='both', padx=10, pady=10)

        # 各选项卡
        benchmark_tab = BenchmarkTab(self.tabs, self)
        hardware_tab = HardwareTab(self.tabs, self)
        recommendation_tab = RecommendationTab(self.tabs, self)

        # 添加选项卡
        self.tabs.add(benchmark_tab, text="📊 快速评测")
        self.tabs.add(hardware_tab, text="🖥️ 硬件信息")
        self.tabs.add(recommendation_tab, text="💡 智能推荐")

        # 状态栏
        self.status_bar = ttk.Label(self, text="就绪 | v0.3.0", relief=tk.SUNKEN)
        self.status_bar.pack(side=tk.BOTTOM, fill='x')

    def show_loading(self, message: str):
        """显示加载消息"""
        self.status_bar.config(text=message)

    def show_message(self, message: str):
        """显示消息"""
        self.status_bar.config(text=message)


def main():
    app = MainApp()
    app.mainloop()


if __name__ == "__main__":
    main()
