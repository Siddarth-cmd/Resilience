#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE_DIR="$HOME/.local/share/resilience-collector"
PID_FILE="$STATE_DIR/collector.pid"
LOG_FILE="$STATE_DIR/collector.log"

mkdir -p "$STATE_DIR"
chmod 755 "$STATE_DIR"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Telemetry collector already running (PID $(cat "$PID_FILE"))"
  exit 0
fi

python3 "$ROOT_DIR/infra/collector/collector.py" --once
nohup setsid python3 "$ROOT_DIR/infra/collector/collector.py" >"$LOG_FILE" 2>&1 </dev/null &
echo $! > "$PID_FILE"
echo "Telemetry collector started (PID $(cat "$PID_FILE"))"
