# Atropine 1.0 — 总体系统架构、目录规范、SQLite 存储与统一 API 契约 (`ARCHITECTURE_AND_API.md`)

---

## 1. 总体架构与安全边界

Atropine 1.0 采用 **三层本地工作站架构**：
1. **前端展示层（`frontend/`）**：Vue 3 + TypeScript + Vite + Pinia + Vue Router + Element Plus + Apache ECharts。开发期通过 Vite Proxy 联调；正式运行期编译为静态产物由 Flask 统一托管于 `http://127.0.0.1:<port>`。
2. **核心业务与调度层（`backend/`）**：Python + Flask 模块化应用（App Factory 模式），提供 RESTful API 与 SSE（Server-Sent Events）实时流推送，内置异步任务队列（确保切换前端页面绝不中断评测任务）、`lm-evaluation-harness` 适配引擎、标准化推理性能测试引擎、版本化评分引擎（MQS / LPS / Suitability）与 SQLite 批量持久化服务。
3. **原生硬件采集层（`backend/native_collectors/`）**：
   - **macOS**：Swift 6 原生守护程序 `atropine-macos-collector`（Mach + IOReport + IOHID + AppleSMC + AppleSmartBattery）。
   - **Windows**：基于 LibreHardwareMonitor + NVML (`pynvml`) + Windows Performance Counters 的本地采集器。
   - **安全约束**：所有 HTTP / SSE 服务默认仅绑定 `127.0.0.1`；原生采集器仅通过用户态管道（stdio JSON-Lines）或权限 `0600` 的本地 Unix Domain Socket 通信，绝不暴露公网端口。

---

## 2. 新项目标准目录结构

在不直接暴力删除旧文件的前提下（过渡期旧原型归入 `legacy_archive/`），Atropine 1.0 确立如下标准工程目录：

