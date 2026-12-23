# Atropine 1.0 — UI/UX 设计系统规范与核心页面原型 (`UI_UX_DESIGN_SPEC.md`)

**产品视觉定位：** **Professional AI Benchmarking Workstation**（专业本地 AI 模型评测与硬件性能工作站）  
**设计借鉴：** Linear（导航与信息层级）、Grafana（多轴时间序列硬件遥测）、LiveBench & LLMBenchmark（分域排行榜与置信度透明展示）、Artificial Analysis（质量 MQS 与运行性能 LPS 解耦矩阵）。

---

## 1. 全局设计系统（Design Tokens & 视觉语言）

### 1.1 色彩规范（默认深色主题，完整支持浅色主题）

不使用高饱和渐变和浮夸阴影，全部通过精确的背景明度阶梯与 `1px` 低对比边框构建面板层级：

| Token 变量 | Dark Theme（默认） | Light Theme | 用途说明 |
| :--- | :--- | :--- | :--- |
| `--bg-canvas` | `#0B0D11` | `#F6F8FA` | 应用底层画布背景 |
| `--bg-sidebar` | `#0F1218` | `#FFFFFF` | 左侧固定导航栏与顶部状态栏 |
| `--bg-panel` | `#141820` | `#FFFFFF` | 一级数据面板 / 图表容器 |
| `--bg-panel-elevated` | `#1B202B` | `#F0F3F6` | 二级悬浮层 / 表头 / 控件激活底色 |
| `--border-subtle` | `#232A36` | `#E2E8F0` | 面板分割线与卡片 `1px` 边框 |
| `--border-focus` | `#3B82F6` | `#2563EB` | 聚焦态与选中态边框 |
| `--text-primary` | `#EEF2F6` | `#0F172A` | 主标题、核心指标数值 |
| `--text-secondary` | `#94A3B8` | `#475569` | 次要说明、表头标签、坐标轴刻度 |
| `--text-muted` | `#64748B` | `#94A3B8` | `N/A` 禁用态、辅助时间戳 |
| `--accent-primary` | `#3B82F6` | `#2563EB` | 主操作按钮、高亮路由、主趋势线（蓝色） |
| `--status-ok` | `#10B981` | `#059669` | 服务在线、传感器 `valid`、Thermal Nominal（绿色） |
| `--status-warn` | `#F59E0B` | `#D97706` | 内存紧张、Thermal Fair/Serious、`Quick Mode` 非完整成绩提示（橙色） |
| `--status-danger` | `#EF4444` | `#DC2626` | 服务离线、降频告警、权限拒绝、不兼容（红色） |
| `--status-demo` | `#8B5CF6` | `#7C3AED` | `DEMO / SIMULATED` 模式专属隔离标识色 |

### 1.2 字体、间距与组件规范

- **正文字体**：`Inter, -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif`
- **数值等宽字体（强制）**：`"JetBrains Mono", "SF Mono", Consolas, monospace`，并启用 `font-variant-numeric: tabular-nums;` —— 所有温度（`°C`）、功耗（`W`）、电压（`V`）、电流（`A`）、频率（`MHz`）、推理速度（`tok/s`）、延迟（`ms`）与评分（`MQS/LPS`）均使用等宽对齐，确保实时跳动时布局零抖动。
- **几何尺度**：面板圆角统一 `6px`（按钮/标签 `4px`）；主工作区内边距 `16px–20px`，栅格间距 `12px`，保持高信息密度且呼吸感清晰。
- **图表铁律（ECharts）**：
  - **严禁不同量纲共用单 Y 轴**：例如“CPU 温度 (`°C`) + SoC 功耗 (`W`)”组合图必须采用左右双 Y 轴或上下联动分图（Linked Grids），并在轴标题与 Tooltip 中带齐精确单位。
  - **缺失与不可用传感器展示**：`status !== 'valid'` 时卡片显示 `N/A` + 状态徽标（如 `Passive Cooling` / `Permission Denied`），绝不渲染为 `0`。

---

## 2. 全局应用骨架与路由信息架构

```text
WorkstationLayout (100vw × 100vh)
├── TopStatusBar (高度 44px, 固定吸顶)
│   ├── [设备徽标] MacBook Air M4 (Mac16,12 · 24GB Unified) | macOS 27.4 arm64
│   ├── [服务状态] ● Ollama: Connected / Offline   ● Accel: Apple Metal   ● Collector: Native Active (1Hz)
│   ├── [全局任务] ▶ Running: qwen2.5:7b · IFEval (32/100 · 41.2 tok/s · Est. 2m10s) [点击展开抽屉]
│   └── [模式切换] [DEMO Badge (若开启)]  [Dark/Light]
├── LeftNavigationSidebar (宽度 216px, 可折叠至 60px)
│   ├── 1. Overview          (/overview)
│   ├── 2. Hardware Monitor  (/hardware)       -> 子标签: Overview | CPU | GPU | Memory | Sensors | History
│   ├── 3. Models            (/models)         -> 子视图: Catalog & Compatibility | Model Detail (/models/:id)
│   ├── 4. Benchmark Lab     (/benchmark-lab)  -> 子标签: Capability Benchmark | Standardized Perf Test | Datasets
│   ├── 5. Leaderboard       (/leaderboard)
│   ├── 6. Model Comparison  (/comparison)
│   ├── 7. Reports           (/reports)        -> 子视图: Report Archive | Report Detail (/reports/:id)
│   └── 8. Settings          (/settings)
└── MainWorkspace (自适应滚动区, 最小桌面支持 1280px, 兼容窄窗响应式折叠)
```

