#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== RESILIENCE Dependency-Ordered Startup ==="
command -v podman >/dev/null 2>&1 || { echo "ERROR: podman not found" >&2; exit 1; }
[[ -x "$HOME/.local/bin/nomad" ]] || { echo "ERROR: nomad not found at ~/.local/bin/nomad" >&2; exit 1; }
[[ -x "$HOME/.local/share/resilience-buildbot/venv/bin/buildbot" ]] || { echo "ERROR: buildbot venv missing" >&2; exit 1; }

# 1. Rootless Podman socket
systemctl --user start podman.socket >/dev/null 2>&1 || true

# 2. Private OCI registry (5000)
"$ROOT_DIR/scripts/start-registry.sh"

# 3. Phase 4 baseline containers (8084) - preserve existing baseline containers/volume
if podman --remote=false container exists resilience-history; then
  podman --remote=false start resilience-history resilience-backend resilience-frontend >/dev/null
else
  echo "WARNING: Phase 4 baseline containers not found; run scripts/start-podman.sh on clean baseline." >&2
fi

# 4. Nomad agent (4646) -> manages Phase 5 (8085) & Active CD (8086)
"$ROOT_DIR/scripts/start-nomad.sh"

# 5. Buildbot master & worker (8010)
"$ROOT_DIR/scripts/start-buildbot.sh"

# 6. Collector (9105), Prometheus (9090), Grafana (3001)
"$ROOT_DIR/scripts/start-monitoring.sh"

# 7. Bounded readiness checks
for port in 8084 8085 8086; do
  for _ in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:$port/readyz" >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
done

echo ""
echo "=== RESILIENCE Active URLs ==="
echo "  Main CD App:   http://127.0.0.1:8086"
echo "  Phase 5 Base:  http://127.0.0.1:8085"
echo "  Phase 4 Base:  http://127.0.0.1:8084"
echo "  Nomad UI:      http://127.0.0.1:4646"
echo "  Buildbot UI:   http://127.0.0.1:8010"
echo "  OCI Registry:  https://127.0.0.1:5000"
echo "  Prometheus:    http://127.0.0.1:9090"
echo "  Grafana:       http://127.0.0.1:3001"
echo "  Collector:     http://127.0.0.1:9105/metrics"
