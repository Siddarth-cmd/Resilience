#!/usr/bin/env bash
set -euo pipefail

for c in resilience-grafana resilience-prometheus; do
  if podman --remote=false container exists "$c"; then
    podman --remote=false stop "$c" >/dev/null
  fi
done
echo "Monitoring stack stopped"
