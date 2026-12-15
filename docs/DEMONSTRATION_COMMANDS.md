# RESILIENCE Demonstration Command Inventory

> [!WARNING]
> **Scope Guardrail:** All mutating recovery and rollback commands are strictly allowlisted to `resilience-cd-history`, `resilience-cd-backend`, and `resilience-cd-frontend` (`http://127.0.0.1:8086`). Never target Phase 4 (`8084`), Phase 5 (`8085`), or unrelated host workloads.

## 1. Read-Only Status & Health Checks

```bash
./scripts/status-resilience.sh
curl -fsS http://127.0.0.1:8086/readyz
curl -fsS http://127.0.0.1:8086/api/version
NOMAD_TOKEN=$(cat ~/.local/share/resilience-nomad/acl/reader.token) ~/.local/bin/nomad job status resilience-cd-backend
```

## 2. Harmless Live Code-Change Procedure

1. Make a small, reviewed change (e.g. a docstring or UI label) in `/home/lenovo/projects/resilience`.
2. Run local checks: `.venv/bin/ruff check backend/app tests/backend` and `PYTHONPATH=. .venv/bin/python -m pytest -q tests/backend`.
3. Commit and push to `/home/lenovo/repos/resilience`:
   ```bash
   hg commit -u "Siddarth N" -m "docs: harmless demonstration update"
   hg push /home/lenovo/repos/resilience
   ```
4. Observe automatic Buildbot trigger (`http://127.0.0.1:8010`), Grype scan, registry publication, and Nomad rolling deployment to `http://127.0.0.1:8086`.

## 3. Historical & Current Evidence References

- **Failed Buildbot Gate (Phase 6/7):** Build #5 (Stage 4 test gate), Build #6 Grype block (`33` Critical / `151` High in `docs/evidence/migration/phase-07/`).
- **Remediated Buildbot Release (Phase 8.5):** Build #10 (`0` Critical / `0` High).
- **Prometheus & Grafana:** `http://127.0.0.1:9090/targets`, `http://127.0.0.1:9090/alerts`, `http://127.0.0.1:3001/d/resilience-ops`.

## 4. Controlled Recovery & Rollback Commands (Mutating — CD Stack Only)

```bash
./scripts/run-recovery-experiment.sh --check-scope resilience-backend   # Verifies non-CD rejection
./scripts/run-recovery-experiment.sh --experiment 1                     # Task restart on resilience-cd-backend
./scripts/smoke-rollback.sh                                             # Controlled failed deploy + automatic LKG rollback
```
