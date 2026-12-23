# 🚀 Atropine Flutter 客户端部署指南

Atropine 采用「Flutter Web 前端 + Python Flask 后端」架构。
浏览器受 CORS 限制无法直连 Ollama(:11434)，因此所有请求经由后端代理(:5000)。

## 架构

```
Flutter Web (Chrome)  ──HTTP──▶  Flask 后端 (:5000)  ──►  Ollama (:11434)
                                    │                       硬件扫描
```

---

## ✅ 一键启动（推荐）

项目根目录双击 **`start_all.bat`**，自动完成：
1. 检查/启动 Ollama
2. 启动 Python 后端
3. 启动 Flutter Web

---

## 🛠 手动启动（三步）

### 第 1 步：启动后端（必需）

```powershell
cd C:\Users\12259.DESKTOP-OE8OOTC\AppData\Local\Claude-3p\local-agent-mode-sessions\d120e72b\00000000\fe4125ce\outputs

# 首次需要安装依赖
pip install flask flask-cors --break-system-packages

# 启动后端
python backend.py
```

看到 `服务器已启动! 访问地址：http://localhost:5000` 即成功。

验证：浏览器打开 http://localhost:5000/api/health
应返回 `{"status":"ok","ollama_connected":true,...}`

### 第 2 步：确认 Ollama 运行

```powershell
ollama serve
```

验证：`ollama list` 能看到至少一个模型。

### 第 3 步：启动 Flutter Web

```powershell
cd ...\outputs\flutter_atropine
flutter pub get
flutter run -d chrome
```

---

## 🔧 常见问题

| 现象 | 原因 | 解决 |
|------|------|------|
| 显示"Ollama 未连接" | 后端未启动 / Ollama 未启动 | 检查两步服务；抽屉点"重试连接" |
| 硬件页显示模拟数据 | 后端不可达 | 启动后端后点刷新 |
| 评测无反应 | 后端没起，或模型名无 | 看后端窗口日志 |
| 智能推荐报错 | 网络不通 / API Key 失效 | 设置环境变量 `DEEPSEEK_API_KEY` |

---

## 📁 目录结构

```
outputs/
├── backend.py              # Flask 后端（API 服务）
├── start_all.bat           # 一键启动
├── hardware_scanner/       # 硬件扫描模块
├── model_manager/          # Ollama 模型管理
├── benchmark/              # 评测引擎
├── data/results/           # 评测结果 JSON
└── flutter_atropine/       # Flutter 客户端
```

---

*Atropine v0.4.1 - 2026-09-01*
