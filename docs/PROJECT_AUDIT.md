# Atropine 1.0 — Phase 0 旧项目代码审计报告 (`PROJECT_AUDIT.md`)

**审计时间：** 2026-12-22  
**审计基准仓库：** `https://github.com/ljp518527-cmyk/atropine`（当前工作区副本）  
**本机实测环境：** Apple M4 (`Mac16,12` / `J713AP` / `A3240`, 10 核 CPU [4P+6E], 24 GB Unified Memory, macOS 27.4 `arm64`, Python 3.9.6, Swift 6.4.4)

---

## 1. 现有仓库完整目录与依赖清查

### 1.1 仓库目录结构现状

当前仓库处于多阶段原型叠加状态，根目录同时混杂了 **4 套独立 UI 客户端**、**2 套硬件扫描实现**、**独立脚本与批处理文件**：

> **注（v1.0 复核）：** 本节目录树为 2026-12-22 审计当日的仓库快照。`flutter_atropine/`、`ui/`、根目录各 `.py` 入口等已于 v1.0 从仓库移除并统一归档至 `legacy_archive/`；当前实际结构请以根 `README.md` 的「目录结构」章节为准。本报告其余小节作为 Phase 0 审计留痕保留，不再随代码演进更新。

```text
Proj/
├── flutter_atropine/              # [旧前端 1] Flutter Web 客户端（5 个页面 + Provider 状态管理）
│   ├── lib/core/                  # theme.dart, routes.dart
│   ├── lib/models/                # benchmark_result.dart
│   ├── lib/screens/               # hardware / benchmark / history / recommend / settings
│   ├── lib/services/              # hardware_scanner / evaluator / history / ollama_client / recommend
│   └── pubspec.yaml               # Flutter SDK >=3.0.0, provider ^6.1.1, http ^1.2.0
├── ui/
│   ├── app.py                     # [旧前端 2] 早期 Streamlit 原型（642 行）
│   └── gui_app.py                 # [旧前端 3] 优化版 Streamlit 深色界面（700 行）
├── atropine_app.py                # [旧前端 4a] Tkinter 桌面客户端（623 行）
├── main_gui.py                    # [旧前端 4b] 另一套 Tkinter 桌面界面（~900 行）
├── backend.py                     # Flask REST API 服务（383 行，端口 5000）
├── monitor_service.py             # 独立 Flask 轮询监控服务（120 行，端口 5001，未与主后端合并）
├── hardware_scanner.py            # v4 轻量级硬件扫描器（原版仅支持 Windows/Linux NVIDIA）
├── hardware_scanner_legacy.bak/   # 早期面向对象硬件扫描器备份（Windows/Linux）
├── model_manager/
│   ├── ollama_client.py           # Ollama HTTP API 客户端（/api/tags, /api/show）
│   └── model_registry.py          # 本地 SQLite 模型注册表（model_registry.db，未被 backend.py 调用）
├── benchmark/
│   ├── testset_loader.py          # 测试集加载器（内置题库实际为硬编码极简样例）
│   ├── evaluation_runner.py       # Ollama 流式推理执行器与简易资源采样
│   └── scorers/                   # base_scorer / literal_match_scorer / llm_as_judge_scorer
├── recommender/
│   ├── scoring_engine.py          # 本地规则评分引擎（存在单位换算与归一化缺陷，未被 backend.py 调用）
│   └── recommendation.py          # 部署建议生成器（未被 backend.py 调用）
├── config/
│   ├── config_manager.py          # YAML 配置读取与 Schema 校验
│   └── validator.py               # 配置字段验证器
├── data/results/                  # 9 份历史评测 JSON 文件（run_20260901_*.json）
├── cli.py / quickstart.py / main.py / test_phase1.py
├── requirements.txt / backend_requirements.txt / config.yaml
└── *.bat / *.ps1 / start_macos.sh # 启动与诊断脚本
```

### 1.2 依赖项与本机工具链审计

1. **Python 依赖（`requirements.txt` & `backend_requirements.txt`）**：
   - **跨平台核心包**：`flask`、`flask-cors`、`psutil`、`requests`、`PyYAML`、`pandas`、`tqdm`、`pytest`（已在 `.venv` 中验证可用）。
   - **平台耦合包**：`pywin32>=306`、`wmi>=1.5.1`（仅 Windows，macOS 无法安装）、`gpustat>=1.1.1`、`pynvml>=12.0.0`（仅 NVIDIA GPU 有效）。
   - **旧 UI 专属包**：`streamlit`、`plotly`（随新 Vue 3 + ECharts 前端上线后不再作为主界面依赖）。
   - **缺失的 1.0 关键依赖**：`lm-evaluation-harness`（在 `requirements.txt` 中处于注释状态）、`scipy`（统计分析与置信区间计算）、`flask-socketio` 或原生 SSE 推送封装。
   - **版本锁定缺失**：现有 `requirements.txt` 全部使用 `>=` 浮动版本，违反规范第 13.13 条“依赖必须固定版本并记录”。
