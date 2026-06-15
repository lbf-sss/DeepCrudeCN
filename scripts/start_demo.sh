#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/run_logs"
BACKEND_PID_FILE="$LOG_DIR/backend.pid"
FRONTEND_PID_FILE="$LOG_DIR/frontend.pid"

mkdir -p "$LOG_DIR"

PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="${PYTHON_BIN_FALLBACK:-python}"
fi

start_backend() {
  if [[ -f "$BACKEND_PID_FILE" ]] && ps -p "$(cat "$BACKEND_PID_FILE")" >/dev/null 2>&1; then
    echo "backend already running: $(cat "$BACKEND_PID_FILE")"
  else
    nohup "$PYTHON_BIN" -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 >"$LOG_DIR/backend.log" 2>&1 &
    echo $! >"$BACKEND_PID_FILE"
    echo "backend started: $(cat "$BACKEND_PID_FILE")"
  fi
}

start_frontend() {
  if [[ -f "$FRONTEND_PID_FILE" ]] && ps -p "$(cat "$FRONTEND_PID_FILE")" >/dev/null 2>&1; then
    echo "frontend already running: $(cat "$FRONTEND_PID_FILE")"
  else
    nohup python -m http.server 8080 --bind 127.0.0.1 --directory "$ROOT_DIR/frontend" >"$LOG_DIR/frontend.log" 2>&1 &
    echo $! >"$FRONTEND_PID_FILE"
    echo "frontend started: $(cat "$FRONTEND_PID_FILE")"
  fi
}

start_backend
start_frontend

echo "frontend: http://127.0.0.1:8080"
echo "backend : http://127.0.0.1:8000"
echo "docs    : http://127.0.0.1:8000/docs"
