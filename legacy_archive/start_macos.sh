#!/usr/bin/env bash
# Atropine 阿托品 - macOS 27.4+ 一键启动脚本

set -e
cd "$(dirname "$0")"

echo "============================================"
echo "   Atropine 阿托品 (macOS Demo Launcher)"
echo "============================================"

if [ ! -d ".venv" ]; then
    echo "[错误] 未找到 .venv 虚拟环境，请先运行:"
    echo "  python3 -m venv .venv && .venv/bin/pip install flask flask-cors psutil requests PyYAML streamlit plotly pandas tqdm"
    exit 1
fi

# 检查 Ollama 状态（不阻塞启动）
if command -v ollama >/dev/null 2>&1; then
    if ! lsof -i :11434 >/dev/null 2>&1; then
        echo "[提示] 检测到 Ollama 已安装但未运行，正在后台启动 ollama serve..."
        nohup ollama serve >/tmp/atropine_ollama.log 2>&1 &
        sleep 2
    else
        echo "[OK] Ollama 服务运行中 (port 11434)"
    fi
else
    echo "[提示] 本机未检测到 ollama 命令（硬件检测、历史记录与推荐展示仍可正常演示；如需实时模型推理请安装 Ollama）"
fi

# 启动 Flask 后端 (port 5000)
echo "[1/2] 启动 Flask API 后端 (http://localhost:5000)..."
.venv/bin/python3 backend.py >/tmp/atropine_backend.log 2>&1 &
BACKEND_PID=$!

cleanup() {
    echo ""
    echo "正在停止后台服务..."
    kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 2

# 启动 Streamlit Web UI (port 8501)
echo "[2/2] 启动 Streamlit Web 界面 (http://localhost:8501)..."
echo "按 Ctrl+C 停止服务"
.venv/bin/python3 -m streamlit run ui/gui_app.py --server.headless=true --server.port=8501 --browser.serverAddress=localhost