2. **本机（Mac M4）开发工具链实测状态**：
   - `Swift`：`Apple Swift version 6.4.4`（`/usr/bin/swiftc` 已就绪，可直接编译原生 macOS 硬件采集器）。
   - `Python`：系统 `Python 3.9.6`（注意：不支持 Python 3.10+ 的 `X | Y` 运行时类型联合语法；建议后续兼容 3.9+ 或通过 Homebrew 配置 Python 3.11+）。
   - `Node.js / npm`：**当前系统未安装 `node` / `npm`**（但 `/opt/homebrew/bin/brew` 已安装，Phase 1 初始化 Vue 3 + Vite 前需先通过 Homebrew 或官方安装包配置 Node.js LTS）。
   - `Ollama`：**当前系统未安装 `ollama` CLI / App**（Phase 3/4 联调前需在本机安装 Ollama 并拉取测试模型）。
   - `Flutter`：本机未安装，且规范第 2.1 条已明确彻底废弃 Flutter。

---

## 2. 分模块深度代码审计

> 审计遵循规范第 11 章要求：**“不得假设 README 声明的功能已经正常运行”**。以下结论全部基于源码逐行核查与本机实测。

### 2.1 前端模块审计（Flutter Web / Streamlit / Tkinter）

| 客户端 | 路径 | 审计结论 | 核心问题 |
| :--- | :--- | :--- | :--- |
| **Flutter Web** | `flutter_atropine/` | **必须废弃** | 1. 仅 5 个基础页面（硬件、快速评测、历史、AI 推荐、设置），缺乏仪表盘、排行榜、多模型对比、报告中心；<br>2. `hardware_screen.dart` 通过 `Timer.periodic(2s)` 轮询 `/api/hardware`，无历史时间序列曲线，且硬编码 `"未检测到 NVIDIA GPU"`；<br>3. `recommend_screen.dart` 第 21 行存在空 `_benchmarkData = []` 注释“模拟评测数据”，完全依赖后端调云端 DeepSeek API。 |
| **Streamlit UI** | `ui/gui_app.py`, `ui/app.py` | **必须废弃** | 1. 原代码与 `hardware_scanner.py` 返回的 `dict` 接口不兼容（直接访问 `info.cpu_info` 属性会崩溃）；<br>2. 推荐模块硬编码 `sk-YOUR_API_KEY` 请求云端 DeepSeek；<br>3. 无法满足 Professional AI Benchmarking Workstation 的高信息密度与实时多轴传感器曲线要求。 |
| **Tkinter UI** | `atropine_app.py`, `main_gui.py` | **必须废弃** | 桌面原型遗留代码，无图表交互能力，与 H5 工作台架构冲突。 |

### 2.2 Flask API 后端审计（`backend.py` & `monitor_service.py`）

1. **网络与安全问题（违反规范 §10.2）**：
   - `backend.py` 第 379 行使用 `app.run(host='0.0.0.0', port=5000)`，`CORS(app)` 全放开，将本地接口暴露在局域网/公网网卡上；1.0 必须默认绑定 `127.0.0.1`。
2. **职责割裂与阻塞执行**：
   - `POST /api/benchmark/run` 在单个 HTTP 请求线程内**同步阻塞执行**全部题目的推理（最长可达数十分钟），一旦前端刷新或切换页面即丢失进度上下文，不支持后台队列、暂停、取消或 SSE 实时进度流（违反规范 §8.7）。
   - `monitor_service.py` 另起端口 `5001` 运行后台线程，与 `backend.py` 完全脱节，且调用了原版 `hardware_scanner.py` 中不存在的 `get_hardware_info()`。
3. **云端 API 强依赖（违反规范 §1.2 第 7 条）**：
   - `POST /api/recommend`（第 270–361 行）完全绕过本地 `recommender/` 目录，直接向 `https://api.deepseek.com/v1/chat/completions` 发送请求。未配置 `DEEPSEEK_API_KEY` 时直接报错返回 500。
4. **模型接口信息残缺**：
   - `GET /api/models` 仅返回模型名称字符串数组 `[m.name for m in models]`，丢弃了文件大小、参数规模、量化格式、Modelfile、上下文长度与运行状态。

