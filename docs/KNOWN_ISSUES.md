# Atropine 1.0 — 已知问题、已修复项与平台边界说明 (`KNOWN_ISSUES.md`)

**最后更新时间：** 2026-12-22（Phase 9 交付核查）

---

## 1. 开发期发现并已彻底解决的问题（Resolved）

| ID | 原问题 | 解决状态与验证 |
| :--- | :--- | :--- |
| `ENV-001/002/003` | 初始默认 PATH 未包含 `~/.local/bin` 与 `/usr/local/bin` 导致未检出 Node.js、uv、Python 3.11+ 与 Ollama。 | **已解决**：在所有安装与启动脚本中规范化合并标准路径，确认本机 `Node v22.22.2`、`Python 3.11.15`、`Ollama v0.40.15`（含 5 个本地模型）完整就绪。 |
| `LEG-001 ~ 006` | 旧仓库 5 题伪题库、评分器误判、`8B -> 0.008` 显存估算错误、云端 DeepSeek 强依赖、`0.0.0.0` 暴露监听、HTTP 分片误计为 Token 数。 | **已全部根治并由自动化测试覆盖**（`test_phase1` ~ `test_phase9`）。 |
| `BUG-JSONL-01` | `MMLU-Pro` 题目内含 Unicode 控制字符被 `splitlines()` 截断引发 JSON 解析失败。 | **已修复**：改用标准文件流逐行读取（ADR-006），4 模型实测 100% 通过。 |
| `BUG-CTX-01` | GGUF `262144` 最大上下文被直接当作默认运行上下文导致 9B 模型默认被误判为不兼容。 | **已修复**：拆分 `context_length_default` 与 `context_length_max`（ADR-005）。 |

---

## 2. 外部平台权限与合规约束说明（By Design / Documented Boundaries）

| ID | 类别 | 现象说明 | 系统当前合规处理方式 |
| :--- | :--- | :--- | :--- |
| `PLAT-M4-CPU-PWR` | macOS 27.4 权限边界 | 在 Apple M4 + macOS 27.4 普通用户态（无 `sudo`）下，`IOReport` 公开了 `GPU Energy`（可算 GPU 瓦数），但将 `CPU Energy` 通道置零屏蔽；同时 `AppleSmartBattery` 公开了精确的整机总功耗 `SystemLoad (W)`。 | 系统如实输出有效 `system_total_power` 与 `gpu_package_power`，并将 `cpu_package_power` 标记为 `status: "permission_denied", value: null`，绝不伪造 `0 W`。 |
| `HF-GPQA-GATED` | 数据集许可证门禁 | HuggingFace 官方 `Idavidrein/gpqa` (`GPQA Diamond`) 设有防污染协议门禁，匿名请求禁止下载。 | 严格遵守规范 §5.5 许可证检查：未配置已授权 `HF_TOKEN` 时抛出清晰的 `403 LICENSE_GATED` 指引，不绕过门禁或违规分发受限数据。 |
| `WIN-LHM-ADMIN` | Windows 驱动权限 | Windows 下 NVIDIA GPU 全部传感器可通过 `pynvml` 普通权限读取，但 AMD Ryzen CPU 封装温度/功耗需 `LibreHardwareMonitor` 内核驱动在管理员权限下开启 WMI。 | 未开启 LibreHardwareMonitor 时，Windows 适配器将 CPU 物理温度/功耗置为 `unavailable (null)` 并提示开启方法，不影响 GPU 监控与模型评测主流程。 |
