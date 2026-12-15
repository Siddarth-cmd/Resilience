# RESILIENCE Rolling Updates & Automated Rollback Guide (Phase 13)

## 1. Release Lifecycle & Last-Known-Good (LKG) State

Durable release state is tracked atomically in `~/.local/share/resilience-nomad/release-state/state.json` by [release_state.py](file:///home/lenovo/projects/resilience/infra/deployment/release_state.py):

- `CANDIDATE` -> `DEPLOYMENT_IN_PROGRESS` -> `LAST_KNOWN_GOOD` (promoted only after all Nomad service checks, `/readyz`, and both backend allocations pass revision convergence).
- On deployment failure: `FAILED_DEPLOYMENT` -> `ROLLBACK_IN_PROGRESS` -> `ROLLED_BACK` (or `ROLLBACK_FAILED` if no eligible LKG exists).
- Historical deployment and rollback records are appended to `history` without overwriting prior evidence.

## 2. Nomad Rolling Update Policy

Configured in [render_jobs.py](file:///home/lenovo/projects/resilience/infra/deployment/render_jobs.py):

- `resilience-cd-backend` (`count = 2`): `max_parallel = 1`, `min_healthy_time = "5s"`, `healthy_deadline = "90s"`, `progress_deadline = "120s"`, `auto_revert = true`. At least one healthy backend replica remains available during rolling updates.
- `resilience-cd-history` (`count = 1`, single SQLite writer) and `resilience-cd-frontend` (`count = 1`, static port `8086`): `max_parallel = 1` with `auto_revert = true`. Single-instance services incur brief replacement interruptions on image change rather than multi-node zero downtime.

## 3. Secure Automated Rollback

Implemented in [rollback.py](file:///home/lenovo/projects/resilience/infra/deployment/rollback.py) and [rollback-release.sh](file:///home/lenovo/projects/resilience/scripts/rollback-release.sh), and integrated into [deploy-release.sh](file:///home/lenovo/projects/resilience/scripts/deploy-release.sh):

- Serialized with `deploy.lock` (`flock`) so queued deployments cannot overwrite recovered state.
- Restores the complete coordinated LKG release (`resilience-cd-history`, `resilience-cd-backend`, `resilience-cd-frontend`) using immutable private-registry `@sha256` digests without rebuilding.
- Re-validates registry manifest availability, Grype `APPROVED` reports, DB freshness, and revision integrity via [validate_release.py](file:///home/lenovo/projects/resilience/infra/deployment/validate_release.py) before restoring.
- Controlled rollback experiment suite: [smoke-rollback.sh](file:///home/lenovo/projects/resilience/scripts/smoke-rollback.sh).
- Scoped strictly to `resilience-cd-history`, `resilience-cd-backend`, and `resilience-cd-frontend` (`http://127.0.0.1:8086`).
- All Phase 13 changes are non-destructive to Phase 4 (`8084`) and Phase 5 (`8085`) baselines.

## 4. Verification Summary

Verified via automated Buildbot CD rolling update and controlled failed-deployment rollback (`smoke-rollback.sh`).
All evidence is archived under `docs/evidence/migration/phase-13/`.
