# Atropine 1.0 — 项目开发进度与阶段交付总表 (`PROGRESS.md`)

**当前状态：** **Phase 0 – Phase 9 全部完成并通过本机 Apple M4 实测验收**  
**最后更新时间：** 2026-12-22

---

## 全阶段完成记录

- [x] **Phase 0：旧项目代码审计与架构蓝图**
  - 完成旧仓库全部模块审计（识别 4 套割裂旧 UI、5 题伪内置题库与评分 Bug、参数量 `/1000` 显存估算 Bug、云端 DeepSeek 强依赖），旧原型非破坏性归档至 `legacy_archive/`。
  - 完成 Stats / MacMonitor / Netdata 底层采集机制调研及本机 M4 原生接口探测，交付 `docs/PROJECT_AUDIT.md`、`docs/ARCHITECTURE_AND_API.md`、`docs/MACOS_M4_HARDWARE_COLLECTOR.md`、`docs/UI_UX_DESIGN_SPEC.md`。
- [x] **Phase 1：基础架构（Vue 3 + Flask + SQLite 12 表 + `127.0.0.1` 本地闭环）**
  - 建立 `frontend/`（Vue 3 + TS + Vite + Element Plus + ECharts + Pinia + Vue Router）与 `backend/` Flask App Factory，完成 12 张核心 SQLite WAL 数据表与迁移机制。
- [x] **Phase 2：macOS M4 原生硬件采集与实时监控**
  - 编写并 `-O` 编译 Swift 6 原生守护程序 `atropine-macos-collector`，无 `sudo` 实时采集 28+ 项传感器（SoC 硅片温度、P/E/GPU 频率与电压、GPU 活跃度、USB-C 供电电压/电流/整机瓦数、24GB 统一内存压缩分项、Ollama 进程 `phys_footprint`；无风扇 `Mac16,12` 风扇严格返回 `unavailable`）。
  - 实现内存环形缓冲、SSE 1Hz 实时推送、5 秒事务批量写库与实验 `task_run_id` 永久关联，交付 `docs/HARDWARE_MONITORING.md`。
- [x] **Phase 3：本地模型管理与兼容性分析**
  - 连通本机 `Ollama v0.40.15`，自动发现 5 个本地权重模型并识别隔离远程云端代理标签（`gpt-oss:20b-cloud`）。
  - 区分模型架构最大上下文（如 `262,144`）与运行时默认上下文（`4,096`），实现区分“理论估算 vs 本机历史实测”的动态上下文兼容性分析器及二次确认删除保护。
- [x] **Phase 4：标准 Benchmark 体系集成**
  - 集成 `lm-evaluation-harness` 官方规则验证器、HuggingFace 官方数据集下载与 SHA-256 校验（实测下载校验 `IFEval` 541 题、`MMLU-Pro` 12,032 题、`MATH-500` 500 题，支持 `CMMLU`、`LiveCodeBench` 隔离沙箱执行与 `GPQA Diamond` 门禁合规检查）。
  - 实现 `<think>...</think>` 推理块净化、确定性 `Quick / Standard / Full` 抽样与后台可暂停/取消队列。
- [x] **Phase 5：独立标准化推理性能压测**
  - 实现 10 步标准压测协议（`Native` / `Controlled` 双模式），分离冷加载时间、预热轮次、正式多轮中位数/均值/标准差、能耗焦耳积分与持续推理热衰减率。
- [x] **Phase 6：版本化综合评分（MQS / LPS / Suitability）与 4 模型实测算法验证**
  - 完成 `atropine_scoring_v1.0` 引擎（缺失领域不计 0 分、未满 5 域强制标记 `Partial`、跨版本冲突拦截、Wilson 95% 置信区间、热稳定性评估）。
  - 在本机对 `qwen3:1.7b`、`bonsai-2:4b`、`lfm3:latest`、`nemotron-3.5-bolt:e4b` 执行真实多模型评测与统计敏感性验证，交付 `docs/SCORING_VALIDATION_REPORT.md`。
- [x] **Phase 7：Vue 3 工作站 UI 全面贯通**
  - 完成全部 8 大一级视图、多轴独立量纲 ECharts 图表、深色/浅色双主题、HTML/PDF 报告导出及物理隔离 `Demo Mode`，通过严格 `vue-tsc` 编译。
- [x] **Phase 8：Windows（RTX 4060 Laptop + Ryzen 9 7945HX）跨平台适配**
  - 完成 `backend/hardware/adapters/windows.py`（NVML + WOW64 安全 `nvidia-smi` + LibreHardwareMonitor WMI PowerShell 采集器）与契约单元测试。
- [x] **Phase 9：安装/启动脚本、文档体系与全量端到端验收**
  - 交付 `install_macos.sh`、`start_macos.command`、`install_windows.ps1`、`start_windows.bat` 及 `README.md`、用户手册、开发/API 文档、方法学文档、硬件兼容性报告与测试验收报告。
