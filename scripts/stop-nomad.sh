#!/usr/bin/env bash
set -euo pipefail

STATE_DIR="$HOME/.local/share/resilience-nomad"
PID_FILE="$STATE_DIR/nomad.pid"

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
  fi
  rm -f "$PID_FILE"
fi
echo "Nomad lab stopped"
