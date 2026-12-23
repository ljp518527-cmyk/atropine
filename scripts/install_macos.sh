#!/usr/bin/env bash
# Atropine 1.0 — Official macOS Installer (Apple Silicon M1/M2/M3/M4 & Intel)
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
echo "  Atropine 1.0 — macOS Installation & Build Pipeline"
echo "============================================================"

# 1. Python 3.11+ Environment
if command -v uv >/dev/null 2>&1; then
  echo "[1/4] Setting up Python virtual environment via uv..."
  if [ ! -d ".venv" ]; then
    uv venv --python python3.11 .venv || uv venv .venv
  fi
  uv pip install --python .venv/bin/python -r requirements/macos.txt
else
  PY_BIN="$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)"
  echo "[1/4] Setting up Python virtual environment via $PY_BIN..."
  if [ ! -d ".venv" ]; then
    "$PY_BIN" -m venv .venv
  fi
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements/macos.txt
fi

# 2. Swift Native Hardware Collector Compilation
echo "[2/4] Compiling Swift native hardware collector (atropine-macos-collector)..."
mkdir -p backend/native_collectors/macos/bin
swiftc -O backend/native_collectors/macos/collector.swift \
  -framework Foundation -framework IOKit -framework Metal \
  -o backend/native_collectors/macos/bin/atropine-macos-collector
echo "      -> Built backend/native_collectors/macos/bin/atropine-macos-collector"

# 3. Vue 3 + TypeScript + Vite Frontend Production Build
echo "[3/4] Installing and building Vue 3 workstation frontend..."
if ! command -v npm >/dev/null 2>&1; then
  echo "[ERROR] npm / Node.js not found in PATH. Please install Node.js LTS (v18+)."
  exit 1
fi
(cd frontend && npm install && npm run build)

# 4. Permissions check
echo "[4/4] Finalizing launch scripts..."
chmod +x scripts/start_macos.command start_macos.command 2>/dev/null || true

echo ""
echo "✅ Atropine 1.0 installation complete!"
echo "   Double-click start_macos.command or run ./start_macos.command to launch."