```text
Proj/
├── frontend/                          # Vue 3 + TypeScript + Vite 前端工程
│   ├── public/
│   ├── src/
│   │   ├── assets/                    # 字体（含等宽数值字体）、SVG 图标与主题样式变量
│   │   ├── styles/                    # tokens.css (深/浅色 Design Tokens), reset.css, layout.css
│   │   ├── layouts/
│   │   │   └── WorkstationLayout.vue  # 左侧固定导航栏 + 顶部状态栏 + 主工作区 + Demo 横幅
│   │   ├── components/
│   │   │   ├── common/                # StatusBadge, MetricCard, SensorStatusTag, EmptyState, ConfirmDialog
│   │   │   ├── charts/                # TimeSeriesChart (多轴 ECharts), RadarProfileChart, DistributionBarChart
│   │   │   └── benchmark/             # TaskProgressDrawer, DatasetSelector, CompatibilityBanner
│   │   ├── views/
│   │   │   ├── overview/              # 1. Overview (数据驾驶舱 Dashboard)
│   │   │   ├── hardware/              # 2. Hardware Monitor (Overview/CPU/GPU/Memory/Sensors/History)
│   │   │   ├── models/                # 3. Models (模型目录 + 模型详情抽屉/子页 + 兼容性估算)
│   │   │   ├── benchmark-lab/         # 4. Benchmark Lab (能力评测 + 标准化推理性能压测工作台)
│   │   │   ├── leaderboard/           # 5. Leaderboard (多维排行榜 + 硬件环境标注 + CSV 导出)
│   │   │   ├── comparison/            # 6. Model Comparison (2-4 模型并排雷达图/柱状图/热稳定性对比)
│   │   │   ├── reports/               # 7. Reports (可追溯评测报告详情 + HTML/PDF 导出)
│   │   │   └── settings/              # 8. Settings (采样率、Ollama 地址、评分权重配置、数据目录、Demo 开关)
│   │   ├── stores/                    # Pinia: systemStore, hardwareStore, modelStore, benchmarkStore, leaderboardStore
│   │   ├── services/                  # Axios API 客户端封装 + EventSource (SSE) 订阅管理器
│   │   ├── router/                    # Vue Router 8 大一级路由与子路由定义
│   │   ├── types/                     # 与后端 1:1 对齐的 TypeScript 接口契约 (api.ts, hardware.ts, scoring.ts)
│   │   ├── App.vue
│   │   └── main.ts
│   ├── index.html
│   ├── package.json                   # 锁定精确依赖版本
│   ├── tsconfig.json
│   └── vite.config.ts
│
├── backend/                           # Python + Flask 模块化后端
│   ├── app.py                         # Flask App Factory, 静态资源托管, 127.0.0.1 绑定入口
│   ├── api/                           # Blueprints (/api/v1/* + /api/v1/stream/*)
│   │   ├── system.py                  # 健康状态、顶部状态栏聚合、Demo Mode 状态与配置
│   │   ├── hardware.py                # 设备信息、实时快照、传感器列表、历史聚合曲线、CSV/JSON 导出
│   │   ├── models.py                  # Ollama 模型发现、详情、运行态(/api/ps)、拉取、二次确认删除、兼容性分析
│   │   ├── benchmarks.py              # 数据集管理、Benchmark 任务创建/暂停/取消、进度流
│   │   ├── performance.py             # 标准化推理性能测试（Native / Controlled 模式）
│   │   ├── leaderboard.py             # 排行榜查询、多模型对比、评分重算与版本追溯
│   │   └── reports.py                 # 报告自动生成与 HTML/PDF 导出
│   ├── core/
│   │   ├── config.py                  # 配置管理与 OS 用户数据目录解析
│   │   ├── task_manager.py            # 后台评测任务执行队列（独立于前端页面生命周期）
│   │   └── sse_broker.py              # 轻量级 SSE 多客户端广播器
│   ├── hardware/
│   │   ├── base.py                    # SensorReading / DeviceSnapshot 数据模型与状态枚举
│   │   ├── scanner.py                 # 静态设备拓扑与能力识别
│   │   ├── monitor.py                 # 环形缓冲区 + 批量写库调度 + 任务 ID 绑定
│   │   └── adapters/
│   │       ├── macos.py               # 对接 Swift atropine-macos-collector 守护进程
│   │       ├── windows.py             # 对接 Windows NVML + LibreHardwareMonitor 采集器
│   │       └── linux.py               # Linux psutil + NVML 兼容适配
│   ├── native_collectors/
│   │   ├── macos/                     # Swift Package / 单文件编译工程 (atropine-macos-collector)
│   │   └── windows/                   # Windows 传感器辅助采集工程与接口定义
│   ├── model_manager/                 # Ollama API 客户端与理论/实测内存兼容性分析器
│   ├── benchmark/                     # lm-evaluation-harness 适配器、官方评分器封装、数据集版本/Hash 校验
│   ├── evaluation/                    # 独立标准化推理性能压测器（Warm-up、多轮重复统计、分位数/均值/标准差）
│   ├── scoring/                       # MQS、LPS、Scenario Suitability 版本化计算、置信区间与缺失值处理
│   ├── recommender/                   # 本地可解释推荐与量化/上下文部署建议引擎（零云端依赖）
│   ├── storage/
│   │   ├── database.py                # SQLite 连接池（WAL 模式）、事务与 Schema 迁移器
│   │   ├── repositories/              # 各表数据访问层（含传感器批量写入 BatchWriter）
│   │   └── migrations/                # 001_initial_schema.sql 等版本化迁移脚本
│   └── tests/                         # Pytest 自动化测试（硬件契约、评分算法、缺失值处理、API 契约）
│
├── config/                            # 默认配置模板与评分标准版本定义 (scoring_v1.yaml)
├── datasets/                          # 本地标准测试集元数据清单、许可证声明与 SHA256 校验表
├── scripts/
│   ├── install_macos.sh               # macOS 依赖安装、Swift 采集器编译、前端构建
│   ├── start_macos.command            # macOS 双击启动脚本（启动后端并打开 http://127.0.0.1:5178）
│   ├── install_windows.ps1            # Windows 安装脚本
│   └── start_windows.bat              # Windows 启动脚本
├── docs/                              # 项目审计、架构、硬件调研、UI 规范、进度、决策、问题与测试报告
├── requirements/
│   ├── base.txt                       # 跨平台锁定版本依赖
│   ├── macos.txt                      # macOS 锁定版本依赖
│   └── windows.txt                    # Windows 锁定版本依赖（含 nvidia-ml-py 等）
├── legacy_archive/                    # Phase 1 切换时归档旧版 Flutter/Streamlit/Tkinter 原型（不直接删除）
├── README.md
└── .gitignore
```

---

## 3. SQLite 数据库架构（落实规范第九章）

### 3.1 存储位置与性能策略

- **OS 用户数据目录**（不污染程序安装目录）：
  - macOS：`~/Library/Application Support/Atropine/atropine.db`
  - Windows：`%LOCALAPPDATA%\Atropine\atropine.db`
  - 支持环境变量 `ATROPINE_DATA_DIR` 覆盖（便于自动化测试使用隔离数据库）。
