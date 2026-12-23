#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Atropine - 桌面客户端（现代界面 v0.4.0）

基于 Tkinter 的原生 GUI：
- Windows 11 风格侧边导航 + 内容区
- 圆角卡片式硬件信息展示
- 后台线程评测，界面不阻塞
- DeepSeek AI 推荐集成

运行: python main_gui.py
打包: pyinstaller --onefile --windowed --name Atropine main_gui.py
"""

import json
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# ============================================================
# 主题常量
# ============================================================
BG_DARK       = "#0f172a"   # 主背景（深蓝黑）
BG_NAV        = "#1e293b"   # 侧边导航背景
BG_CARD       = "#16213e"   # 卡片背景
CARD_ACTIVE   = "#1d2d50"   # 高亮卡片
FG_TEXT       = "#e2e8f0"   # 正文
FG_MUTED      = "#94a3b8"   # 次要文字
ACCENT        = "#38bdf8"   # 强调色（天蓝）
ACCENT_DARK   = "#0ea5e9"   # 深强调色
SUCCESS       = "#4ade80"   # 成功绿
WARNING       = "#fbbf24"   # 警告黄
ERROR         = "#f87171"   # 错误红
FONT          = ("Segoe UI", 10)
FONT_TITLE    = ("Segoe UI", 13, "bold")
FONT_HEADER   = ("Segoe UI", 20, "bold")
FONT_SMALL    = ("Segoe UI", 9)
FONT_MONO     = ("Consolas", 9)


# ============================================================
# 工具函数
# ============================================================
def round_rect(canvas, x1, y1, x2, y2, r=12, **kwargs):
    """在 Canvas 上绘制圆角矩形"""
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class NavButton(tk.Canvas):
    """侧边导航按钮（圆角高亮条）"""

    def __init__(self, master, text, icon, command=None, active=False, bg=BG_NAV, fg=FG_TEXT):
        super().__init__(master, bg=bg, highlightthickness=0, height=44, bd=0)
        self.command = command
        self.text = text
        self.icon = icon
        self.active = active
        self.hover = False
        self.width = 220

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._draw()

    def _draw(self):
        self.delete("all")
        # 高亮条
        if self.active:
            round_rect(self, 4, 4, 6, 40, r=3, fill=ACCENT, outline="")
        # 背景
        bg = CARD_ACTIVE if (self.active or self.hover) else self.winfo_toplevel().cget("bg")
        self.itemconfig("bg_rect", fill=bg) if self.find_withtag("bg_rect") else None
        # 图标 + 文字
        self.create_text(22, 22, text=self.icon, anchor="w", fill=ACCENT,
                         font=("Segoe UI Emoji", 11))
        self.create_text(100, 22, text=self.text, anchor="center",
                         fill=FG_TEXT if self.active else FG_MUTED,
                         font=FONT)

    def _on_enter(self, _):
        self.hover = True
        self._draw()

    def _on_leave(self, _):
        self.hover = False
        self._draw()

    def _on_click(self, _):
        if self.command:
            self.command()

    def set_active(self, active):
        self.active = active
        self._draw()


class AtropineClient:
    """Atropine 桌面应用主类"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Atropine - AI 模型效能评测系统")
        self.root.geometry("1150x760")
        self.root.minsize(1000, 680)
        self.root.configure(bg=BG_DARK)

        # 运行状态
        self.benchmark_results = []
        self.models = []
        self.current_model = None
        self.current_page = "benchmark"

        # 组件（延迟加载）
        self.scanner = None
        self.ollama_client = None

        # UI 控件引用
        self.hw_widgets = {}
        self.nav_buttons = {}
        self.pages = {}

        self._build_shell()
        self._load_components()

    # ============================================================
    # 骨架构建
    # ============================================================
    def _build_shell(self):
        """构建主窗口骨架：Header / Nav / Content / Status"""

        # ---------- Header ----------
        header = tk.Frame(self.root, bg=BG_DARK, padx=24, pady=14)
        header.pack(fill="x")
        tk.Label(header, text="⚡ Atropine",
                 font=FONT_HEADER, bg=BG_DARK, fg=ACCENT).pack(side="left")
        tk.Label(header, text="AI 模型效能评测系统",
                 font=FONT, bg=BG_DARK, fg=FG_MUTED).pack(side="left", padx=12, pady=4)
        tk.Label(header, text="v0.4.0",
                 font=FONT_SMALL, bg=BG_DARK, fg=FG_MUTED).pack(side="right")

        # ---------- 主体 ----------
        body = tk.Frame(self.root, bg=BG_DARK)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        # 左侧导航
        nav = tk.Frame(body, bg=BG_NAV, width=230)
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)

        nav_items = [
            ("benchmark", "🚀", "快速评测"),
            ("recommend", "💡", "智能推荐"),
            ("hardware", "🖥️", "硬件信息"),
            ("history", "📊", "历史记录"),
            ("settings", "⚙️", "设置"),
        ]

        self.nav_buttons = {}
        for key, icon, txt in nav_items:
            btn = NavButton(nav, txt, icon, command=lambda k=key: self.show_page(k))
            btn.pack(fill="x", padx=8, pady=3)
            self.nav_buttons[key] = btn

        # 底部状态指示
        status_box = tk.Frame(nav, bg=BG_NAV, padx=12, pady=10)
        status_box.pack(side="bottom", fill="x")
        self.nav_status = tk.Label(status_box, text="● Ollama 未连接",
                                   font=FONT_SMALL, bg=BG_NAV, fg=WARNING, anchor="w")
        self.nav_status.pack(fill="x")

        # 右侧内容区
        self.content = tk.Frame(body, bg=BG_DARK)
        self.content.pack(side="left", fill="both", expand=True, padx=(16, 0))

        # ---------- 状态栏 ----------
        self.status_var = tk.StringVar(value="就绪")
        self.status_bar = tk.Label(self.root, textvariable=self.status_var,
                                   font=FONT_SMALL, bg=BG_DARK, fg=FG_MUTED, anchor="w")
        self.status_bar.pack(fill="x", padx=16, pady=(0, 8))

    # ============================================================
    # 组件加载
    # ============================================================
    def _load_components(self):
        """加载核心模块（后台线程避免阻塞）"""
        def loader():
            # 硬件扫描
            from hardware_scanner import get_hardware_scanner
            self.scanner = get_hardware_scanner()

            # Ollama
            from model_manager import OllamaClient
            self.ollama_client = OllamaClient(host="http://localhost:11434")

            self.root.after(0, self._after_load)

        threading.Thread(target=loader, daemon=True).start()
        self.show_page("benchmark")

    def _after_load(self):
        """组件加载完成后的回调"""
        if self.ollama_client and self.ollama_client.is_available():
            self.nav_status.config(text="● Ollama 已连接", fg=SUCCESS)
            self.status_var.set("✓ Ollama 已连接")
            self._refresh_models()
            # 若用户在硬件页则重新渲染（此时扫描器已就绪）
            if not self.scanner:
                self.nav_status.config(text="● 扫描器不可用", fg=WARNING)
        else:
            self.nav_status.config(text="● Ollama 未连接", fg=ERROR)
            self.status_var.set("✗ Ollama 未连接 - 请运行 'ollama serve'")

        # 刷新当前页面（如果用户停在评测/硬件页）
        if self.current_page in ("benchmark", "hardware"):
            self.show_page(self.current_page)

    # ============================================================
    # 页面切换
    # ============================================================
    def show_page(self, page_key):
        """切换到指定页面"""
        self.current_page = page_key

        # 更新导航高亮
        for key, btn in self.nav_buttons.items():
            btn.set_active(key == page_key)

        # 清除现有内容
        for child in self.content.winfo_children():
            child.destroy()

        # 渲染对应页面
        renderers = {
            "benchmark": self._render_benchmark_page,
            "recommend": self._render_recommend_page,
            "hardware": self._render_hardware_page,
            "history": self._render_history_page,
            "settings": self._render_settings_page,
        }
        renderers[page_key]()

    # ============================================================
    # 页面：快速评测
    # ============================================================
    def _render_benchmark_page(self):
        page = tk.Frame(self.content, bg=BG_DARK)
        page.pack(fill="both", expand=True)

        self._page_title(page, "🚀 快速评测", "选择一个模型与测试集，一键评估性能表现")

        # 左右布局
        body = tk.Frame(page, bg=BG_DARK)
        body.pack(fill="both", expand=True, pady=12)

        # -------- 左侧：控制面板 --------
        left = tk.Frame(body, bg=BG_DARK, width=420)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        # 卡片：选择模型
        card1 = self._card(left, "步骤 1 · 选择模型")
        card1.pack(fill="x", pady=(0, 10))

        model_row = tk.Frame(card1, bg=BG_CARD)
        model_row.pack(fill="x")
        self.model_var = tk.StringVar()
        self.model_combo = ttk.Combobox(model_row, textvariable=self.model_var,
                                        state="readonly", font=FONT)
        self.model_combo.pack(side="left", fill="x", expand=True, ipady=4)
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_selected)
        ttk.Button(model_row, text="⟳", style="Atro.TButton",
                   command=self._refresh_models).pack(side="left", padx=(6, 0))

        self._populate_model_combo()

        # 卡片：测试集
        card2 = self._card(left, "步骤 2 · 选择测试集")
        card2.pack(fill="x", pady=(0, 10))

        self.use_ifeval = tk.BooleanVar(value=True)
        tk.Checkbutton(card2, text="IFEval（指令遵循）", variable=self.use_ifeval,
                       bg=BG_CARD, fg=FG_TEXT, selectcolor=BG_NAV,
                       activebackground=BG_CARD, activeforeground=ACCENT,
                       font=FONT).pack(anchor="w")

        qty_row = tk.Frame(card2, bg=BG_CARD)
        qty_row.pack(fill="x", pady=(4, 0))
        tk.Label(qty_row, text="题目数量", bg=BG_CARD, fg=FG_MUTED, font=FONT_SMALL).pack(side="left")
        self.ifeval_n_var = tk.IntVar(value=5)
        tk.Spinbox(qty_row, from_=1, to=20, textvariable=self.ifeval_n_var, width=5,
                   bg=BG_NAV, fg=FG_TEXT, insertbackground=FG_TEXT).pack(side="right")

        self.use_mmlu = tk.BooleanVar(value=False)
        tk.Checkbutton(card2, text="MMLU-Pro（STEM 推理）", variable=self.use_mmlu,
                       bg=BG_CARD, fg=FG_TEXT, selectcolor=BG_NAV,
                       activebackground=BG_CARD, activeforeground=ACCENT,
                       font=FONT).pack(anchor="w", pady=(8, 0))

        # 卡片：执行
        card3 = self._card(left, "步骤 3 · 执行评测")
        card3.pack(fill="x")

        self.start_btn = tk.Button(card3, text="▶ 开始评测", bg=ACCENT, fg=BG_DARK,
                                   font=("Segoe UI", 11, "bold"), relief="flat",
                                   activebackground=ACCENT_DARK, activeforeground="white",
                                   cursor="hand2", command=self._start_benchmark)
        self.start_btn.pack(fill="x", ipady=6)

        self.progress_bar = ttk.Progressbar(card3, mode="determinate", style="Atro.Horizontal.TProgressbar")
        self.progress_bar.pack(fill="x", pady=(10, 0))

        self.progress_label = tk.Label(card3, text="", bg=BG_CARD, fg=FG_MUTED, font=FONT_SMALL)
        self.progress_label.pack(fill="x")

        # -------- 右侧：结果显示 --------
        right = tk.Frame(body, bg=BG_DARK)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))

        self._page_title(right, "评测结果", "", small=True)
        self.result_text = scrolledtext.ScrolledText(right, bg="#0b1120", fg=FG_TEXT,
                                                     insertbackground=FG_TEXT,
                                                     font=FONT_MONO, wrap="word",
                                                     relief="flat", padx=12, pady=10)
        self.result_text.pack(fill="both", expand=True)

        self.failed_check = tk.BooleanVar(value=False)

    def _start_benchmark(self):
        """启动评测（后台线程）"""
        if not self.current_model:
            messagebox.showwarning("提示", "请先选择模型")
            return

        ifeval_n = self.ifeval_n_var.get() if self.use_ifeval.get() else 0
        mmlu_n = self.ifeval_n_var.get() if self.use_mmlu.get() else 0

        if ifeval_n + mmlu_n == 0:
            messagebox.showwarning("提示", "请至少选择一个测试集")
            return

        self.start_btn.config(state="disabled", text="⏳ 评测中...")

        def worker():
            try:
                from benchmark.evaluation_runner import EvaluationRunner
                from benchmark.scorers.literal_match_scorer import LiteralMatchScorer
                from benchmark.testset_loader import TestSetConfig, TestSetLoader

                loader = TestSetLoader()
                items = []
                if ifeval_n:
                    items += loader.load_builtin("ifeval", subset_size=ifeval_n)
                if mmlu_n:
                    items += loader.load_builtin("mmlu_pro", subset_size=mmlu_n, domains=["stem"])

                names = []
                if ifeval_n:
                    names.append("IFEval")
                if mmlu_n:
                    names.append("MMLU")
                config = TestSetConfig(name="+".join(names), total_questions=len(items))

                runner = EvaluationRunner()
                runner.set_progress_callback(self._on_progress)
                result = runner.run(
                    model_name=self.current_model,
                    testset=items,
                    scorer=LiteralMatchScorer(),
                    ollama_host="http://localhost:11434",
                    testset_config=config,
                )
                self.benchmark_results.append(result.to_dict())
                self.root.after(0, lambda: self._show_result(result.to_dict()))

            except Exception as e:
                self.root.after(0, lambda: (messagebox.showerror("评测失败", str(e)),
                                            self._on_benchmark_done()))

        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, current, total):
        """进度回调（线程安全）"""
        pct = int(current / total * 100)
        self.root.after(0, lambda: (
            self.progress_bar.config(value=pct),
            self.progress_label.config(text=f"进度：{current}/{total}（{pct}%）"),
        ))

    def _on_benchmark_done(self):
        self.start_btn.config(state="normal", text="▶ 开始评测")
        self.progress_bar.config(value=0)

    def _show_result(self, result: dict):
        """在结果区渲染评测报告"""
        self._on_benchmark_done()

        acc = result.get("accuracy", {})
        perf = result.get("performance", {})
        model = result.get("model", {})
        ts = result.get("testset", {})

        lines = [
            "=" * 58,
            " ✅ 评测完成",
            "=" * 58,
            f" 模型    : {model.get('name', 'N/A')}",
            f" 测试集  : {ts.get('name', 'N/A')}",
            f" 完成    : {ts.get('completed', 0)} / {ts.get('total_questions', 0)} 题",
            "",
            " ── 评分 ──",
            f" 平均得分       : {acc.get('avg_score', 0):.3f}",
            f" 归一化得分     : {acc.get('normalized_score', 0):.1f} / 100",
            "",
            " ── 性能 ──",
            f" 推理速度       : {perf.get('avg_tokens_per_second', 0):.1f} tokens/s",
            f" 首字延迟       : {perf.get('avg_ttft_ms', 0):.0f} ms",
            "",
            " ── 资源占用 ──",
            f" GPU 显存峰值   : {perf.get('peak_gpu_memory_mb', 0)} MB",
            f" CPU 峰值使用率 : {perf.get('peak_cpu_percent', 0):.1f} %",
            f" 内存峰值       : {perf.get('peak_ram_mb', 0)} MB",
            "=" * 58,
            "",
        ]

        items = acc.get("items_evaluated", [])
        if items:
            lines.append("每题目明细：")
            lines.append("-" * 58)
            for i, it in enumerate(items):
                mark = "✓" if it.get("is_correct") else "✗"
                lines.append(
                    f"  [{mark}] Q{i+1}  {it.get('score', 0):+.2f}  "
                    f"{it.get('explanation', '')[:40]}")
            lines.append("-" * 58)

        self.result_text.delete("1.0", tk.END)
        self.result_text.insert(tk.END, "\n".join(lines))

    # ============================================================
    # 页面：智能推荐
    # ============================================================
    def _render_recommend_page(self):
        page = tk.Frame(self.content, bg=BG_DARK)
        page.pack(fill="both", expand=True)

        self._page_title(page, "💡 智能推荐", "基于您的硬件配置与评测数据，由 DeepSeek AI 给出部署建议")

        body = tk.Frame(page, bg=BG_DARK)
        body.pack(fill="both", expand=True, pady=12)

        # 控制栏
        control = tk.Frame(body, bg=BG_CARD, padx=16, pady=12)
        control.pack(fill="x")

        tk.Label(control, text="场景偏好：", bg=BG_CARD, fg=FG_MUTED, font=FONT).pack(side="left")

        self.scenario_var = tk.StringVar(value="balanced")
        for key, label in [("speed", "⚡ 速度优先"), ("balanced", "⚖️ 平衡"),
                           ("quality", "🎯 质量优先"), ("memory", "💾 低显存")]:
            tk.Radiobutton(control, text=label, variable=self.scenario_var, value=key,
                           bg=BG_CARD, fg=FG_TEXT, selectcolor=BG_CARD,
                           activebackground=BG_CARD, activeforeground=ACCENT,
                           font=FONT).pack(side="left", padx=8)

        ttk.Button(control, text="🔍 生成推荐", style="Atro.TButton",
                   command=self._generate_recommendation).pack(side="right")

        self.rec_text = scrolledtext.ScrolledText(body, bg="#0b1120", fg=FG_TEXT,
                                                  insertbackground=FG_TEXT,
                                                  font=FONT_MONO, wrap="word",
                                                  relief="flat", padx=12, pady=10)
        self.rec_text.pack(fill="both", expand=True, pady=(10, 0))

    def _generate_recommendation(self):
        """调用 DeepSeek 生成推荐"""
        self.rec_text.delete("1.0", tk.END)
        self.rec_text.insert(tk.END, "⏳ 正在请求 DeepSeek AI 分析...\n")

        def worker():
            try:
                hw = self.scanner.scan() if self.scanner else None
                hw_lines = []
                if hw:
                    cpu = hw.cpu_info.model or "未知"
                    ram = f"{hw.memory_info.total_gb:.1f} GB"
                    gpu = hw.gpu_info.model or "未知"
                    vram = hw.gpu_info.total_memory_mb
                    hw_lines = [f"CPU: {cpu}", f"RAM: {ram}", f"GPU: {gpu} ({vram} MB)"]
                else:
                    hw_lines = ["（无法获取硬件信息）"]

                eval_lines = []
                for r in self.benchmark_results[-5:]:  # 最近 5 条
                    eval_lines.append(
                        f"- {r['model']['name']}: 得分 {r['accuracy']['normalized_score']:.1f}, "
                        f"速度 {r['performance']['avg_tokens_per_second']:.1f}t/s, "
                        f"显存 {r['performance']['peak_gpu_memory_mb']}MB")

                prompt = f"""你是 AI 模型部署专家。用户硬件如下：
{chr(10).join(hw_lines)}

使用场景：{self.scenario_var.get()}（balanced=平衡/speed=速度优先/quality=质量优先/memory=低显存优先）

已有评测记录：
{chr(10).join(eval_lines) if eval_lines else '（暂无评测数据）'}

请用中文给出：
1. 我硬件下可流畅运行的最大模型参数量范围
2. 推荐的量化级别（Q4/Q5/Q8 等）及理由
3. 结合评测数据给出最优模型建议（若有）
4. 2-3 条实用性部署建议（上下文长度、并发等）

要求：简洁、专业、条理清晰，400 字以内。"""

                import requests
                resp = requests.post(
                    "https://api.deepseek.com/v1/chat/completions",
                    headers={
                        "Authorization": "Bearer sk-YOUR_API_KEY",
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
                data = resp.json()
                content = data["choices"][0]["message"]["content"]

                self.root.after(0, lambda: (
                    self.rec_text.delete("1.0", tk.END),
                    self.rec_text.insert(tk.END, content),
                ))

            except Exception as e:
                self.root.after(0, lambda: (
                    self.rec_text.delete("1.0", tk.END),
                    self.rec_text.insert(tk.END, f"❌ 请求失败：{e}\n\n请检查网络与 API Key。"),
                ))

        threading.Thread(target=worker, daemon=True).start()

    # ============================================================
    # 页面：硬件信息
    # ============================================================
    def _render_hardware_page(self):
        """渲染硬件信息页（卡片式）"""
        page = tk.Frame(self.content, bg=BG_DARK)
        page.pack(fill="both", expand=True)

        head = tk.Frame(page, bg=BG_DARK)
        head.pack(fill="x")
        self._page_title(head, "🖥️ 硬件信息", "设备配置总览")

        ttk.Button(head, text="⟳ 重新扫描", style="Atro.TButton",
                   command=self._render_hardware_page).pack(side="right")

        if not self.scanner:
            tk.Label(page, text="✗ 硬件扫描仪不可用", bg=BG_DARK,
                     fg=ERROR, font=FONT).pack(pady=40)
            return

        self.hw_cleanup = []  # 用于保存需清理的引用

        body = tk.Frame(page, bg=BG_DARK)
        body.pack(fill="both", expand=True, pady=10)

        try:
            info = self.scanner.scan()
        except Exception as e:
            tk.Label(page, text=f"扫描失败：{e}", bg=BG_DARK, fg=ERROR,
                     font=FONT).pack(pady=40)
            return

        # ---- 行 1：处理器 + 内存 ----
        row1 = tk.Frame(body, bg=BG_DARK)
        row1.pack(fill="x")

        # 处理器卡片
        cpu_card = self._info_card(row1, "💻 处理器")
        cpu_card.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._value_row(cpu_card, "型号", info.cpu_info.model or "N/A")
        self._value_row(cpu_card, "核心 / 线程",
                        f"{info.cpu_info.cores} 核 / {info.cpu_info.threads} 线程")
        self._value_row(cpu_card, "当前频率",
                        f"{info.cpu_info.current_frequency_mhz:.0f} MHz")

        # 内存卡片
        mem_card = self._info_card(row1, "🧠 内存")
        mem_card.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self._value_row(mem_card, "总容量", f"{info.memory_info.total_gb:.1f} GB")
        self._value_row(mem_card, "可用", f"{info.memory_info.available_gb:.1f} GB")
        self._value_row(mem_card, "使用率",
                        f"{info.memory_info.percent_used:.1f} %",
                        fg=SUCCESS if info.memory_info.percent_used < 85 else WARNING)

        # ---- 显卡 ----
        row2 = tk.Frame(body, bg=BG_DARK)
        row2.pack(fill="x", pady=(12, 0))

        gpu_card = self._info_card(row2, "🎮 显卡")
        gpu_card.pack(fill="x")
        self._value_row(gpu_card, "型号", info.gpu_info.model or "N/A")
        self._value_row(gpu_card, "显存", f"{info.gpu_info.total_memory_mb} MB")
        self._value_row(gpu_card, "驱动版本", info.gpu_info.driver_version or "N/A")
        self._value_row(gpu_card, "CUDA", info.gpu_info.cuda_version or "未检测")
        self._value_row(gpu_card, "加速就绪",
                        "✅ 可用" if info.gpu_info.is_accelerated else "❌ 不可用",
                        fg=SUCCESS if info.gpu_info.is_accelerated else WARNING)

        # ---- 操作系统 ----
        row3 = tk.Frame(body, bg=BG_DARK)
        row3.pack(fill="x", pady=(12, 0))

        os_card = self._info_card(row3, "🪟 操作系统")
        os_card.pack(fill="x")
        self._value_row(os_card, "系统", info.os_info.name or "N/A")
        self._value_row(os_card, "版本", info.os_info.version or "N/A")
        self._value_row(os_card, "架构", f"{info.os_info.architecture}（"
                        f"{'64 位' if info.os_info.is_64bit else '32 位'}）")

    def _info_card(self, parent, title):
        """创建信息卡片"""
        card = tk.Frame(parent, bg=BG_CARD, padx=16, pady=12)
        tk.Label(card, text=title, font=FONT_TITLE, bg=BG_CARD,
                 fg=ACCENT).pack(anchor="w", pady=(0, 8))
        return card

    def _value_row(self, card, label, value, fg=FG_TEXT):
        """卡片内的键值行"""
        row = tk.Frame(card, bg=BG_CARD)
        row.pack(fill="x", pady=1)
        tk.Label(row, text=label, width=14, anchor="w", bg=BG_CARD,
                 fg=FG_MUTED, font=FONT).pack(side="left")
        tk.Label(row, text=value, anchor="e", bg=BG_CARD, fg=fg,
                 font=FONT).pack(side="left", expand=True)

    # ============================================================
    # 页面：历史记录
    # ============================================================
    def _render_history_page(self):
        page = tk.Frame(self.content, bg=BG_DARK)
        page.pack(fill="both", expand=True)

        head = tk.Frame(page, bg=BG_DARK)
        head.pack(fill="x")
        self._page_title(head, "📊 历史记录", "查看历次评测报告")

        ttk.Button(head, text="🗑 清空", style="Atro.TButton",
                   command=lambda: (self.benchmark_results.clear(),
                                    self._render_history_page())).pack(side="right")

        results_dir = PROJECT_ROOT / "data" / "results"
        files = sorted(results_dir.glob("*.json"), reverse=True)[:20] if results_dir.exists() else []
        records = []

        # 合并会话内 + 磁盘记录
        for r in self.benchmark_results:
            records.append(r)
        for fpath in files:
            try:
                with open(fpath, encoding="utf-8") as f:
                    records.append(json.load(f))
            except Exception:
                pass

        # 去重（按 run_id）
        seen, unique = set(), []
        for r in records:
            rid = r.get("run_id", "")
            if rid not in seen:
                seen.add(rid)
                unique.append(r)
        records = unique[:20]

        if not records:
            tk.Label(page, text="暂无评测记录，去「快速评测」跑一次吧！",
                     bg=BG_DARK, fg=FG_MUTED, font=FONT).pack(pady=60)
            return

        # 历史卡片
        for r in records:
            acc = r.get("accuracy", {})
            perf = r.get("performance", {})
            model = r.get("model", {})
            ts = r.get("testset", {})
            stamp = (r.get("timestamp") or "")[:16].replace("T", " ")

            card = tk.Frame(page, bg=BG_CARD, padx=14, pady=10)
            card.pack(fill="x", pady=4)

            head = tk.Frame(card, bg=BG_CARD)
            head.pack(fill="x")
            tk.Label(head, text=f"🗓 {stamp}", bg=BG_CARD, fg=FG_MUTED,
                     font=FONT_SMALL).pack(side="left")
            tk.Label(head, text=model.get("name", ""), bg=BG_CARD, fg=ACCENT,
                     font=FONT_TITLE).pack(side="left", padx=10)
            tk.Label(head, text=f"得分 {acc.get('normalized_score', 0):.0f}/100",
                     bg=BG_CARD,
                     fg=SUCCESS if acc.get("normalized_score", 0) >= 60 else WARNING,
                     font=("Segoe UI", 11, "bold")).pack(side="right")

            tk.Label(card, text=(
                f"{ts.get('name', '')} · 完成 {ts.get('completed', 0)}/{ts.get('total_questions', 0)} 题 · "
                f"{perf.get('avg_tokens_per_second', 0):.1f} tokens/s · "
                f"显存 {perf.get('peak_gpu_memory_mb', 0)}MB"),
                bg=BG_CARD, fg=FG_MUTED, font=FONT_SMALL).pack(anchor="w", pady=(6, 0))

    # ============================================================
    # 页面：设置
    # ============================================================
    def _render_settings_page(self):
        page = tk.Frame(self.content, bg=BG_DARK)
        page.pack(fill="both", expand=True)

        self._page_title(page, "⚙️ 设置", "应用配置")

        # Ollama 设置卡片
        card = self._info_card(page, "🔌 Ollama 连接", )
        card.pack(fill="x", pady=8)

        self.host_var = tk.StringVar(value="http://localhost:11434")
        row = tk.Frame(card, bg=BG_CARD)
        row.pack(fill="x", pady=4)
        tk.Label(row, text="服务地址", width=14, anchor="w", bg=BG_CARD,
                 fg=FG_MUTED, font=FONT).pack(side="left")
        entry = tk.Entry(row, textvariable=self.host_var, bg=BG_NAV, fg=FG_TEXT,
                         insertbackground=FG_TEXT, font=FONT)
        entry.pack(side="left", fill="x", expand=True, ipady=3)

        ttk.Button(card, text="测试连接", style="Atro.TButton",
                   command=self._test_connection).pack(fill="x", pady=(8, 0))

        # 关于卡片
        about_card = self._info_card(page, "ℹ️ 关于 Atropine")
        about_card.pack(fill="x", pady=8)

        about_text = (
            "Atropine v0.4.0\n"
            "AI 模型效能评测与自适应选型推荐系统\n\n"
            "· Phase 1 - 硬件采集 / Ollama 集成\n"
            "· Phase 2 - 评测引擎 / 资源监控\n"
            "· Phase 3 - 推荐引擎 / 桌面客户端\n\n"
            "开发日期：2026-09-01"
        )
        tk.Label(about_card, text=about_text, justify="left", bg=BG_CARD,
                 fg=FG_MUTED, font=FONT_SMALL).pack(anchor="w")

    def _test_connection(self):
        """测试 Ollama 连接"""
        try:
            from model_manager import OllamaClient
            client = OllamaClient(host=self.host_var.get())
            if client.is_available():
                count = len(client.list_models())
                messagebox.showinfo("连接成功", f"✓ 已连接，发现 {count} 个模型")
                self.ollama_client = client
                self.nav_status.config(text="● Ollama 已连接", fg=SUCCESS)
                self._refresh_models()
            else:
                messagebox.showerror("连接失败", "无法连接 Ollama 服务")
        except Exception as e:
            messagebox.showerror("错误", str(e))

    # ============================================================
    # 通用工具
    # ============================================================
    def _page_title(self, parent, title, subtitle=None, small=False):
        """页面标题"""
        wrapper = tk.Frame(parent, bg=BG_DARK)
        wrapper.pack(fill="x")
        tk.Label(wrapper, text=title, font=FONT_HEADER if not small else FONT_TITLE,
                 bg=BG_DARK, fg=FG_TEXT).pack(anchor="w")
        if subtitle:
            tk.Label(wrapper, text=subtitle, font=FONT_SMALL, bg=BG_DARK,
                     fg=FG_MUTED).pack(anchor="w")

    def _card(self, parent, title):
        """小卡片容器（含标题）"""
        card = tk.Frame(parent, bg=BG_CARD, padx=14, pady=12)
        tk.Label(card, text=title, font=FONT_TITLE, bg=BG_CARD,
                 fg=ACCENT).pack(anchor="w", pady=(0, 8))
        return card

    def _refresh_models(self):
        """刷新模型列表"""
        if not self.ollama_client:
            return
        try:
            models = self.ollama_client.list_models()
            self.models = [m.name for m in models]

            # 更新下拉框
            if hasattr(self, "model_combo"):
                self.model_combo["values"] = self.models
                if self.models:
                    self.model_combo.current(0)
                    self.current_model = self.models[0]

            self.status_var.set(f"✓ 发现 {len(self.models)} 个模型")

        except Exception as e:
            self.status_var.set(f"✗ 模型列表获取失败：{e}")

    def _populate_model_combo(self):
        """初始化模型下拉框（用于页面渲染时）"""
        if not hasattr(self, "model_combo"):
            return
        self.model_combo["values"] = self.models
        if self.models:
            self.model_combo.current(0)
            self.current_model = self.models[0]

    def _on_model_selected(self, _):
        self.current_model = self.model_var.get()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    try:
        # 注册自定义样式
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Atro.TButton",
                        background=ACCENT,
                        foreground=BG_DARK,
                        bordercolor=ACCENT,
                        focuscolor=ACCENT,
                        font=("Segoe UI", 9, "bold"))
        style.map("Atro.TButton",
                  background=[("active", ACCENT_DARK)],
                  foreground=[("active", "white")])
        style.configure("Atro.Horizontal.TProgressbar",
                        background=ACCENT,
                        troughcolor=BG_NAV,
                        bordercolor=BG_NAV,
                        lightcolor=ACCENT,
                        darkcolor=ACCENT)

        app = AtropineClient()
        app.run()
    except Exception as e:
        print(f"启动失败：{e}")
        import traceback
        traceback.print_exc()