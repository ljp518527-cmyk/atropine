# ATROPINE 1.0 — 本地 AI 模型评测与硬件性能分析工作站

**Atropine 1.0** 是一个面向异构个人计算环境（macOS Apple Silicon 统一内存架构 & Windows NVIDIA 独立显卡架构）的**专业本地 AI 模型效能评测、底层传感器遥测与透明可解释选型推荐平台**。

---

## 核心特性

1. **深入底层的原生硬件传感器采集（严禁将不可用传感器伪造为 `0`）**：
   - **macOS (Apple Silicon M4 / M-Series)**：内置无 `sudo` 的 Swift 6 原生守护采集器 `atropine-macos-collector`，融合 `Mach` (`host_statistics64` / `host_processor_info`)、`IOReport` (GPU 活跃驻留、GPU 能耗瓦数、P/E/GPU DVFS 频率与核心电压)、`IOHID` (16+ 颗 SoC 硅片温度、NAND 温度、电池温度)、`AppleSmartBattery` (USB-C DC-In 电压/电流/整机实时功耗) 与 `libproc` (Ollama 进程真实物理内存足迹)。专项拆分 **Unified Memory / Wired / Compressed / Swap**，无风扇机型（如 MacBook Air M4 `Mac16,12`）风扇转速严格标记为 `unavailable (N/A)`。
   - **Windows (RTX 4060 Laptop + Ryzen 9 7945HX 等)**：基于 `NVIDIA NVML (pynvml)` + WOW64 安全 `Sysnative\nvidia-smi.exe` 双通道与 `LibreHardwareMonitor` WMI 传感器桥接。
2. **成熟公开 Benchmark 体系（零自造玩具题）**：
   - 集成 `lm-evaluation-harness` 官方规则验证器与 HuggingFace 官方数据集自动下载及 **SHA-256 完整性校验**：**IFEval**（541 题 Google 官方 25 类约束校验）、**MMLU-Pro**（10 选项多学科推理）、**MATH-500**（LaTeX `\boxed{}` 等价验证）、**CMMLU**（中文多学科）、**LiveCodeBench**（受限隔离沙箱子进程 `Pass@1`）、**GPQA Diamond**（含门禁许可证合规校验）与 **GSM8K**。
   - 支持 **Quick / Standard / Full** 三种模式，确定性同题集抽样，Quick 成绩强制带非完整标识。
3. **能力评测与标准化推理性能测试解耦**：
   - 独立 10 步推理性能压测流水线（`Native Mode` 与 `Controlled Mode`），测量冷加载时间、剥离预热轮次、多轮重复统计（中位数 / 平均值 / 标准差）并同步关联温度、功耗与持续推理速度衰减率。
4. **版本化透明评分与完全本地化可解释推荐（零云端 AI API 依赖）**：
   - **MQS (Model Quality Score)**：综合知识、高阶推理、指令遵循、编程能力、中文能力 5 大领域加权（缺失领域绝不按 `0` 分折算，未满 5 域严格标记 `Partial`）。
   - **LPS (Local Performance Score)**：首字延迟 (25%)、生成效率 TPS (35%)、资源效率 (20%)、热稳定性 (20%，基于 Thermal Pressure 与持续速度衰减而非瞬时温度)。
   - **Scenario Suitability**：质量优先 (85/15)、均衡使用 (65/35)、速度优先 (40/60)、低资源模式 (40/60 + 内存约束)。
5. **Professional AI Benchmarking Workstation H5 界面**：
   - **Vue 3 + TypeScript + Vite + Element Plus + ECharts + Pinia** 构建 8 大一级工作区（Overview、Hardware Monitor、Models、Benchmark Lab、Leaderboard、Model Comparison、Reports [HTML/PDF 导出]、Settings），支持深色/浅色双主题与物理隔离的 **Demo Mode**。

---

## 快速启动

### macOS (Apple Silicon M4 / M1–M4, macOS 14+)

```bash
# 1. 一键安装依赖、编译 Swift 原生采集器并构建 Vue 3 前端
./install_macos.sh

# 2. 启动工作站（也可在 Finder 中直接双击 start_macos.command）
./start_macos.command
```

### Windows (Windows 10/11 x64 + NVIDIA GPU)