- **并发与高频写入优化**：
  - 启用 `PRAGMA journal_mode=WAL;`、`PRAGMA synchronous=NORMAL;`、`PRAGMA foreign_keys=ON;`。
  - **传感器批量写入（Batching）**：内存环形缓冲区每秒接收 15–30 个传感器读数，后台写入线程每 **5 秒**（或缓冲区满 200 条）开启单次 SQLite 事务批量 `executemany` 写入 `sensor_samples`，绝不逐条同步写库。
  - **数据保留策略**：闲置监控的秒级原始样本默认保留最近 **24 小时**（自动滚动清理并生成分钟级聚合统计）；**关联了 `benchmark_run_id` 或 `performance_run_id` 的实验期传感器样本永久保留**，确保所有评测报告的硬件曲线 100% 可回放。

### 3.2 12 张核心数据表结构设计

1. **`schema_migrations`**：`version INTEGER PRIMARY KEY`, `name TEXT`, `applied_at TEXT`（满足规范 §13.15 数据库迁移要求）。
2. **`devices`**：记录硬件指纹（`device_id TEXT PRIMARY KEY`, `hostname`, `platform`, `os_version`, `arch`, `soc_or_cpu_model`, `cpu_p_cores`, `cpu_e_cores`, `gpu_model`, `gpu_cores`, `memory_arch` [`unified`/`discrete`], `total_memory_bytes`, `vram_bytes`, `cooling_type` [`active`/`passive`], `created_at`）。
3. **`hardware_sensors`**：传感器元数据注册表（`sensor_id TEXT`, `device_id TEXT`, `sensor_name`, `category` [`temperature`/`power`/`voltage`/`current`/`frequency`/`utilization`/`memory`/`fan`/`battery`/`thermal`], `unit`, `sensor_source` [`ioreport`/`iohid`/`apple_smc`/`mach`/`smart_battery`/`nvml`/`lhm`], `PRIMARY KEY (device_id, sensor_id)`）。
4. **`sensor_samples`**：时间序列样本表（`id INTEGER PRIMARY KEY AUTOINCREMENT`, `device_id`, `sensor_id`, `timestamp_ms INTEGER`, `value REAL NULL`, `status TEXT NOT NULL`, `task_run_id TEXT NULL`；建立复合索引 `idx_samples_sensor_time(device_id, sensor_id, timestamp_ms)` 与 `idx_samples_task(task_run_id, sensor_id, timestamp_ms)`）。
5. **`models`**：本地模型档案表（`model_id TEXT PRIMARY KEY`, `name`, `tag`, `digest`, `source`, `family`, `parameter_size`, `parameter_count_est INTEGER`, `quantization`, `format`, `file_size_bytes INTEGER`, `context_length_default INTEGER`, `modelfile_raw TEXT`, `discovered_at`, `is_available INTEGER`）。
6. **`datasets`**：Benchmark 测试集版本与校验表（`dataset_id TEXT PRIMARY KEY`, `name`, `domain` [`knowledge`/`reasoning`/`instruction`/`coding`/`chinese`], `framework` [`lm_eval`/`official_verifier`/`custom`], `version TEXT NOT NULL`, `release_tag TEXT`, `license TEXT`, `sha256 TEXT`, `total_items INTEGER`, `quick_subset_size INTEGER`, `standard_subset_size INTEGER`, `local_path TEXT`, `verified_at TEXT`）。
7. **`benchmark_runs`**：能力评测任务主表（`run_id TEXT PRIMARY KEY`, `device_id`, `model_id`, `model_digest`, `mode` [`quick`/`standard`/`full`], `execution_mode` [`native`/`controlled`], `inference_backend` [`ollama`], `acceleration` [`metal`/`cuda`/`cpu`], `generation_params_json TEXT`, `status` [`queued`/`running`/`paused`/`completed`/`failed`/`cancelled`], `started_at`, `finished_at`, `completion_ratio REAL`, `is_official_comparable INTEGER`, `notes TEXT`）。
8. **`benchmark_results`**：单数据集评测成绩与原始追溯表（`result_id TEXT PRIMARY KEY`, `run_id TEXT REFERENCES benchmark_runs(run_id)`, `dataset_id TEXT`, `dataset_version TEXT`, `metric_name` [`accuracy`/`strict_prompt_acc`/`pass@1`], `raw_score REAL`, `normalized_score REAL`, `ci_lower REAL NULL`, `ci_upper REAL NULL`, `stderr REAL NULL`, `questions_total INTEGER`, `questions_completed INTEGER`, `raw_artifacts_path TEXT`）。
9. **`performance_runs`**：标准化推理性能压测主表（`perf_run_id TEXT PRIMARY KEY`, `device_id`, `model_id`, `model_digest`, `execution_mode` [`native`/`controlled`], `inference_backend`, `acceleration`, `context_length INTEGER`, `prompt_tokens_target INTEGER`, `output_tokens_target INTEGER`, `warmup_iterations INTEGER`, `test_iterations INTEGER`, `status TEXT`, `started_at`, `finished_at`, `ttft_median_ms REAL`, `ttft_mean_ms REAL`, `ttft_std_ms REAL`, `prompt_tps_median REAL`, `output_tps_median REAL`, `output_tps_mean REAL`, `output_tps_std REAL`, `load_time_ms REAL`, `peak_memory_bytes INTEGER`, `avg_memory_bytes INTEGER`, `peak_temp_c REAL NULL`, `avg_temp_c REAL NULL`, `peak_power_w REAL NULL`, `avg_power_w REAL NULL`, `energy_joules REAL NULL`, `thermal_throttle_detected INTEGER`, `tps_degradation_pct REAL`）。
10. **`performance_samples`**：逐轮推理请求明细表（`sample_id INTEGER PRIMARY KEY AUTOINCREMENT`, `perf_run_id TEXT REFERENCES performance_runs(perf_run_id)`, `iteration_index INTEGER`, `is_warmup INTEGER`, `prompt_tokens INTEGER`, `output_tokens INTEGER`, `load_duration_ms REAL`, `ttft_ms REAL`, `prompt_tps REAL`, `output_tps REAL`, `total_duration_ms REAL`, `peak_ollama_memory_bytes INTEGER`, `started_at`, `finished_at`）。
11. **`scoring_profiles`**：版本化评分公式与归一化基准表（`profile_id TEXT PRIMARY KEY`, `version TEXT NOT NULL`, `name TEXT`, `mqs_weights_json TEXT`, `lps_weights_json TEXT`, `scenario_weights_json TEXT`, `normalization_refs_json TEXT`, `created_at TEXT`, `is_active INTEGER`）。
12. **`recommendations` & `reports`**：
    - `recommendations`（`rec_id TEXT PRIMARY KEY`, `device_id`, `scoring_profile_id`, `scenario` [`quality`/`balanced`/`speed`/`low_resource`], `model_id`, `benchmark_run_id NULL`, `perf_run_id NULL`, `mqs_score REAL NULL`, `mqs_is_partial INTEGER`, `lps_score REAL NULL`, `suitability_score REAL NULL`, `confidence_note TEXT`, `explanation_json TEXT`, `deployment_advice_json TEXT`, `created_at TEXT`）；
    - `reports`（`report_id TEXT PRIMARY KEY`, `title TEXT`, `device_id`, `model_id`, `benchmark_run_id NULL`, `perf_run_id NULL`, `scoring_profile_id`, `summary_json TEXT`, `integrity_check_json TEXT`, `limitations_text TEXT`, `html_export_path TEXT NULL`, `pdf_export_path TEXT NULL`, `created_at TEXT`）。

