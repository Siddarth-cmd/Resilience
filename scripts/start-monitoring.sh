#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE_DIR="$HOME/.local/share/resilience-monitoring"
GRAFANA_PASS_FILE="$STATE_DIR/grafana.pass"
PROM_IMAGE="docker.io/prom/prometheus@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06"
GRAFANA_IMAGE="docker.io/grafana/grafana-oss@sha256:5dad0df181cb644a14e13617b913b261a54f7d4fd4510721dba420929f35bea2"

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"

if [[ ! -f "$GRAFANA_PASS_FILE" ]]; then
  python3 -c 'import secrets; print(secrets.token_hex(16), end="")' > "$GRAFANA_PASS_FILE"
  chmod 600 "$GRAFANA_PASS_FILE"
fi

# Ensure collector is running with latest config
"$ROOT_DIR/scripts/stop-collector.sh" >/dev/null 2>&1 || true
"$ROOT_DIR/scripts/start-collector.sh"

for vol in resilience-phase11-prometheus resilience-phase11-grafana; do
  if ! podman --remote=false volume exists "$vol"; then
    podman --remote=false volume create --label org.resilience.lab=resilience-phase11 "$vol" >/dev/null
  fi
done

if podman --remote=false container exists resilience-prometheus; then
  podman --remote=false start resilience-prometheus >/dev/null
else
  podman --remote=false run -d \
    --name resilience-prometheus \
    --label org.resilience.lab=resilience-phase11 \
    --network host \
    --cap-drop=all \
    --security-opt=no-new-privileges \
    --memory 256m \
    --cpus 1 \
    --pids-limit 64 \
    --restart on-failure:3 \
    -v "resilience-phase11-prometheus:/prometheus:rw" \
    -v "$ROOT_DIR/infra/monitoring/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
    -v "$ROOT_DIR/infra/monitoring/prometheus/alerts.yml:/etc/prometheus/alerts.yml:ro" \
    -v "$HOME/.local/share/resilience-collector:/etc/prometheus/targets:ro" \
    "$PROM_IMAGE" \
    --config.file=/etc/prometheus/prometheus.yml \
    --storage.tsdb.path=/prometheus \
    --storage.tsdb.retention.time=7d \
    --storage.tsdb.retention.size=512MB \
    --web.listen-address=127.0.0.1:9090 >/dev/null
fi

if podman --remote=false container exists resilience-grafana; then
  podman --remote=false start resilience-grafana >/dev/null
else
  GRAFANA_PASS="$(cat "$GRAFANA_PASS_FILE")"
  podman --remote=false run -d \
    --name resilience-grafana \
    --label org.resilience.lab=resilience-phase11 \
    --network host \
    --cap-drop=all \
    --security-opt=no-new-privileges \
    --memory 512m \
    --cpus 1 \
    --pids-limit 128 \
    --restart on-failure:3 \
    -e GF_SERVER_HTTP_ADDR=127.0.0.1 \
    -e GF_SERVER_HTTP_PORT=3001 \
    -e GF_SERVER_DOMAIN=127.0.0.1 \
    -e GF_SERVER_ROOT_URL=http://127.0.0.1:3001 \
    -e GF_SERVER_SERVE_FROM_SUB_PATH=false \
    -e GF_AUTH_ANONYMOUS_ENABLED=false \
    -e GF_SECURITY_ADMIN_USER=resilience-admin \
    -e "GF_SECURITY_ADMIN_PASSWORD=$GRAFANA_PASS" \
    -v "resilience-phase11-grafana:/var/lib/grafana:rw" \
    -v "$ROOT_DIR/infra/monitoring/grafana/provisioning:/etc/grafana/provisioning:ro" \
    "$GRAFANA_IMAGE" >/dev/null
fi

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:9090/-/ready >/dev/null 2>&1 && curl -fsS http://127.0.0.1:3001/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "Prometheus running at http://127.0.0.1:9090"
echo "Grafana running at http://127.0.0.1:3001"