```powershell
# 1. PowerShell 安装依赖并构建前端
.\install_windows.ps1

# 2. 双击或命令行启动
.\start_windows.bat
```

启动后浏览器自动打开 **`http://127.0.0.1:5178`**（出于安全设计，后端默认仅绑定本地回环地址 `127.0.0.1`，不向局域网或公网暴露传感器与模型接口）。

---

## 目录结构

```text
Proj/
├── frontend/                  # Vue 3 + TypeScript + Vite + ECharts 前端工作站源码
├── backend/                   # Python + Flask 模块化后端
│   ├── api/                   # /api/v1/* REST & SSE 实时流接口
│   ├── core/                  # 配置、统一响应信封、SSE Broker、后台任务队列
│   ├── hardware/              # 硬件扫描、5s 批量写库监控器及 macOS/Windows 适配器
│   ├── native_collectors/     # Swift 6 macOS 原生采集器 & Windows LHM 采集脚本
│   ├── model_manager/         # Ollama 本地模型发现、运行态控制与理论/实测兼容性分析
│   ├── benchmark/             # 官方测试集下载/SHA256 校验、lm-eval 规则验证与隔离沙箱
│   ├── evaluation/            # 独立 10 步标准化推理性能压测引擎
│   ├── scoring/               # 版本化 MQS / LPS / Scenario Suitability 评分与报告生成
│   ├── recommender/           # 本地可解释部署建议引擎
│   ├── storage/               # SQLite WAL 12 张核心表与版本迁移脚本
│   └── tests/                 # 全阶段 Pytest 自动化测试套件
├── config/                    # 默认系统配置与 scoring_v1.yaml 版本化权重基准
├── scripts/                   # 跨平台安装、启动与多模型实测算法验证脚本
├── requirements/              # 精确锁定版本的跨平台 Python 依赖清单
├── docs/                      # 完整审计、架构、硬件报告、评分验证、手册与测试报告
└── legacy_archive/            # Phase 0 审计封存的早期原型代码
```

---

## 历史归档（`legacy_archive/`）

`legacy_archive/` 封存的是 **Atropine v0.4.0 及更早原型**的完整代码与文档，仅供追溯与审计对照，**不是当前实现，也不随主流程维护**。

- **旧技术栈**：Flutter Web 前端（`flutter_atropine/`）+ Flask 单文件后端（`backend.py`）+ Streamlit 原型（`ui/`）+ Tkinter 桌面端（`atropine_app.py` / `main_gui.py`），当时有 4 套割裂 UI 并存。
- **已废弃的设计**：云端 DeepSeek API 强依赖、5 题硬编码伪内置题库、参数量 `/1000` 显存估算缺陷、`0.0.0.0` 对外监听。
- **仍有参考价值的部分**：Windows WOW64 `Sysnative` 通道与 `pynvml` 双通道 GPU 采集方案、前后端 `{success, data}` 嵌套契约、`gpu_diag.bat` 诊断脚本——这些思路已在新版 `backend/hardware/` 中以更严谨的方式重写。
- **当前实现入口**：`backend/`（Python + Flask）+ `frontend/`（Vue 3 + TypeScript + Vite），请以本文档上方的「快速启动」与「目录结构」为准。

原 v0.4.0 的完整旧版 README（含逐条排障记录，约 500 行）已合并为本节摘要，全文可在本地用 `git log -- legacy_archive/README.md` 取回。

---

## 文档导航

- [用户手册与演示指南](docs/USER_MANUAL.md)
- [开发指南与 `/api/v1` API 契约文档](docs/DEVELOPER_AND_API_GUIDE.md)
- [评测方法学与 MQS/LPS 评分算法说明](docs/METHODOLOGY_AND_SCORING.md)
- [macOS M4 原生硬件监控与实测传感器报告](docs/HARDWARE_MONITORING.md)
- [跨平台硬件兼容性报告 (Mac M4 & Windows RTX 4060)](docs/HARDWARE_COMPATIBILITY_REPORT.md)
- [本机 4 模型实测评分算法验证报告](docs/SCORING_VALIDATION_REPORT.md)
- [自动化与端到端测试验收报告](docs/TEST_REPORT.md)