---

## 4. 统一 API 数据契约（`/api/v1`）

### 4.1 通用响应信封（Envelope）

所有 HTTP JSON 接口统一返回如下顶层结构，彻底消除旧版前后端字段不一致问题：

```json
{
  "success": true,
  "request_id": "req_01J...",
  "timestamp": "2026-12-22T09:45:00.123+08:00",
  "mode": "live",
  "data": {},
  "error": null
}
```

- `mode`：`"live"`（真实采集与正式数据库）或 `"demo"`（独立示例数据集，前端全局强制置顶显示 `DEMO / SIMULATED DATA` 标识，且不写入正式评分表）。
- 错误时：`success: false`, `error: { "code": "OLLAMA_UNREACHABLE", "message": "...", "recoverable": true, "remediation": "请运行 ollama serve" }`。

### 4.2 传感器与硬件数据契约

```json
{
  "device": {
    "device_id": "dev_mac16_12_m4_24g",
    "display_name": "MacBook Air (M4, 2025)",
    "model_identifier": "Mac16,12",
    "platform": "macOS",
    "os_version": "27.4",
    "architecture": "arm64",
    "cpu": { "model": "Apple M4", "total_cores": 10, "p_cores": 4, "e_cores": 6 },
    "gpu": { "model": "Apple M4 Integrated GPU", "vendor": "Apple", "acceleration": "Metal", "metal_max_working_set_bytes": 19327352832 },
    "memory_architecture": "unified",
    "unified_memory_total_bytes": 25769803776,
    "cooling_type": "passive"
  },
  "memory_breakdown": {
    "total_bytes": 25769803776,
    "used_bytes": 16106127360,
    "available_bytes": 9663676416,
    "wired_bytes": 2622275584,
    "compressed_bytes": 3447537664,
    "swap_total_bytes": 0,
    "swap_used_bytes": 0,
    "ollama_process_bytes": null
  },
  "sensors": [
    {
      "sensor_id": "soc_package_power",
      "sensor_name": "SoC Total Power",
      "category": "power",
      "sensor_source": "ioreport",
      "value": 8.42,
      "unit": "W",
      "timestamp": "2026-12-22T09:45:00.100+08:00",
      "status": "valid",
      "note": null
    },
    {
      "sensor_id": "cooling_fan_0_rpm",
      "sensor_name": "System Fan 0",
      "category": "fan",
      "sensor_source": "apple_smc",
      "value": null,
      "unit": "RPM",
      "timestamp": "2026-12-22T09:45:00.100+08:00",
      "status": "unavailable",
      "note": "Passive cooling device (Mac16,12 has no active fan)"
    }
  ]
}
```