---

## 3. 核心页面结构原型（Wireframe Prototypes）

### 3.1 页面 1：`Overview`（数据驾驶舱 Dashboard）

```text
+--------------------------------------------------------------------------------------------------+
| [Device Banner] Apple M4 (4P+6E) · 24.0 GB Unified Memory · Metal Ready · Thermal: Nominal (OK)  |
+-------------+-------------+---------------+---------------+---------------+----------+-----------+
| CPU Load    | GPU Active  | Unified Mem   | SoC TempMax   | SoC Power     | Models   | Completed |
| 14.2 %      | 3.8 %       | 15.1 / 24.0GB | 44.6 °C       | 8.53 W        | 5 Ready  | 12 Runs   |
| P:2.9G E:1.8| Metal 10-C  | Comp:3.2G Sw:0| Status: Valid | DC-In: 20.2 V | Ollama   | v1.0 Prof |
+-------------+-------------+---------------+---------------+---------------+----------+-----------+
| [Real-Time Telemetry (Last 5m - Linked Dual Charts)]      | [MQS vs LPS Quadrant Scatter]        |
|  Chart A: CPU % / GPU % (0-100%)                          |   Y: MQS (Quality 0-100)             |
|  Chart B: SoC Power (W, Left Y) + SoC Temp (°C, Right Y)  |   X: LPS (Local Speed/Thermal 0-100) |
|  Min / Avg / Max summary strip                            |   Points: Local evaluated models     |
+-----------------------------------------------------------+--------------------------------------+
| [Recent Benchmark & Perf Tasks]            | [Top Recommended (Balanced α=0.65)] | [System Alerts]|
| #run_0912 qwen2.5:7b  Standard  MQS 74.2   | #1 qwen2.5:7b-q4_K_M  Suit: 78.4   | [i] Fan: N/A   |
| #prf_0910 llama3.2:3b Native    68.5 tok/s | #2 llama3.1:8b-q4_K_M Suit: 74.1   | Passive Cooling|
+--------------------------------------------+------------------------------------+----------------+
```

### 3.2 页面 2：`Hardware Monitor`（专业硬件监控工作台）

```text
+--------------------------------------------------------------------------------------------------+
| Tabs: [Overview] [CPU (4P+6E)] [GPU (Metal)] [Unified Memory] [All Sensors (28)] [History Charts]|
| Toolbar: Range [1m | 5m | 15m | 1h | Custom]  Task Filter [All | Bind to Run #...]  [Export CSV] |
+--------------------------------------------------------------------------------------------------+
| [Unified Memory Breakdown Bar - macOS M4 专项规范，不伪造独立 VRAM]                               |
| [==== App Used 9.8GB ====][== Wired 2.5GB ==][== Compressed 3.2GB ==][--- Free/Avail 8.5GB ---]  |
| Swap: 0.00 / 0.00 GB  |  Ollama Process Footprint: 5.42 GB  |  Metal Max Working Set: 18.00 GB   |
+------------------------------------------------+-------------------------------------------------+
| [Temperature Curve (°C)]                       | [Power & Electrical Curve]                      |
| P-Cluster / E-Cluster / GPU / Battery          | Left Y: CPU W / GPU W / ANE W / Package W       |
| Stats: Min 38.1°C | Avg 43.5°C | Max 67.2°C    | Right Y: DC-In 20.20 V / 0.42 A                 |
+------------------------------------------------+-------------------------------------------------+
| [Sensors Table] Search: [________] Category: [All v] Source: [All v]                             |
| Sensor ID             | Name               | Value     | Unit | Source        | Status           |
| soc_pcluster_temp     | P-Core Cluster Temp| 45.2      | °C   | iohid         | ● valid          |
| cpu_package_power     | CPU Package Power  | 3.18      | W    | ioreport      | ● valid          |
| cooling_fan_0_rpm     | System Fan 0       | N/A       | RPM  | apple_smc     | ○ unavailable    |
+--------------------------------------------------------------------------------------------------+
```

### 3.3 页面 3 & 4：`Models` 与 `Benchmark Lab`

- **`Models` 页面**：
  - 顶部搜索、量化筛选（`Q4_K_M / Q5_K_M / Q8_0 / FP16`）、运行态筛选（`Loaded in Memory` / `On Disk`）与 `+ Pull / Register Model`。
  - 列表/卡片展示：模型名、参数量、量化、磁盘体积、**本机兼容性徽标**（区分 `Theoretical Est: ~6.1 GB @ 8k ctx` 与 `Observed Peak: 6.48 GB`）、最新 MQS / LPS、操作（详情、预热加载、卸载、**二次输入名称确认删除**）。
