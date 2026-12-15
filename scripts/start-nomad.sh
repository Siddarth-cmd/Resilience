#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NOMAD_BIN="${NOMAD_BIN:-$HOME/.local/bin/nomad}"
STATE_DIR="$HOME/.local/share/resilience-nomad"
ACL_DIR="$STATE_DIR/acl"
SECRETS_DIR="$STATE_DIR/secrets"
LOG_FILE="$STATE_DIR/nomad.log"
PID_FILE="$STATE_DIR/nomad.pid"
CONFIG_FILE="$ROOT_DIR/infra/nomad/agent/nomad.hcl"

export NOMAD_ADDR="http://127.0.0.1:4646"

systemctl --user start podman.socket
mkdir -p "$STATE_DIR/data" "$ACL_DIR" "$SECRETS_DIR"
chmod 700 "$STATE_DIR" "$ACL_DIR" "$SECRETS_DIR"

if ! podman --remote=false network exists resilience-phase5-net; then
  podman --remote=false network create --internal --label org.resilience.lab=resilience-phase5 resilience-phase5-net >/dev/null
fi

if ! podman --remote=false volume exists resilience-phase5-history; then
  podman --remote=false volume create --label org.resilience.lab=resilience-phase5 resilience-phase5-history >/dev/null
  mp="$(podman --remote=false volume inspect resilience-phase5-history --format '{{.Mountpoint}}')"
  podman --remote=false unshare chown 10001:10001 "$mp"
fi

if [[ ! -f "$SECRETS_DIR/history-token" ]]; then
  python3 -c 'import secrets; print(secrets.token_hex(32), end="")' > "$SECRETS_DIR/history-token"
  chmod 0400 "$SECRETS_DIR/history-token"
  podman --remote=false unshare chown 10001:10001 "$SECRETS_DIR/history-token"
fi

if ! podman --remote=false network exists resilience-phase9-net; then
  podman --remote=false network create --internal --label org.resilience.lab=resilience-phase9 resilience-phase9-net >/dev/null
fi

if ! podman --remote=false volume exists resilience-phase9-history; then
  podman --remote=false volume create --label org.resilience.lab=resilience-phase9 resilience-phase9-history >/dev/null
  mp9="$(podman --remote=false volume inspect resilience-phase9-history --format '{{.Mountpoint}}')"
  podman --remote=false unshare chown 10001:10001 "$mp9"
fi

if [[ ! -f "$SECRETS_DIR/phase9-history-token" ]]; then
  python3 -c 'import secrets; print(secrets.token_hex(32), end="")' > "$SECRETS_DIR/phase9-history-token"
  chmod 0400 "$SECRETS_DIR/phase9-history-token"
  podman --remote=false unshare chown 10001:10001 "$SECRETS_DIR/phase9-history-token"
fi

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Nomad agent already running (PID $(cat "$PID_FILE"))"
  exit 0
fi

nohup "$NOMAD_BIN" agent -config="$CONFIG_FILE" >"$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"

for _ in $(seq 1 40); do
  if curl -fsS "$NOMAD_ADDR/v1/agent/self" >/dev/null 2>&1 || curl -s -o /dev/null -w "%{http_code}" "$NOMAD_ADDR/v1/status/leader" | grep -qE "200|403"; then
    break
  fi
  sleep 0.5
done

if [[ ! -f "$ACL_DIR/management.token" ]]; then
  for _ in $(seq 1 30); do
    if out="$("$NOMAD_BIN" acl bootstrap 2>/dev/null)"; then
      secret_id="$(printf '%s\n' "$out" | awk '/Secret ID/ {print $NF}')"
      printf '%s\n' "$secret_id" > "$ACL_DIR/management.token"
      chmod 600 "$ACL_DIR/management.token"
      break
    fi
    sleep 1
  done
fi

if [[ ! -f "$ACL_DIR/management.token" ]]; then
  echo "Failed to bootstrap or locate Nomad management token" >&2
  exit 1
fi

export NOMAD_TOKEN="$(cat "$ACL_DIR/management.token")"

ensure_policy_and_token() {
  local pname="$1"
  local pfile="$2"
  local tfile="$3"
  local desc="$4"
  if ! "$NOMAD_BIN" acl policy info "$pname" >/dev/null 2>&1; then
    "$NOMAD_BIN" acl policy apply -description "$desc" "$pname" "$pfile" >/dev/null
  fi
  if [[ ! -f "$tfile" ]]; then
    local out sec
    out="$("$NOMAD_BIN" acl token create -name="$pname" -policy="$pname" -type="client")"
    sec="$(printf '%s\n' "$out" | awk '/Secret ID/ {print $NF}')"
    printf '%s\n' "$sec" > "$tfile"
    chmod 600 "$tfile"
  fi
}

ensure_policy_and_token "resilience-operator" "$ROOT_DIR/infra/nomad/policies/resilience-operator.hcl" "$ACL_DIR/operator.token" "Least-privilege Resilience operator policy"
ensure_policy_and_token "resilience-deployer" "$ROOT_DIR/infra/nomad/policies/resilience-deployer.hcl" "$ACL_DIR/deployer.token" "Least-privilege Buildbot CD deployer policy"
ensure_policy_and_token "resilience-reader" "$ROOT_DIR/infra/nomad/policies/resilience-reader.hcl" "$ACL_DIR/reader.token" "Read-only dashboard collector policy"

echo "Nomad lab started at $NOMAD_ADDR (PID $(cat "$PID_FILE"))"
