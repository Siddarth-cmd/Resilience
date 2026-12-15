# RESILIENCE — Manual Demonstration Guide for Faculty Evaluation

**Project:** RESILIENCE — *Built to Recover. Designed to Stay Online.*  
**Author:** Siddarth N (4-member CSE Team)  
**Target Environment:** Ubuntu 24.04 (WSL2), Podman 4.9.3, Nomad 2.1.1, Buildbot 4.3.0, Grype 0.122.1, CNCF Distribution Registry, Prometheus, Grafana.

---

## 0. Before You Begin (Safe Prerequisites)

1. **Open a WSL Ubuntu-24.04 terminal** in the workspace:
   ```bash
   cd /home/lenovo/projects/resilience
   ```
2. **Verify all RESILIENCE services are healthy:**
   ```bash
   ./scripts/status-resilience.sh
   ./scripts/verify-resilience.sh
   ```
3. **Check that no Buildbot build or Nomad deployment is currently running** (Buildbot at `http://127.0.0.1:8010`). The recovery runner automatically blocks if a deployment is in progress (`deploy.lock` or `release-state/state.json`), and prevents two recovery experiments from running at the same time (`recovery.lock`).
4. **Keep these 5 browser tabs open side-by-side for the lecturer:**
   - **RESILIENCE CD App:** `http://127.0.0.1:8086` (and `/readyz`, `/api/version`)
   - **HashiCorp Nomad UI:** `http://127.0.0.1:4646` (Jobs & Allocations)
   - **Buildbot CI/CD UI:** `http://127.0.0.1:8010` (18-stage pipeline)
   - **Prometheus Targets & Alerts:** `http://127.0.0.1:9090/targets` and `http://127.0.0.1:9090/alerts`
   - **Grafana Dashboard:** `http://127.0.0.1:3001` (*RESILIENCE CD Operations* dashboard)

> **Safety Note:** All recovery experiments ONLY target `resilience-cd-*` Nomad jobs (`resilience-cd-backend`, `resilience-cd-frontend`, `resilience-cd-history`). Phase 4 (`8084`) and Phase 5 (`8085`) baselines are never touched. If you press `Ctrl+C` during an experiment, the runner stops further fault injections, unpauses any paused CD container, and waits up to 30 seconds for `/readyz` and backend replicas to stabilize before exiting.

---

## 1. Experiment 1 — Backend Task Crash (In-Place Task Restart)

**What to explain to the lecturer:**  
*"We run 2 replicas of the FastAPI backend behind Nomad and Nginx. I will stop one backend container to simulate a process crash. Because the Nomad allocation itself still exists, Nomad's Podman driver detects the stopped task and performs an **in-place task restart** while the second replica keeps serving `/readyz`."*

**Command:**
```bash
./scripts/run-recovery-experiment.sh --experiment 1
```

**Expected live terminal output:**
- `[INFO] Running preflight checks...`
- `[PASS] Verified backend alloc ... -> container backend-...` (both replicas)
- `[PASS] Preflight passed: 2 individual backends ready, 2 Prometheus targets UP.`
- `[FAULT] Stopping backend container ... (simulating task crash; Nomad in-place restart expected)...`
- `[WAIT] elapsed=... nomad_state=running restarts=...`
- `[RECOVERY] Backend recovered via in_place_task_restart (restarts ... -> ...)`
- `[SUCCESS] Experiment 1 PASSED` followed by JSON evidence saved to `docs/evidence/migration/phase-12/exp1-backend-task-failure.json`.

**What to show in the browser:**  
Refresh Nomad (`http://127.0.0.1:4646`) -> `resilience-cd-backend` -> show the incremented restart count on the same allocation ID.

---

## 2. Experiment 2 — Backend Container Removal (Allocation Replacement)

**What to explain to the lecturer:**  
*"Now I will forcefully remove (`podman rm -f`) a backend container completely, rather than just stopping it. Because the container is gone, Nomad's reconciler detects the missing allocation/task and schedules a **replacement allocation** (`allocation_replacement`) with a brand-new container ID, and Prometheus automatically discovers the new target."*

