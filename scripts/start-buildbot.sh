#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_BIN="$HOME/.local/share/resilience-buildbot/venv/bin"
STATE_DIR="$HOME/.local/share/resilience-buildbot"
MASTER_DIR="$STATE_DIR/master"
WORKER_DIR="$STATE_DIR/worker"
SECRETS_DIR="$STATE_DIR/secrets"
ARTIFACTS_DIR="$STATE_DIR/artifacts"

mkdir -p "$STATE_DIR" "$SECRETS_DIR" "$ARTIFACTS_DIR" "$STATE_DIR/hgpoller-workdir"
chmod 700 "$STATE_DIR" "$SECRETS_DIR"

if [[ ! -f "$SECRETS_DIR/worker.pass" ]]; then
  python3 -c 'import secrets; print(secrets.token_hex(24), end="")' > "$SECRETS_DIR/worker.pass"
  chmod 600 "$SECRETS_DIR/worker.pass"
fi

if [[ ! -f "$SECRETS_DIR/ui.pass" ]]; then
  python3 -c 'import secrets; print(secrets.token_hex(16), end="")' > "$SECRETS_DIR/ui.pass"
  chmod 600 "$SECRETS_DIR/ui.pass"
fi

if [[ ! -f "$MASTER_DIR/buildbot.tac" ]]; then
  "$VENV_BIN/buildbot" create-master "$MASTER_DIR" >/dev/null
fi
ln -sf "$ROOT_DIR/infra/buildbot/master/master.cfg" "$MASTER_DIR/master.cfg"
"$VENV_BIN/buildbot" checkconfig "$MASTER_DIR" >/dev/null

if [[ ! -f "$WORKER_DIR/buildbot.tac" ]]; then
  WORKER_PASS="$(cat "$SECRETS_DIR/worker.pass")"
  "$VENV_BIN/buildbot-worker" create-worker "$WORKER_DIR" 127.0.0.1:9989 resilience-worker-1 "$WORKER_PASS" >/dev/null
fi

if [[ ! -f "$MASTER_DIR/twistd.pid" ]] || ! kill -0 "$(cat "$MASTER_DIR/twistd.pid")" 2>/dev/null; then
  "$VENV_BIN/buildbot" start "$MASTER_DIR"
fi

if [[ ! -f "$WORKER_DIR/twistd.pid" ]] || ! kill -0 "$(cat "$WORKER_DIR/twistd.pid")" 2>/dev/null; then
  "$VENV_BIN/buildbot-worker" start "$WORKER_DIR"
fi

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:8010/api/v2/masters" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

echo "Buildbot master and worker running at http://127.0.0.1:8010"
