# Atropine 1.0 — 用户手册与标准演示流程 (`USER_MANUAL.md`)

---

## 1. 环境要求与启动说明

### 1.1 前置条件
- **本地模型推理服务**：已安装 [Ollama](https://ollama.com) 并至少下载 1 个本地模型（例如 `ollama pull qwen3:1.7b`）。即便 Ollama 未运行，Atropine 的硬件监控、历史排行榜、对比矩阵、报告中心与 Demo Mode 仍可正常浏览。
- **用户数据存储位置**：
  - macOS：`~/Library/Application Support/Atropine/`（含 `db/atropine.db`、`datasets/`、`artifacts/`、`reports/`）
  - Windows：`%LOCALAPPDATA%\Atropine\`

### 1.2 启动方式
- **macOS**：在项目根目录双击 `start_macos.command`（或在终端执行 `./start_macos.command`），系统自动拉起 Flask 服务与 Swift 原生采集守护进程，并打开浏览器访问 `http://127.0.0.1:5178`。
- **Windows**：双击 `start_windows.bat`（如需采集 AMD CPU 封装温度与功耗，建议先以管理员权限运行 LibreHardwareMonitor 开启 WMI 服务）。

---

## 2. 八大工作台功能使用指南

1. **`Overview`（数据驾驶舱）**：
   - 一屏查看当前处理器、GPU 加速环境、统一内存/系统内存、SoC 温度、整机功耗、已发现本地模型数及已完成评测数。
   - 中部左侧为 SSE 1Hz 实时硬件双图（利用率 `%` 图与独立的功耗 `W` + 温度 `°C` 双轴图）；中部右侧为已测模型的 `MQS × LPS` 质量-效率象限散点图。
2. **`Hardware Monitor`（专业硬件监控工作台）**：
   - 包含 `Overview`、`CPU & Clusters`、`GPU & Metal`、`Unified / System Memory`、`Sensors`、`Historical Charts` 六个子视图。
   - 在 **Unified Memory** 标签下，可清晰查看 Apple Silicon 统一内存的 Active、Wired、Compressed、Available、Swap 与 Ollama 进程实际物理内存足迹。
   - 在 **Sensors** 标签下可按名称或类别搜索全部底层探针；无硬件支持的指标（如无风扇 MacBook Air 的风扇转速）显示为 `N/A (unavailable)`。
   - 右上角支持选择时间窗口（`1m / 5m / 15m / 1h`）、**绑定具体评测任务 ID 回放当时的温度/功耗曲线**，并一键导出 `CSV` 或 `JSON`。
3. **`Models`（本地模型目录）**：
   - 自动同步本机 Ollama 模型，区分本地 GGUF 模型与远程云端代理标签（如 `:*-cloud`）。
   - 点击模型名打开右侧详情抽屉，可切换不同上下文长度（`2,048` 至 `131,072`）实时模拟 **理论内存需求（权重 + KV Cache + 运行缓冲）** 并与 **本机历史实测峰值** 对照。
   - 支持一键 Load / Unload 模型驻留内存；删除模型需手动输入完整模型名称进行二次确认。
4. **`Benchmark Lab`（实验工作台）**：
   - **Capability Benchmark**：按 6 步向导勾选 1~N 个模型、勾选成熟测试集（IFEval / MMLU-Pro / MATH-500 / CMMLU / LiveCodeBench 等）、选择 `Quick / Standard / Full` 模式、核对带 `[Estimated]` 标记的耗时预估后启动。运行期间支持 `Pause`、`Resume`、`Cancel`，切换任意其他页面不会中断评测；完成后可点击 `Raw Trace` 逐题审查原始 Prompt、回答与判分依据。
   - **Inference Performance Test**：执行独立 10 步压测（支持 `Controlled` 受控同负载模式与 `Native` 模式），输出冷加载时间、TTFT 与 Output TPS 的中位数/均值/标准差及持续推理热衰减率。
   - **Dataset Registry**：一键从 HuggingFace 下载官方数据集并校验 SHA-256 哈希，或导入自定义 JSON 测试集。
5. **`Leaderboard`（多维排行榜）**：
   - 切换四大场景（均衡 65/35、质量优先 85/15、速度优先 40/60、低资源模式），支持按任意能力域或速度列排序、点击任意分数弹窗追溯评分公式版本与子项权重、导出 CSV，或勾选 2–4 个模型直达对比页。
6. **`Model Comparison`（多模型对比）**：
   - 并排对比 2–4 个模型的五维能力雷达图、Suitability/MQS/LPS 柱状图、多轮持续推理速度稳定性折线图及技术参数矩阵。
7. **`Reports`（评测报告与导出）**：
   - 查看每次正式实验自动生成的完整报告（含数据完整性校验与评测局限性声明），右上角一键导出独立 **HTML** 或排版 **PDF**。
8. **`Settings`（工作站设置与版本化评分治理）**：
   - 调整传感器采样间隔、发布新版本的自定义 MQS/LPS 权重配置并重算榜单（保留 `v1.0.0` 原始基准不被覆盖）、切换顶栏右侧的深色/浅色主题，或开启物理隔离的 **Demo Mode**。

---

## 3. 现场答辩与标准演示流程（建议 5–8 分钟）

1. **第一步：硬件真实性与底层传感器演示（1.5 分钟）**
   - 打开 `Overview` 与 `Hardware Monitor`，展示本机 `Apple M4 (Mac16,12)` 实时 1Hz 跳动的 SoC 硅片温度、P/E 核心频率、USB-C 输入电压/电流/整机瓦数、24GB 统一内存压缩分项，以及无风扇机型 `cooling_fan_0_rpm = N/A (unavailable)` 的严谨设计。
2. **第二步：本地模型发现与上下文兼容性模拟（1 分钟）**
   - 进入 `Models`，点开一个 9B 模型（如 `mimo-v2.6:9b` 或 `nemotron-3.5-bolt:e4b`），将上下文窗口从 `4,096` 切换到 `131,072`，现场演示 KV Cache 膨胀如何使兼容性从 `OPTIMAL` 变为 `TIGHT / INCOMPATIBLE`，以及理论估算与本机实测峰值的对照。
3. **第三步：后台非阻塞评测与逐题追溯（2 分钟）**
   - 进入 `Benchmark Lab`，选择 `qwen3:1.7b` 与 `IFEval`（Quick 模式），启动评测后故意切换到 `Hardware Monitor` 观察 GPU 利用率与整机功耗跃升，再切回 `Benchmark Lab` 证明后台任务丝毫无损并查看 `Raw Trace` 逐题判分。
4. **第四步：多场景排行榜切换、多模型对比与 PDF 报告导出（2 分钟）**
   - 进入 `Leaderboard`，切换“均衡使用”与“速度优先”场景观察模型排名与透明公式归因；勾选 4 个已测模型进入 `Model Comparison` 展示雷达图与多轮稳定性曲线；最后在 `Reports` 一键导出 PDF 实验报告。
