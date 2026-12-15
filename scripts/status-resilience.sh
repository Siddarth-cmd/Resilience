#!/usr/bin/env bash
set -euo pipefail

echo "=== RESILIENCE Service & Endpoint Status ==="
check_http() {
  local label="$1" url="$2" extra="${3:-}"
  local code
  code="$(curl -s $extra -o /dev/null -w '%{http_code}' --max-time 3 "$url" || echo "000")"
  printf "  %-18s HTTP %s (%s)\n" "$label" "$code" "$url"
}

check_http "Phase 4 (8084)" "http://127.0.0.1:8084/readyz"
check_http "Phase 5 (8085)" "http://127.0.0.1:8085/readyz"
check_http "CD App  (8086)" "http://127.0.0.1:8086/readyz"
check_http "Nomad   (4646)" "http://127.0.0.1:4646/v1/status/leader"
check_http "Buildbot(8010)" "http://127.0.0.1:8010/api/v2/masters"
check_http "Registry(5000)" "https://127.0.0.1:5000/v2/" "--cacert $HOME/.local/share/resilience-registry/certs/ca.crt"
check_http "Prom    (9090)" "http://127.0.0.1:9090/-/ready"
check_http "Grafana (3001)" "http://127.0.0.1:3001/api/health"
check_http "Collect (9105)" "http://127.0.0.1:9105/metrics"
