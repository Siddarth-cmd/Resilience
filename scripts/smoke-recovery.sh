#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== 1. Recovery Scope Guardrail Checks ==="
"$ROOT_DIR/scripts/run-recovery-experiment.sh" --check-scope resilience-cd-backend
"$ROOT_DIR/scripts/run-recovery-experiment.sh" --check-scope resilience-cd-history
if "$ROOT_DIR/scripts/run-recovery-experiment.sh" --check-scope resilience-backend 2>/dev/null; then
  echo "FAIL: baseline job resilience-backend should have been rejected" >&2
  exit 1
fi
echo "PASS: non-CD baseline job rejected"

echo "=== 2. Running All 5 Controlled Recovery Experiments ==="
"$ROOT_DIR/scripts/run-recovery-experiment.sh" --experiment all

echo "=== 3. Baseline Isolation Verification ==="
curl -fsS http://127.0.0.1:8084/readyz && echo ""
curl -fsS http://127.0.0.1:8085/readyz && echo ""
curl -fsS http://127.0.0.1:8086/readyz && echo ""
