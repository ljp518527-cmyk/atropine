# Atropine 1.0 — 开发者指南与 `/api/v1` API 接口手册 (`DEVELOPER_AND_API_GUIDE.md`)

---

## 1. 开发模式联调

### 1.1 后端独立启动与自动化测试
```bash
# 运行全量自动化测试套件 (Phase 1 ~ Phase 9)
.venv/bin/pytest -v

# 启动后端 (默认监听 http://127.0.0.1:5178)
.venv/bin/python -m backend.app
```

### 1.2 前端热更新开发
```bash
cd frontend
npm run dev
# 访问 http://127.0.0.1:5173 (Vite 自动将 /api/* 代理至 http://127.0.0.1:5178)
```

### 1.3 数据库迁移规范
- 所有数据库结构变更必须在 `backend/storage/migrations/` 下新增递增编号 SQL 文件（如 `002_add_xxx.sql`）。
- `DatabaseManager.initialize()` 启动时按编号顺序在事务内自动执行未应用的迁移，并记录至 `schema_migrations` 表。

---

## 2. `/api/v1` 统一 REST & SSE 接口参考

所有 JSON 接口统一返回标准信封：
```json
{
  "success": true,
  "request_id": "req_a1b2c3d4e5f6",
  "timestamp": "2026-12-22T15:30:00+08:00",
  "mode": "live",
  "data": {},
  "error": null
}
```

### 2.1 系统与设置 (`/api/v1/system`)
- `GET /api/v1/system/status`：聚合返回软件版本、当前模式（`live`/`demo`）、设备档案、Ollama 在线状态与本地模型数量、原生采集器状态、当前运行任务摘要及激活评分版本。
- `GET /api/v1/system/settings` / `PUT /api/v1/system/settings`：读取或持久化更新用户配置（`user_config.yaml`）。
- `POST /api/v1/system/demo-mode`：请求体 `{"enabled": true|false}`，切换隔离演示模式。

### 2.2 硬件监控 (`/api/v1/hardware` & `/api/v1/stream/hardware`)
- `GET /api/v1/hardware/device`：获取静态硬件拓扑档案。
- `GET /api/v1/hardware/snapshot`：获取最新完整传感器快照、统一内存分项与逐核 CPU 负载。
- `GET /api/v1/hardware/sensors`：支持 `?category=temperature&status=valid&search=soc` 多维过滤。
- `GET /api/v1/hardware/history`：支持 `?range=1m|5m|15m|1h&sensor_ids=a,b&task_run_id=pf_...`，返回时间序列及 `min / avg / max` 统计。
- `GET /api/v1/hardware/export?format=csv|json&range=15m&task_run_id=...`：文件流下载传感器历史记录。
- `GET /api/v1/stream/hardware` (**SSE**)：事件名 `hardware_tick`，实时推送硬件快照。

### 2.3 模型管理 (`/api/v1/models`)
- `GET /api/v1/models`：同步并返回所有 Ollama 模型、`/api/ps` 内存驻留态、兼容性评估与最新得分。
- `GET /api/v1/models/detail?model_id=<name>`：返回单个模型的 Modelfile、兼容性拆解及历史评测/压测记录。
- `POST /api/v1/models/compatibility`：传入 `{"model_id": "...", "context_length": 32768}` 动态计算理论与实测内存需求。
- `POST /api/v1/models/runtime`：传入 `{"model_id": "...", "action": "load"|"unload"}`。
- `POST /api/v1/models/pull`：异步后台拉取模型。
- `POST /api/v1/models/delete`：传入 `{"model_id": "x", "confirm_name": "x"}`，不匹配时强制返回 `400 CONFIRMATION_REQUIRED`。

### 2.4 Benchmark 与标准化推理性能压测
- `GET /api/v1/datasets` / `POST /api/v1/datasets/download` / `POST /api/v1/datasets/import`
- `POST /api/v1/benchmarks/estimate`：运行前预估题量与预计耗时（显式返回 `"is_estimated": true`）。
- `POST /api/v1/benchmarks/runs`：提交后台能力评测任务（`202 Accepted`）。
- `GET /api/v1/benchmarks/runs` / `GET /api/v1/benchmarks/runs/<run_id>`
- `POST /api/v1/benchmarks/runs/<run_id>/<pause|resume|cancel>`
- `POST /api/v1/performance/runs` / `GET /api/v1/performance/runs` / `GET /api/v1/performance/runs/<perf_run_id>`
- `GET /api/v1/stream/tasks` (**SSE**)：事件名 `task_update`，实时推送任务进度、TPS、TTFT 与估算剩余时间。

### 2.5 评分、排行榜、对比与报告
- `GET /api/v1/leaderboard?scenario=balanced&eval_mode=all&sort_by=suitability_score&export=csv`
- `POST /api/v1/comparison`：请求体 `{"model_ids": ["m1", "m2"], "scenario": "balanced"}`（限制 2–4 个模型）。
- `GET /api/v1/scoring/profiles` / `POST /api/v1/scoring/profiles` / `POST /api/v1/scoring/recompute`
- `GET /api/v1/reports` / `GET /api/v1/reports/<report_id>` / `GET /api/v1/reports/<report_id>/export?format=html|pdf`