**Command:**
```bash
./scripts/run-recovery-experiment.sh --experiment 2
```

**Expected live terminal output:**
- Preflight passes with 2 healthy backend replicas.
- `[FAULT] Force-removing backend container ... (simulating container loss; Nomad allocation replacement expected)...`
- `[DETECTED]` / `[WAIT]` polling Nomad until a new running allocation appears (`>= 2` running allocations).
- `[RECOVERY]` verifying `find_container(...)` on `resilience-phase9-net`, `/readyz == 200`, and both Prometheus targets `up == 1`.
- `[SUCCESS] Experiment 2 PASSED` (saved to `exp2-backend-container-removal.json`).

**What to show in the browser:**  
Show Nomad creating a new allocation ID for `resilience-cd-backend`, and Prometheus (`http://127.0.0.1:9090/targets`) showing both targets `UP`.

---

## 3. Experiment 3 — Frontend Task Crash

**What to explain to the lecturer:**  
*"Next, I will crash the Nginx frontend container (`resilience-cd-frontend`). Nomad detects the exited task and restarts it automatically, restoring the web UI at `http://127.0.0.1:8086`."*

**Command:**
```bash
./scripts/run-recovery-experiment.sh --experiment 3
```

**Expected live terminal output:**
- Preflight verifies `resilience-cd-frontend` and `http://127.0.0.1:8086/`.
- `[FAULT] Stopping frontend container ...`
- `[RECOVERY]` Nomad restarts the container and `http://127.0.0.1:8086/` returns `HTTP 200`.
- `[SUCCESS] Experiment 3 PASSED` (saved to `exp3-frontend-task-failure.json`).

---

## 4. Experiment 4 — History / SQLite Service Crash

**What to explain to the lecturer:**  
*"Our stateful history service (`resilience-cd-history`) persists scan records in SQLite on a mounted volume. I will write a marker record, stop the history container, let Nomad restart it, and verify that the marker record is still present — proving zero data loss across crashes."*

**Command:**
```bash
./scripts/run-recovery-experiment.sh --experiment 4
```

**Expected live terminal output:**
- Writes a unique verification record via `POST /api/scans`.
- `[FAULT] Stopping history container ...`
- `[RECOVERY]` Nomad restarts `resilience-cd-history`, `/readyz` returns `200`, and `GET /api/scans` still contains the marker record.
- `[SUCCESS] Experiment 4 PASSED` (saved to `exp4-history-task-failure.json`).

---

## 5. Experiment 5 — Unhealthy Backend Hang & Prometheus Alert

**What to explain to the lecturer:**  
*"A process can hang without crashing (`podman pause`). Here we pause one backend container to simulate a frozen process. Prometheus detects the scrape failure, fires the `ResilienceBackendDown` alert, and once unpaused, Prometheus clears the alert and Grafana reflects the recovery."*

**Command:**
```bash
./scripts/run-recovery-experiment.sh --experiment 5
```

**Expected live terminal output:**
- `[FAULT] Pausing backend container ...`
- `[WAIT]` polling Prometheus `/api/v1/alerts` until `ResilienceBackendDown` fires (`firing`).
- `[RECOVERY] Unpausing backend container ...` and waiting for `http://127.0.0.1:8086/readyz == 200` and Prometheus targets `UP`.
- `[SUCCESS] Experiment 5 PASSED` (saved to `exp5-unhealthy-backend-alert.json`).

**What to show in the browser:**  
Open `http://127.0.0.1:9090/alerts` while it is paused to show `ResilienceBackendDown` firing, then show it resolve after unpausing.

---

## 6. Controlled Test Failure (CI Gate Protection)

**What to explain to the lecturer:**  
*"Our Buildbot 18-stage pipeline acts as a quality and security gate. If a developer pushes a broken test, Buildbot stops at the test stage and refuses to build, scan, or deploy to Nomad."*

