#!/usr/bin/env bash
# Atropine 1.0 — macOS Double-Click Launcher (start_macos.command)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$(basename "$SCRIPT_DIR")" == "scripts" ]]; then
  PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
else
  PROJECT_ROOT="$SCRIPT_DIR"
fi
cd "$PROJECT_ROOT"

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

echo "============================================================"
echo "  ATROPINE 1.0 — Local AI Benchmarking Workstation (macOS)"
echo "============================================================"

if [ ! -x ".venv/bin/python" ]; then
  echo "[Setup] Virtual environment not found. Running install_macos.sh first..."
  bash "$PROJECT_ROOT/scripts/install_macos.sh"
fi

if [ ! -f "frontend/dist/index.html" ]; then
  echo "[Build] Frontend bundle missing. Building Vue 3 SPA..."
  (cd frontend && npm run build)
fi

if [ ! -x "backend/native_collectors/macos/bin/atropine-macos-collector" ]; then
  echo "[Build] Compiling Swift native collector..."
  mkdir -p backend/native_collectors/macos/bin
  swiftc -O backend/native_collectors/macos/collector.swift \
    -framework Foundation -framework IOKit -framework Metal \
    -o backend/native_collectors/macos/bin/atropine-macos-collector
fi

# Check local Ollama daemon (non-blocking)
if command -v ollama >/dev/null 2>&1; then
  if ! lsof -iTCP:11434 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "[Ollama] Starting local Ollama daemon on 127.0.0.1:11434..."
    nohup ollama serve >/tmp/atropine_ollama.log 2>&1 &
    sleep 1.5
  else
    echo "[Ollama] Local Ollama service active on port 11434."
  fi
else
  echo "[Notice] ollama CLI not found in PATH; Hardware Monitor & Reports remain available."
fi

PORT="${ATROPINE_PORT:-5178}"
URL="http://127.0.0.1:${PORT}"

# Open default macOS browser shortly after Flask binds 127.0.0.1
(sleep 1.4 && open "$URL" >/dev/null 2>&1 || true) &

echo "[Server] Launching Atropine Workstation strictly on ${URL}"
echo "         Press Ctrl+C to stop."
exec .venv/bin/python -m backend.app
