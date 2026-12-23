# 🚀 Atropine - 启动指南 (v0.4.1)

## 架构说明

```
┌─────────────────────────────────────────┐
│          Flutter Web Client              │
│       http://localhost:xxxx/             │
│         (浏览器的界面)                     │
└──────────────┬──────────────────────────┘
               │ HTTP REST API (CORS)
               ▼
┌─────────────────────────────────────────┐
│          Python Backend                  │
│            flask:5000                    │
│         /api/health                      │
│         /api/hardware                    │
│         /api/models                      │
│         /api/benchmark/run               │
│         /api/history                     │
│         /api/recommend                   │
└──────────────┬──────────────────────────┘
               │ Local Python imports
               ▼
┌─────────────────────────────────────────┐
│      Local Hardware & Ollama             │
│    Hardware Scanner + ollama serve       │
└─────────────────────────────────────────┘
```

> ⚠️ **为什么 Flutter 不直接连 Ollama？**
> Flutter Web 运行在浏览器中，浏览器有 CORS 跨域限制，无法直接访问
> `http://localhost:11434`。所以一切请求都经过 Flask 后端代理（:5000）。

---

## ✅ 一键启动（推荐）

双击运行根目录下的 **`start_all.bat`**，会自动完成：

1. 检查 / 启动 **Ollama**（`ollama serve`）
2. 启动 **Python 后端**（`python backend.py`，flask :5000）
3. 进入 `flutter_atropine/` 启动 **Flutter Web**（Chrome）

三个进程会自动打开。请留意三个窗口的日志。

---

## 🛠 手动启动

### 1. Ollama（必需）
```powershell
ollama serve
```
验证：`http://localhost:11434/api/tags` 应返回 JSON。

### 2. Python 后端（必需）
```powershell
cd C:\Users\12259.DESKTOP-OE8OOTC\AppData\Local\Claude-3p\local-agent-mode-sessions\d120e72b\00000000\fe4125ce
pip install flask flask-cors --break-system-packages
python backend.py
```
看到 `服务器已启动! 访问地址：http://localhost:5000` 即成功。

### 3. Flutter Web
```powershell
cd flutter_atropine
flutter pub get
flutter run -d chrome
```

---

## 🔗 API 一览

| 接口 | 方法 | 说明 | 状态 |
|------|------|------|------|
| `/api/health` | GET | 后端健康 + Ollama 连通性 | ✅ 真实 |
| `/api/hardware` | GET | 真实硬件扫描 | ✅ 真实 |
| `/api/models` | GET | Ollama 模型列表 | ✅ 真实 |
| `/api/benchmark/run` | POST | **真实评测引擎**（IFEval/MMLU） | ✅ 真实 |
| `/api/history` | GET | 历史评测记录 | ✅ 真实 |
| `/api/recommend` | POST | **DeepSeek AI 推荐** | ✅ 真实 |

---

## 🔧 常见问题

### Q1: 界面显示 "Ollama 未连接"？
请按顺序检查：
1. Ollama 是否运行：`curl http://localhost:11434/api/tags`
2. 后端是否运行：`curl http://localhost:5000/api/health`
   - 返回 `"ollama_connected": true` → 后端正常且 Ollama 可达
3. 左侧抽屉 → 点击状态卡片的 **⟳ 重试连接** 按钮

### Q2: 为什么 quickstart.py 能连 Ollama，Flutter 不行？
- `quickstart.py` 直接用 Python 连 `localhost:11434`，不经过浏览器。
- Flutter Web 在浏览器里，受 CORS 限制，**必须**经过后端 `:5000`。
- 若只启动 Flutter 而没启动后端，就会"连不上"。请使用 `start_all.bat`。

### Q3: 评测很久没反应？
真实评测需要逐题调用 Ollama 推理，5 题 IFEval 约需 1-3 分钟。
后端窗口会打印实时进度。超时上限 10 分钟。

### Q4: 智能推荐报错？
- 检查网络（DeepSeek 需联网）
- 如需更换 API Key：设置环境变量 `DEEPSEEK_API_KEY`

---

## 🎯 功能清单

| 功能 | 说明 | 状态 |
|------|------|------|
| 自动连接 | 启动即连后端/Ollama，失败自动重试 3 次 | ✅ |
| 重试连接 | 抽屉状态卡 ⟳ 按钮手动重连 | ✅ |
| 硬件信息 | 真实扫描 CPU/内存/GPU/OS | ✅ |
| 快速评测 | 真实评测，含进度条与结果弹窗 | ✅ |
| 历史记录 | 读取 data/results 真实 JSON | ✅ |
| 智能推荐 | DeepSeek 生成部署建议 | ✅ |
| 一键启动 | start_all.bat | ✅ |

---

*Atropine Full Stack v0.4.1 - 2026-09-01*