**Steps:**
1. Introduce a temporary failing assertion in `tests/backend/` (or edit a test file), commit to Mercurial, and push to `/home/lenovo/repos/resilience`:
   ```bash
   hg commit -u "Siddarth N" -m "test: intentional failure for CI gate demo"
   hg push /home/lenovo/repos/resilience
   ```
2. Trigger or watch Buildbot at `http://127.0.0.1:8010`.
3. **Show the lecturer:** The `pytest` stage turns **RED**, and all downstream stages (image build, Grype security scan, registry push, Nomad deploy) are **skipped/halted**. Production at `http://127.0.0.1:8086` stays completely unaffected.

---

## 7. Developer Correction & Green 18-Stage Pipeline

**What to explain to the lecturer:**  
*"Now the developer fixes the failing test and pushes a new changeset. Buildbot automatically runs all 18 stages — lint, backend & frontend tests, container builds, Grype vulnerability scan, registry push, Nomad deployment, and post-deploy smoke checks."*

**Steps:**
1. Revert the intentional test failure (`hg revert` or fix the assertion), commit, and push:
   ```bash
   hg commit -u "Siddarth N" -m "fix: restore passing backend test"
   hg push /home/lenovo/repos/resilience
   ```
2. Watch Buildbot (`http://127.0.0.1:8010`) complete all **18 stages GREEN**.
3. Verify the deployed revision at `http://127.0.0.1:8086/api/version`.

---

## 8. Automatic Rollback Demonstration

**What to explain to the lecturer:**  
*"Even after passing CI and Grype, a new release might fail runtime readiness checks in Nomad. Our deployment script (`scripts/deploy-release.sh`) monitors the rollout and automatically triggers `scripts/rollback-release.sh` if health verification fails — restoring the last-known-good revision."*

**Command (smoke verification of rollback machinery):**
```bash
./scripts/smoke-rollback.sh
```
**What to show:**
- `release-state/state.json` tracks `last_known_good_revision` and `current_status`.
- Show `http://127.0.0.1:8086/api/version` returning the stable verified revision with zero downtime.

---

## 9. Final Health Verification

Run this checklist at the end of the demonstration to confirm the entire platform is clean and healthy:

```bash
# 1. Overall Resilience status & end-to-end verification
./scripts/status-resilience.sh
./scripts/verify-resilience.sh

# 2. Private OCI registry container health
podman --remote=false inspect resilience-registry --format '{{.State.Health.Status}}'

# 3. CD Application readiness & active revision
curl -fsS http://127.0.0.1:8086/readyz
curl -fsS http://127.0.0.1:8086/api/version
```

**Expected results:**
- `resilience-registry` health status: `healthy`
- `http://127.0.0.1:8086/readyz`: `HTTP 200` (`{"status":"ready", ...}`)
- Prometheus targets (`http://127.0.0.1:9090/targets`): all targets `UP`
- Grafana (`http://127.0.0.1:3001`): *RESILIENCE CD Operations* dashboard displaying live metrics

---

## Troubleshooting & Safety Checks

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `[ERROR] Refused non-CD target job` | Scope guard prevented touching Phase 4/5 baselines | Only pass `1`–`5` or `all` (CD jobs only). Test the guard anytime with `./scripts/run-recovery-experiment.sh --check-scope resilience-backend`. |
| `[ERROR] Another recovery experiment is already running` | `recovery.lock` is held by another terminal | Wait for the other experiment to finish. |
| `[ERROR] Cannot start recovery experiment while release state is DEPLOYMENT_IN_PROGRESS` | Buildbot/Nomad rollout is active | Wait for Buildbot (`http://127.0.0.1:8010`) to finish before running recovery experiments. |
| `[ERROR] Expected >=2 running resilience-cd-backend allocs, got 1` | Previous experiment is still settling | Wait 10–15 seconds for Nomad & Prometheus to stabilize, then re-run. |
| Pressed `Ctrl+C` mid-experiment | Operator interrupted after fault injection | The runner automatically unpauses containers and waits up to 30s for `/readyz` and 2 replicas, exiting with code `130`. |
