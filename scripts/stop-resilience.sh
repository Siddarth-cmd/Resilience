#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== Stopping Scoped RESILIENCE Services (Preserving Volumes, Repo & Images) ==="
"$ROOT_DIR/scripts/stop-monitoring.sh" || true
"$ROOT_DIR/scripts/stop-collector.sh" || true
"$ROOT_DIR/scripts/stop-buildbot.sh" || true
"$ROOT_DIR/scripts/stop-nomad.sh" || true
podman --remote=false stop resilience-frontend resilience-backend resilience-history >/dev/null 2>&1 || true
"$ROOT_DIR/scripts/stop-registry.sh" || true
echo "All scoped RESILIENCE services stopped. Persistent volumes and images preserved."