### 4.3 核心 REST & SSE 端点总表

| 领域 | 方法与路径 | 用途与关键契约说明 |
| :--- | :--- | :--- |
| **系统与状态栏** | `GET /api/v1/system/status` | 返回设备名、平台、Ollama 连接状态、GPU 加速状态、原生采集器存活状态、当前活跃评测任务摘要、是否处于 Demo Mode。 |
| **硬件监控** | `GET /api/v1/hardware/snapshot` | 获取当前最新完整硬件与全部传感器快照。 |
| | `GET /api/v1/hardware/sensors` | 获取全部注册传感器清单（支持 `category`、`source`、`search` 过滤）。 |
| | `GET /api/v1/hardware/history` | 参数 `range=1m|5m|15m|1h|custom`、`sensor_ids=...`、`task_run_id=...`；返回时间序列及各传感器 `min / max / avg`。 |
| | `GET /api/v1/hardware/export` | 导出指定时间段或评测任务关联的传感器 CSV / JSON。 |
| | `GET /api/v1/stream/hardware` (**SSE**) | 按配置频率持续推送实时传感器增量包与核心状态。 |
| **模型管理** | `GET /api/v1/models` | 合并 Ollama `/api/tags`、`/api/ps` 与 SQLite 历史评分摘要（MQS/LPS）。 |
| | `GET /api/v1/models/<model_id>` | 模型详情（Modelfile、量化、参数量、硬件兼容性分析、历史评测与性能记录）。 |
| | `POST /api/v1/models/<model_id>/compatibility` | 输入自定义上下文长度（如 `4096 / 8192 / 32768`），区分**理论估算**（权重 + KV Cache + 运行时开销）与**本机历史实测峰值**。 |
| | `POST /api/v1/models/pull` / `DELETE /api/v1/models/<model_id>` | 拉取模型（SSE 进度）；删除模型要求请求体携带二次确认标志 `confirm_model_name`。 |
| **评测实验室** | `GET /api/v1/datasets` | 列出标准 Benchmark（MMLU-Pro, GPQA Diamond, IFEval, MATH-500, LiveCodeBench, CMMLU 等），含版本、许可、本地就绪状态及 Quick/Standard/Full 题量。 |
| | `POST /api/v1/benchmarks/estimate` | 开始前预估预计耗时（明确标注 `is_estimate: true`）与内存需求告警。 |
| | `POST /api/v1/benchmarks/runs` | 创建后台能力评测任务，返回 `run_id`（切换页面不中断）。 |
| | `POST /api/v1/benchmarks/runs/<run_id>/<action>` | 支持 `pause`、`resume`、`cancel`、`retry_failed`。 |
| | `POST /api/v1/performance/runs` | 创建独立标准化推理性能测试（支持 `native` 与 `controlled` 模式、预热次数与正式重复次数）。 |
| | `GET /api/v1/stream/tasks/<run_id>` (**SSE**) | 实时推送已完成题数、当前 TPS/TTFT、实时温度/功耗与估算剩余时间。 |
| **评分、榜单与报告** | `GET /api/v1/leaderboard` | 返回带硬件环境标签、测试模式（Quick/Standard/Full 显式区分）、评分版本、MQS（5 域分项）、LPS（4 维分项）、场景 Suitability 与置信区间的排行榜；支持 `export=csv`。 |
| | `POST /api/v1/comparison` | 传入 2–4 个 `(model_id, device_id)`，返回对齐的能力雷达数据、性能分位数与热稳定性曲线。 |
| | `GET /api/v1/reports` / `GET /api/v1/reports/<id>` | 查询自动生成的完整评测报告（含原始成绩追溯、评分公式版本、完整性检查与评测限制说明）。 |
| | `GET /api/v1/reports/<id>/export` | 支持 `format=html` 与 `format=pdf` 导出。 |
