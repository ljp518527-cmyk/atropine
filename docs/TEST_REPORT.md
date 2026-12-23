# Atropine 1.0 — 全阶段实测与验收测试报告 (`TEST_REPORT.md`)

**测试日期：** 2026-12-22  
**实测主环境：** Apple M4 (`Mac16,12`, 10-Core CPU [4P+6E], 10-Core Metal GPU, 24.0 GB Unified Memory, macOS `27.4` `arm64`, Python `3.11.15`, Swift `6.4.4`, Node `v22.22.2`, Ollama `v0.40.15`)

---

## 1. 自动化测试套件执行汇总（Pytest + TypeScript Compiler）

| 测试套件 | 测试文件 / 命令 | 覆盖核心验收点 | 结果 |
| :--- | :--- | :--- | :---: |
| **Phase 1 基础架构** | `backend/tests/test_phase1_foundation.py` | SQLite WAL 12 张核心表迁移、默认 `v1.0.0` 评分基准种子、`unavailable` 绝不转 `0` 契约、`/api/v1/system/status` | **PASSED (3/3)** |
| **Phase 2 原生硬件采集** | `backend/tests/test_phase2_hardware.py` | Swift M4 原生采集器真实温度/电压/功率/统一内存读取、无风扇 `Mac16,12` 风扇 `unavailable` 校验、5s 批量写库、任务关联与 CSV 导出 | **PASSED (2/2)** |
| **Phase 3 模型管理** | `backend/tests/test_phase3_models.py` | 参数规模解析（防 `/1000` 回归）、理论 vs 实测内存分离、真实 Ollama 本地模型与云端标签识别、删除二次确认拦截 | **PASSED (2/2)** |
| **Phase 4 标准 Benchmark** | `backend/tests/test_phase4_benchmarks.py` | Google `IFEval` 541 题官方下载与 SHA-256 校验、`lm-eval` 规则验证器、`<think>` 净化、`MATH-500` 公式等价、`LiveCodeBench` 隔离沙箱、`GPQA` 许可证门禁、真实 Ollama 异步评测 | **PASSED (3/3)** |
| **Phase 5 推理性能测试** | `backend/tests/test_phase5_performance.py` | 冷加载计时、预热剥离 (`is_warmup=1`)、多轮重复统计 (Median/Mean/Std)、传感器时间序列同步绑定 | **PASSED (1/1)** |
| **Phase 6 综合评分与报告** | `backend/tests/test_phase6_scoring.py` | 缺失能力域不计 `0` 分与 `Partial` 标记、跨版本冲突拦截、LPS 热稳定性降频区分、四场景 Suitability、HTML 与 `%PDF-` 报告导出 | **PASSED (3/3)** |
| **Phase 7 前端严格编译** | `cd frontend && npm run build` | `vue-tsc -b` 全量 TypeScript 严格类型校验 + Vite 生产打包（8 大工作台视图 + ECharts 多轴组件） | **PASSED (0 Errors)** |
| **Phase 8 Windows 适配** | `backend/tests/test_phase8_windows_adapter.py` | RTX 4060 Laptop 8GB + Ryzen 9 7945HX NVML/LHM 契约、独立显存识别、未暴露传感器 `unavailable (null)` 保护 | **PASSED (1/1)** |
| **Phase 9 全栈端到端验收** | `backend/tests/test_phase9_e2e_acceptance.py` | 全部 8 条前端 SPA 路由托管、真实 4 模型排行榜与 CSV 导出、3 模型并排对比、真实报告 HTML/PDF 导出、Demo Mode 读写物理隔离 | **PASSED (1/1)** |

---

## 2. 第十二章验收清单核对（Acceptance Checklist）

### 功能验收
- [x] Mac M4 正常启动（Flask 托管 Vue 构建产物于 `127.0.0.1:5178`，全部 8 个路由返回 200）。
- [x] Windows 启动脚本与硬件适配器就绪（`install_windows.ps1` / `start_windows.bat` + NVML/LHM 契约测试通过）。
- [x] 硬件信息真实读取（Apple M4 10C CPU、10C GPU、24GB 统一内存、`Mac16,12` 机型）。
- [x] 传感器状态正确（区分 `valid`、`unavailable`、`permission_denied`、`simulated`）。
- [x] 温度曲线正常（16+ 颗 IOHID 硅片温度探针，空闲 `~38°C`，满载评测跃升至 `71–84°C`）。
- [x] 功率曲线正常（空闲 `~8.5 W`，满载 Metal 推理跃升至 `32–36 W`，电压 `20.16 V`）。
- [x] Ollama 正常连接（`v0.40.15`，直连绕过系统代理干扰）。
- [x] 本地模型正常发现（5 个本地模型 + 1 个远程云端标签准确分离）。
- [x] Benchmark 正常运行（实测完成 `IFEval`、`MMLU-Pro`、`MATH-500` 多模型批量运行）。
- [x] 原始成绩正常保存（SQLite `benchmark_results` + `<data_dir>/artifacts/*.jsonl` 逐题记录）。
- [x] MQS 计算正确（5 域加权、缺失域重归一化并标记 `Partial`、Wilson 置信区间）。
- [x] LPS 计算正确（首字延迟、生成速度、内存余量与热稳定性四维归一）。
- [x] 推荐结果可解释（零云端 API，点击任一分数可查看完整公式版本与本地部署建议）。
- [x] 历史记录正常（全部评测任务、性能压测与传感器历史持久化可查）。
- [x] 报告正常导出（独立 HTML 与原生二进制 PDF 均实测通过）。

### 数据与 UI 验收
- [x] 不支持的传感器显示 `N/A`（如 `Mac16,12` 风扇与用户态 `cpu_package_power`）。
- [x] 模拟数据有明确 `DEMO / SIMULATED MODE` 置顶标识且禁止写库。
- [x] 单位、时间戳、原始追溯、可复算性、缺失不计零、跨版本防混淆全部验证通过。
- [x] 全部 8 大核心页面、排序筛选、深色/浅色双主题、加载/空数据/异常状态完整稳定。