- **`Benchmark Lab` 实验工作台**：
  - 顶部切换 **`[Capability Benchmark (能力评测)]`** 与 **`[Inference Performance Test (标准化推理性能压测)]`**（严格落实第六章“能力评测与推理性能测试相互独立”）。
  - 左栏 6 步实验向导：① 选择 1~N 个模型 → ② 选择成熟测试集（MMLU-Pro / IFEval / MATH-500 / CMMLU / GPQA Diamond / LiveCodeBench，展示数据集版本与 SHA256）→ ③ 选择测试模式（`Quick` / `Standard` / `Full`，带明确非完整榜单提示）→ ④ 推理参数与 `Native / Controlled` 模式 → ⑤ 耗时与内存预估面板（显式标注 `[Estimated]`）→ ⑥ 启动任务。
  - 右栏实时实验监控台（订阅 SSE，切走页面再切回自动重连恢复）：当前题号进度条、实时 TPS / TTFT、同步关联的本任务温度与功耗双轴曲线，`[Pause]`、`[Cancel]`、`[Retry Failed]` 控制按钮。

### 3.4 页面 5 & 6：`Leaderboard` 与 `Model Comparison`

```text
+--------------------------------------------------------------------------------------------------+
| Leaderboard   Scenario: [Balanced (0.65 MQS + 0.35 LPS) v]  Mode: [Standard v]  Device: [M4 24G v]|
| Filters: Domain [All]  Quant [All]  Search [______]                    [Compare Selected (3)] [CSV]|
+------+-------------------+----------+---------+-------------+------+------+------+------+------+--+
| Rank | Model             | Suitab.▼ | MQS     | LPS         | Know | Reas | Inst | Code | Zho  |HW|
+------+-------------------+----------+---------+-------------+------+------+------+------+------+--+
| #1   | qwen2.5:7b-q4_K_M | 78.4±1.2 | 76.8    | 81.4 (42t/s)| 74.0 | 71.5 | 81.2 | 78.0 | 79.3 |M4|
| #2   | llama3.1:8b-q4_K_M| 74.1±1.4 | 73.5    | 75.2 (34t/s)| 75.2 | 69.8 | 80.5 | 72.0 | 70.0 |M4|
| --   | phi3:mini (Partial)| Incomplete* | 68.0* (3/5) | 88.5| 66.0 | 70.0 | 68.0 | N/A  | N/A  |M4|
+------+-------------------+----------+---------+-------------+------+------+------+------+------+--+
(*注：未完成全部 5 个能力域规定评测的模型强制标记 Partial，不混入完整 MQS 正式排名；Quick 模式成绩带 [QUICK] 角标)
```

- **`Model Comparison` 页面**：支持并排选择 2–4 个模型，提供：① 五维能力雷达图（Knowledge / Reasoning / Instruction / Coding / Chinese）；② 推理效率分位数柱状图（TTFT 中位数+误差棒、Output TPS 中位数+误差棒）；③ 内存足迹构成对比条；④ 持续负载下的 **热稳定性曲线对比**（TPS 随时间衰减率 + Thermal Pressure 变化）。

### 3.5 页面 7 & 8：`Reports` 与 `Settings`

- **`Reports`**：自动归档每次正式评测，点击查看完整可复现实验单（设备指纹、OS 版本、Ollama 版本、数据集版本与 Hash、评分配置版本 `scoring_v1.0`、原始分项与置信区间、关联的完整温度/功耗时间序列图、数据完整性核验清单、评测局限性声明），右上角一键导出独立 HTML 与排版 PDF。
- **`Settings`**：配置各类传感器采样间隔、数据保留周期、Ollama 服务地址、评分权重自定义（生成新的用户评分版本 `custom_v*`，不篡改默认基准版本）、打开用户数据目录、开启/关闭 **独立 Demo Mode**。

---

## 4. 状态与异常体验完整性要求（落实第十二章 UI 验收）

每个页面必须同时实现以下 4 类状态组件：
1. **Loading 骨架态**：数据请求与原生采集器冷启动期间展示低闪烁深色骨架条。
2. **Empty 空数据态**：如未拉取任何 Ollama 模型或尚无评测报告时，展示清晰的操作引导（如一键复制 `ollama pull qwen2.5:7b` 或开启 Demo Mode 预览界面）。
3. **Error / Degraded 异常降级态**：如 Ollama 未启动时，顶部状态栏变红并提供重试按钮，但 `Hardware Monitor`、`Leaderboard`、`Reports` 依然 100% 正常可用。
4. **Demo Mode 显式隔离态**：开启 Demo Mode 时，顶部固定显示紫色警示条 `DEMO / SIMULATED MODE — 示例数据仅供界面演示，不计入正式评测与评分数据库`。
