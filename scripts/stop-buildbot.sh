#!/usr/bin/env bash
set -euo pipefail

VENV_BIN="$HOME/.local/share/resilience-buildbot/venv/bin"
STATE_DIR="$HOME/.local/share/resilience-buildbot"

if [[ -d "$STATE_DIR/worker" ]]; then
  "$VENV_BIN/buildbot-worker" stop "$STATE_DIR/worker" >/dev/null 2>&1 || true
fi
if [[ -d "$STATE_DIR/master" ]]; then
  "$VENV_BIN/buildbot" stop "$STATE_DIR/master" >/dev/null 2>&1 || true
fi

echo "Buildbot master and worker stopped"
