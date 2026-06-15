#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/run_logs"

stop_by_pid_file() {
  local name="$1"
  local pid_file="$2"

  if [[ -f "$pid_file" ]]; then
    local pid
    pid="$(cat "$pid_file")"
    if [[ -n "$pid" ]] && ps -p "$pid" >/dev/null 2>&1; then
      kill "$pid"
      echo "$name stopped: $pid"
    else
      echo "$name not running"
    fi
    rm -f "$pid_file"
  else
    echo "$name pid file not found"
  fi
}

stop_by_pid_file "backend" "$LOG_DIR/backend.pid"
stop_by_pid_file "frontend" "$LOG_DIR/frontend.pid"
