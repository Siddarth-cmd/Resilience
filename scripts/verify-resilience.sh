#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== 1. Service Status ==="
"$ROOT_DIR/scripts/status-resilience.sh"

echo "=== 2. Backend Regression & Coverage ==="
.venv/bin/ruff check backend/app tests/backend
PYTHONPATH=. .venv/bin/python -m pytest -q tests/backend --cov=backend/app --cov-report=term-missing

echo "=== 3. Frontend Lint, Typecheck & Unit Tests ==="
export PATH="/home/lenovo/.local/share/resilience-phase3/node-v24.12.0-linux-x64/bin:$PATH"
(cd frontend && ./node_modules/.bin/oxlint src tests && ./node_modules/.bin/tsc --noEmit && ./node_modules/.bin/vitest run)

echo "=== 4. 36-Check End-to-End Acceptance Suite ==="
python3 "$ROOT_DIR/infra/validation/acceptance_36.py"
