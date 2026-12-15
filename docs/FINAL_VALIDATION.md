# RESILIENCE Final End-to-End System Validation (Phase 14)

## 1. Acceptance Matrix Summary

Executed via [acceptance_36.py](file:///home/lenovo/projects/resilience/infra/validation/acceptance_36.py) and [verify-resilience.sh](file:///home/lenovo/projects/resilience/scripts/verify-resilience.sh):

- **Total Checks:** `36 / 36` **PASS** (`0` failed, `0` blocked, `0` skipped).
- **Evidence:** [acceptance-matrix.json](file:///home/lenovo/projects/resilience/docs/evidence/migration/phase-14/acceptance-matrix.json)

## 2. Regression & Runtime Compatibility Results

- **Backend (`tests/backend`):** `21 passed in 1.03s`, `96%` coverage (`214` statements, `9` missed), `ruff` clean (`All checks passed!`).
- **Candidate Runtime Compatibility:** Verified inside live published `resilience-backend` OCI image (`Python 3.15.2` importing `fastapi`, `pydantic`, `prometheus_client`).
- **Frontend (`frontend/`):** `oxlint src tests` (`0` warnings, `0` errors), `tsc --noEmit` clean, `vitest run` (`13/13` passed), `vite build` clean.
- **Dashboard Audit:** All `10` pages (`Overview`, `Services`, `Workloads`, `Pipelines`, `Deployments`, `Security`, `Monitoring`, `Incidents`, `Recovery Lab`, `Settings`) + mobile viewport (`390x844`) verified in Playwright WebKit with `0` console/page errors.

## 3. Security & Vulnerability Posture (Build #30)

- **Backend (Chainguard Wolfi Python 3.15.2):** `0` Critical, `0` High (`3` total: `1` Medium, `1` Low, `1` Negligible) — **APPROVED**.
- **Frontend (Patched Nginx Alpine Slim):** `0` Critical, `0` High (`4` total: `4` Medium) — **APPROVED**.
- **Controls Verified:** Non-root containers (`10001`, `101`), read-only rootfs, `cap_drop = ["ALL"]`, `no-new-privileges`, private service networking, registry TLS + Basic auth, Nomad namespace ACL + job allowlist, Grafana auth enabled, CLI-only recovery/rollback mutations, zero secrets in tracked source or evidence.

## 4. Browser Reconnection Investigation (14.5)

- Added bounded exponential backoff on health failure (`5s -> 10s -> 20s -> 30s`) in [api.ts](file:///home/lenovo/projects/resilience/frontend/src/api.ts) while preserving `30s` steady-state polling.
- Re-measured via Experiment 5 on `http://127.0.0.1:8086`: disconnect detected in `129 ms`, automatic reconnection in `36638 ms` (vs. `32041 ms` pre-backoff and `30066.72 ms` Phase 4 baseline; delta explained by `Promise.all` `12s` per-request timeout across 12 endpoints combined with Nomad's ~20–25s dual-container restart window).

## 5. Resource & Storage Snapshot (14.7)

- **Windows `C:\`:** `42,927,239,168` bytes free (`~39.98 GiB`, `92%` used).
- **WSL RAM:** `8,172,220,416` bytes total, `1,661,304,832` bytes used, `6,510,915,584` bytes available; **Swap:** `2,147,483,648` bytes total (`115,101,696` used).
- **OCI Registry Storage:** `231M` (`resilience-phase8-registry`).
- Detailed per-container stats and SHA-256 inventory: [resources-and-metrics.json](file:///home/lenovo/projects/resilience/docs/evidence/migration/phase-14/resources-and-metrics.json) and [evidence-sha256.txt](file:///home/lenovo/projects/resilience/docs/evidence/migration/phase-14/evidence-sha256.txt).

## 6. Phase 14.5 Grafana Troubleshooting & Build #37 Verification

- **Symptom:** `If you're seeing this Grafana has failed to load its application files` at `http://127.0.0.1:3001`.
- **Root Cause:** `resilience-grafana` (`Grafana 13.0.2`) was constrained to `256m` memory / `64` PIDs, causing SQLite lease timeouts (`context deadline exceeded`) and `46.6s` response delays on `/d/resilience-ops`, plus missing `GF_SERVER_DOMAIN` / `GF_SERVER_ROOT_URL`.
- **Permanent Fix:** Updated [start-monitoring.sh](file:///home/lenovo/projects/resilience/scripts/start-monitoring.sh) to `--memory 512m --pids-limit 128` with `GF_SERVER_DOMAIN=127.0.0.1` and `GF_SERVER_ROOT_URL=http://127.0.0.1:3001` (changeset `148a9e31c5d7721082d941febd627f62877971cd`, **Buildbot Build #37** passed all 18 stages; Backend `0` Crit/High [`3` total], Frontend `0` Crit/High [`4` total] — both **APPROVED**).
