# RESILIENCE Automated Self-Healing & Recovery Guide (Phase 12)

## 1. Hardened Nomad Policies

[render_jobs.py](file:///home/lenovo/projects/resilience/infra/deployment/render_jobs.py) configures bounded, deterministic self-healing on the Phase 9/10 CD stack (`resilience-cd-history`, `resilience-cd-backend`, `resilience-cd-frontend` on `http://127.0.0.1:8086`):

- **Health Check & Restart**: `resilience-cd-history` and `resilience-cd-backend` expose `/readyz` checks (`interval = "10s"`, `timeout = "3s"`) with `check_restart { limit = 3, grace = "15s", ignore_warnings = false }`.
- **In-Place Restart**: `restart { attempts = 3, interval = "5m", delay = "10s", mode = "fail" }`.
- **Bounded Rescheduling**: `reschedule { attempts = 3, interval = "10m", delay = "5s", delay_function = "constant", unlimited = false }` prevents infinite crash-loop rescheduling.

## 2. Controlled CLI Recovery Framework

- **Runner**: [runner.py](file:///home/lenovo/projects/resilience/infra/recovery/runner.py)
- **CLI Wrapper**: [run-recovery-experiment.sh](file:///home/lenovo/projects/resilience/scripts/run-recovery-experiment.sh)
- **Verification Suite**: [smoke-recovery.sh](file:///home/lenovo/projects/resilience/scripts/smoke-recovery.sh)

### Safety Guardrails

- Strictly allowlisted to `resilience-cd-history`, `resilience-cd-backend`, and `resilience-cd-frontend`.
- Refuses any Phase 4 (`http://127.0.0.1:8084`) or Phase 5 (`http://127.0.0.1:8085`, `resilience-*`) baseline workload.
- Browser UI (`Recovery Lab`) displays read-only evidence from `/api/recovery/summary`; fault-injection remains CLI-only (`CLI only`).

## 3. Verified Recovery Experiments

All 5 controlled experiments executed and passed against `http://127.0.0.1:8086`:

1. **Experiment 1 (`exp1-backend-task-failure`)**: Stopped one `resilience-cd-backend` container (`401275bb`); Nomad restarted the task in-place (`restarts: 0 -> 1`, `same_alloc_id_preserved: true`, `restart_ms: 25343.7`, `total_recovery_ms: 25347.5`, `requests_ok: 24`, `requests_failed: 0`), with `ResilienceBackendTargetDown` observed in `pending` state.
2. **Experiment 2 (`exp2-allocation-replacement`)**: Stopped allocation `401275bb` via `nomad alloc stop`; Nomad scheduled replacement `4bd82219`, Prometheus `file_sd` refreshed targets (`replacement_ms: 28639.8`), `requests_ok: 17`, `requests_failed: 1`, `/api/deployments` returned `200`.
3. **Experiment 3 (`exp3-history-service-recovery`)**: Inserted SQLite test marker `phase12-exp3-1796549474`, stopped `resilience-cd-history` (`233d8142`), observed degraded `503` on `/readyz`, Nomad restarted the task (`restarts: 0 -> 1`, `total_recovery_ms: 18923.3`), single-writer count remained `1`, and the SQLite marker persisted.
4. **Experiment 4 (`exp4-controlled-scaling`)**: Scaled `resilience-cd-backend` `2 -> 3 -> 2` (`scale_out_ms: 17792.8`, `scale_in_ms: 13695.8`), verified 3 Prometheus targets `up`, `8/8` requests succeeded at 3 replicas, and clean scale-in to 2 replicas.
5. **Experiment 5 (`exp5-browser-recovery`)**: Stopped both CD backend containers while Playwright WebKit monitored `http://127.0.0.1:8086/`; UI detected disconnect in `123 ms` and automatically reconnected without manual reload in `32041 ms` (vs. Phase 4 baseline `30066.72 ms`, delta `+1974.28 ms`).

Phase 4 (`http://127.0.0.1:8084`) and Phase 5 (`http://127.0.0.1:8085`) baselines remained untouched (`200 OK`).