### 2.3 硬件扫描模块审计（`hardware_scanner.py`）

1. **传感器深度严重不足（违反规范 §3.1–3.4）**：
   - 原版仅面向 Windows/Linux NVIDIA 显卡采集单点快照（名称、总显存、已用显存、温度、利用率），CPU 仅采集型号、核心数与 `psutil.cpu_freq()`。
   - **无底层传感器能力**：不支持 Apple Silicon 的 SoC 分簇温度、CPU/GPU/ANE 功耗（W）、DC-In / 电池电压与电流、P-Core / E-Core / GPU 实时频率驻留、Thermal Pressure、风扇状态区分。
2. **错误处理违反数据真实性原则（违反规范 §3.4）**：
   - 读取失败或不支持时，原代码直接填 `temperature_c: 0.0`、`gpu_load_percent: 0.0`、`total_memory_mb: 0`，把 `unavailable` 伪装成数值 `0`。
3. **macOS 统一内存语义问题（违反规范 §3.2）**：
   - Apple M4 为 24GB 统一内存架构，不能简单把总内存或固定比例（如 75%）显示为“独立显存 VRAM”，必须拆分为 Unified Memory Total / Used / Available / Compressed / Swap / Ollama Process Memory。

### 2.4 模型管理模块审计（`model_manager/`）

1. **可复用部分**：
   - `ollama_client.py` 对 `/api/tags` 与 `/api/show` 的基础 HTTP 封装、超时控制、模型名称正则提取（参数量与量化标签启发式识别）结构较清晰。
2. **缺陷与待重构点**：
   - 未接入 `/api/ps`（无法查看当前已加载到内存/显存的模型、实际 VRAM/Unified Memory 占用及上下文状态）。
   - 未提供模型拉取（`/api/pull` 流式进度）、删除（`DELETE /api/delete`）、预热加载与卸载控制。
   - `model_registry.py` 虽然建有 `model_registry.db`，但与主后端和评测结果完全脱节，且 `_format_size` 第 88 行将 `>=1024 MB` 错误格式化为 `MB` 单位（`f"{mb / 1024:.1f} MB"` 应为 `GB`）。

### 2.5 Benchmark 与评分器审计（`benchmark/`）—— **发现严重功能失真**

1. **所谓“内置成熟测试集”实为硬编码玩具题（违反规范 §1.2 第 2 条 & §5.1）**：
   - `benchmark/testset_loader.py` 中 `_load_builtin_ifeval()` 仅硬编码了 **5 道英文造句题**（第 336–362 行）；
   - `_load_builtin_mmlu_pro()` 仅硬编码了 **5 道简答常识题**（如 `"What is the value of π?"`，第 394–426 行），并非官方 MMLU-Pro 的 10 选项多选题格式；
   - `_load_builtin_livebench()` 同样为硬编码样例，无官方数据集版本、哈希校验或许可证检查。
   - `lm-evaluation-harness` 完全未集成。
2. **评分器逻辑存在致命 Bug（直接污染历史成绩）**：
   - 在 `benchmark/scorers/literal_match_scorer.py` 中，`score()` 依次尝试完全匹配 -> **数值匹配** -> 部分匹配 -> 正则 -> 指令遵循检查。
   - 核查现有历史记录 `data/results/run_20260901_212634.json` 发现：第 2 题 `"Explain the concept of neural networks. Your response must end with a question mark."` 被判定为 `score: 1.0`，原因竟是 `"数值匹配"`！
   - 第 1 题要求单词 `"AI"` 恰好出现 3 次，但 `_detect_keyword()`（第 228–234 行）根本没有解析题目中的目标词，而是在模型回答中取最短单词进行计数，导致正常回答被误判为 `0.00` 分！
3. **推理性能计量不准确（违反规范 §6.1–6.3）**：
   - `evaluation_runner.py` 第 467 行使用 `tokens_count = len(collected_tokens)` 将 HTTP 流式分片数当作 Token 数，且用总耗时（含首字延迟 TTFT 与网络开销）除以此分片数计算 TPS，未读取 Ollama 响应末尾返回的真实 `prompt_eval_count`、`prompt_eval_duration`、`eval_count`、`eval_duration`、`load_duration`。
   - 无预热轮次（Warm-up），无多次重复测量的中位数/均值/标准差统计，能力评测与标准化性能压测耦合在一起。

### 2.6 推荐与评分算法审计（`recommender/`）

