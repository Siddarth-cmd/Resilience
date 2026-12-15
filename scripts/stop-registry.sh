#!/usr/bin/env bash
set -euo pipefail

if podman --remote=false container exists resilience-registry; then
  podman --remote=false stop resilience-registry >/dev/null
fi
echo "Private OCI registry stopped"
