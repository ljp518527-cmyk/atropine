# Atropine 1.0 — 关键架构与技术决策记录 (`DECISIONS.md`)

---

## ADR-001：废弃旧版 4 套原型 UI，统一采用 Vue 3 + TypeScript + Vite + Element Plus + ECharts
- **决策**：前端采用 Vue 3 + TS + Vite 单页工作站架构，生产构建由 Flask 在 `127.0.0.1:5178` 统一托管；旧原型全部非破坏性移入 `legacy_archive/`。

## ADR-002：macOS M4 采用无 `sudo` 的 Swift 6 原生守护采集器
- **决策**：通过 Swift 编译原生二进制 `atropine-macos-collector`，融合 `Mach`、`IOReport`、`IOHID`、`AppleSMC`、`AppleSmartBattery` 与 `libproc`，经本地标准输出 JSON-Lines 管道向后端持续供数，无需管理员密码即可获得秒级温度、电压、电流、频率与功耗。

## ADR-003：统一内存拆分与无风扇被动散热机型规范
- **决策**：Apple Silicon 24GB 统一内存单独拆分为 Total / Used / Available / Wired / Compressed / Swap / Ollama Process Footprint / Metal Max Working Set；`Mac16,12` 无风扇机型风扇传感器严格输出 `status: "unavailable", value: null`。

## ADR-004：本地 Ollama 请求显式绕过系统环境变量代理（`session.trust_env = False`）
- **背景**：在开启企业/系统代理或网络沙箱环境时，`HTTP_PROXY` 会劫持发往 `127.0.0.1:11434` 的本地 HTTP 请求导致 `403` 连接失败。
- **决策**：对目标主机为 `127.0.0.1 / localhost / ::1` 的 `requests.Session` 统一设置 `trust_env = False`，确保本地模型发现与推理通信零干扰。

## ADR-005：区分 GGUF 架构最大上下文与 Ollama 运行时默认上下文
- **背景**：实测发现部分现代模型（如 `mimo-v2.6:9b`、`bonsai-2:4b`）在 GGUF 元数据中声明高达 `262,144` (256K) 的训练上限上下文；若默认按 256K 估算 KV Cache 会得出 `>31 GB` 虚高内存需求，与 Ollama 默认 `4,096` 运行行为不符。
- **决策**：同时记录 `context_length_default`（运行时默认 `4096` 或 Modelfile `num_ctx`）与 `context_length_max`（架构最大上下文），并提供前端上下文滑块供用户交互模拟长上下文 KV Cache 增长。

## ADR-006：JSONL 数据集与产物读取禁用 `str.splitlines()`，强制使用文件行迭代（`\n` 分割）
- **背景**：在 `TIGER-Lab/MMLU-Pro` 实测中发现部分科学/数学题目文本内部包含 Unicode 行分隔符（`\u2028` / `\x0c`），Python `str.splitlines()` 会将其误切分为多行导致 `JSONDecodeError: Unterminated string`。
- **决策**：所有 JSONL 数据集与评测产物的读取统一采用 `with open(path) as fh: for line in fh:`（仅按标准 `\n` / `\r\n` 换行符切分），彻底消除富文本 Unicode 分隔符截断问题。

## ADR-007：完全本地化版本化评分（`atropine_scoring_v1.0`）与独立 ReportLab PDF 导出
- **决策**：移除全部云端 DeepSeek API 调用；采用版本化 MQS + LPS + Suitability 公式与本地规则顾问生成可追溯推荐，并使用 `ReportLab` 生成原生二进制 `%PDF-` 评测报告。