1. **参数量解析存在 1000 倍数量级 Bug**：
   - `recommender/scoring_engine.py` 第 181–194 行 `_parse_parameter_size("8B")` 中：`if unit == 'B': return value / 1000`，把 `8B`（80 亿参数）换算成了 `0.008`，导致 `_estimate_min_vram()` 对 8B Q4 模型估算出的最低显存仅为 **`6 MB`**（正确值应在 5.5–6.5 GB 左右），致使硬件兼容性过滤完全失效！
2. **评分体系不符合 Atropine 1.0 规范（§7.1–7.4）**：
   - 旧版仅有单一 `effect_score`（简单平均）和 `efficiency_score = min(1.0, avg_tps / 50)`，未区分五大能力域的 **MQS (Model Quality Score)** 与四维度的 **LPS (Local Performance Score：首字延迟 25%、生成效率 35%、资源效率 20%、热稳定性 20%)**。
   - 无评分配置版本化、无缺失维度权重重整/部分成绩标记、无置信区间与异常值检测。

### 2.7 数据存储与历史数据审计（`data/` & `*.db`）

1. **缺乏统一关系型存储**：
   - 评测结果仅存为散落的 `data/results/run_*.json`；`config.yaml` 虽写了 `results_format: both`，但代码从未将评测结果写入 SQLite。
2. **既有历史 JSON 数据污染**：
   - 检查 `data/results/` 下全部 9 个 JSON 文件，均基于上述 5 道硬编码样题和存在 Bug 的 `LiteralMatchScorer` 生成，且部分记录（如 `run_20260901_212634.json`）的 `hardware` 字段为空（`"cpu": "", "gpu": "N/A", "total_memory_mb": 0`）。
   - **处置决定**：保留 `data/results/` 原始文件不删除（满足规范第 13.2 条），将其归档标记为 `legacy_unverified`，**严禁纳入 Atropine 1.0 正式排行榜与 MQS/LPS 计算**。

---

## 3. 模块复用、重构与废弃清单

### 3.1 可复用 / 重构演进模块（Reuse & Refactor）

| 原模块路径 | 复用等级 | 1.0 目标位置 | 改造说明 |
| :--- | :--- | :--- | :--- |
| `model_manager/ollama_client.py` | **高（重构扩展）** | `backend/model_manager/ollama_client.py` | 保留 `/api/tags`、`/api/show` 解析基础；补充 `/api/ps`（运行态内存）、`/api/pull`、`/api/delete`、精确计时指标提取（`load_duration`、`prompt_eval_*`、`eval_*`）。 |
| `config/config_manager.py` & `validator.py` | **中（重构扩展）** | `backend/core/config.py` | 保留 YAML 加载与环境变量覆盖机制；升级配置 Schema 以支持传感器采样率、评分权重版本（MQS/LPS/Suitability）与用户数据目录（`~/Library/Application Support/Atropine`）。 |
| `hardware_scanner.py` 中的 `pynvml` / `nvidia-smi` 双通道逻辑 | **中（迁移封装）** | `backend/hardware/adapters/windows.py` & `linux.py` | 保留其解决 Windows WOW64 `Sysnative` 重定向与 `pynvml` 优先读取的实战经验；按 1.0 传感器状态契约（`valid`/`unavailable`）重写输出结构，严禁失败返回 `0`。 |
| `recommender/recommendation.py` 的结构化建议思想 | **低（逻辑重写）** | `backend/recommender/advisor.py` | 保留“兼容性分级 + 量化建议 + 上下文建议”输出维度；彻底修复参数与 KV Cache 内存估算公式，完全本地化生成可解释推荐说明，去除 DeepSeek 云端依赖。 |

### 3.2 必须废弃模块（Deprecate & Archive）

> 根据工作纪律第 2 条，旧文件在过渡期移入 `legacy_archive/`（或保留原位直至新目录切换完成并经用户确认），不在新主流程中引用。

1. **全部旧前端**：`flutter_atropine/`、`ui/app.py`、`ui/gui_app.py`、`atropine_app.py`、`main_gui.py`。
2. **硬编码伪内置题库与旧字面评分器**：`benchmark/testset_loader.py` 中的 `_load_builtin_*` 5 题硬编码实现，以及 `benchmark/scorers/literal_match_scorer.py` 中错误的启发式关键词猜测逻辑（改由 `lm-evaluation-harness` 官方任务与官方 IFEval/MATH 规则验证器接管；自定义测试集仅作为明确标记的扩展功能）。
3. **云端 DeepSeek 推荐接口**：`backend.py` 中直连 `api.deepseek.com` 的 `/api/recommend` 实现。
4. **旧版双进程割裂后端**：根目录扁平的 `backend.py` + `monitor_service.py`（统一整合为模块化 Flask 应用 `backend/app.py`，默认仅监听 `127.0.0.1`）。
