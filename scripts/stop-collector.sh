#!/usr/bin/env bash
set -euo pipefail

PID_FILE="$HOME/.local/share/resilience-collector/collector.pid"
if [[ -f "$PID_FILE" ]]; then
  pid="$(cat "$PID_FILE")"
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid"
    for _ in $(seq 1 20); do
      if ! kill -0 "$pid" 2>/dev/null; then
        break
      fi
      sleep 0.5
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill -KILL "$pid" || true
    fi
  fi
  rm -f "$PID_FILE"
fi
echo "Telemetry collector stopped"
