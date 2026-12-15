# RESILIENCE

**Built to Recover. Designed to Stay Online.**

> Architecture and Implementation of a Secure Multi-Stage CI/CD Pipeline for a Self-Healing Web Application Using Alternative DevOps Tools.

RESILIENCE is a full-stack DevSecOps operations platform and real-time visual command center built on an alternative open-source toolchain (**Mercurial**, **Podman**, **Buildbot**, **HashiCorp Nomad**, **Anchore Grype**, **CNCF Distribution**, **Prometheus**, and **Grafana**) running in a rootless Ubuntu 24.04 (WSL2) environment.

---

## 1. Architecture

```text
Developer (Mercurial Commit & Push)
   │
   ▼
Mercurial Private Repo ──▶ Buildbot HgPoller (18-Stage CI/CD Pipeline)
                              │
                              ├─▶ Lint & Unit Tests (Ruff, Pytest, Oxlint, TypeScript, Vitest)
                              ├─▶ Rootless Podman OCI Builds (Chainguard Wolfi + Alpine Nginx)
                              ├─▶ Anchore Grype Security Gate (Fail-closed on Critical/High CVEs)
                              ├─▶ Private OCI Registry (TLS + htpasswd, Immutable SHA-256 Digests)
                              └─▶ HashiCorp Nomad Deployment (ACL-enforced, 2 Backend Replicas)
                                    │
                                    ├──▶ Nginx Edge (127.0.0.1:8086) ──▶ React 10-Page UI (SSE)
                                    ├──▶ FastAPI Backends (2 Replicas) ──▶ Shared History (SQLite)
                                    └──▶ Read-Only Host Collector ──▶ Prometheus & Grafana
```

### Alternative DevOps Toolchain

| Role | Conventional Tool | Selected Alternative | Why Selected |
| :--- | :--- | :--- | :--- |
| Version Control | Git | **Mercurial 6.7.2** | Clean changeset model, simple local-to-private-repo workflow, native Buildbot `HgPoller` integration. |
| Containerization | Docker Engine | **Podman 4.9.3 (rootless)** | Daemonless, rootless execution without root socket exposure, `crun` runtime, strict capability dropping. |
| CI/CD Automation | Jenkins | **Buildbot 4.3.0** | Lightweight Python-configured master/worker pipeline with explicit 18-stage build and deployment control. |
| Orchestration | Kubernetes | **HashiCorp Nomad 2.1.1** | Single-binary orchestrator ideal for laptop/edge labs with native Podman driver, ACLs, restart & reschedule policies. |
| Vulnerability Gate | Trivy / Snyk | **Anchore Grype 0.122.1** | Fast, deterministic SBOM/image vulnerability scanning with fail-closed policy enforcement. |
| Observability | Cloud APMs | **Prometheus + Grafana** | Local pull-based metrics scraping (`file_sd` dynamic targets), local alerting rules, and provisioned dashboards. |

---

## 2. 18-Stage CI/CD Pipeline (Buildbot)

Every Mercurial push to the private repository automatically triggers Buildbot:

1. Mercurial source checkout
2. Dependency restoration
3. Backend lint (`ruff`)
4. Backend unit and integration tests (`pytest`)
5. Frontend lint (`oxlint`)
6. TypeScript verification (`tsc --noEmit`)
7. Frontend unit tests (`vitest`)
8. Production frontend build (`vite build`)
9. Podman backend OCI image build (Chainguard Wolfi distroless Python)
10. Podman frontend OCI image build (Patched Nginx Alpine Slim)
11. Archive test results and build metadata
12. Vulnerability database readiness
13. Grype security scan and policy gate (fail-closed on Critical/High CVEs)
14. Publish approved images to private TLS OCI registry
15. Validate complete approved release
16. Render and validate Nomad jobspecs
17. Nomad deployment planning
18. Authorized Nomad deployment & post-deploy health verification

---

## 3. Real-Time DevOps Command Center

RESILIENCE includes a 10-page React + TypeScript dashboard (`Overview`, `Services`, `Workloads`, `Pipelines`, `Deployments`, `Security`, `Monitoring`, `Incidents`, `Recovery Lab`, `Settings`) backed by a real-time Server-Sent Events (SSE) architecture:

- **Event Pipeline:** CLI fault/collector event → atomic `events.jsonl` & `incidents.json` (mounted read-only as `/telemetry` into both backend replicas) → FastAPI `/api/events/stream` SSE endpoint (with `Last-Event-ID` / `since_seq` replay and `15s` heartbeats) → Nginx (`proxy_buffering off`) → React `EventSource` client with `1.5s` polling fallback.
- **Global Live Incident Banner:** Persistent across all 10 pages, displaying active workload, severity, status, live elapsed timer, and *Open Incident Details* navigation without manual page refresh.
- **Interactive Live Topology:** Visualizes Nginx, Frontend, Backend replicas (with actual Nomad allocation IDs & container names), History SQLite, Nomad, Buildbot, Private Registry, and Prometheus + Grafana using observed state colors (**Green** healthy, **Red** failed, **Amber** restarting/recovering, **Blue** deploying/scaling, **Grey** unavailable).
- **Live Incident Timeline:** Step-by-step preflight, fault injection, failure detection, sanitized logs, diagnosis, recovery mechanism, restart counts, and request OK/fail metrics.

---

## 4. Five Controlled Recovery Experiments

All fault injections are strictly CLI-only (`scripts/run-recovery-experiment.sh`) with an allowlist (`resilience-cd-backend`, `resilience-cd-frontend`, `resilience-cd-history`), `recovery.lock` concurrency guard, active-deployment check, and safe `Ctrl+C` interruption recovery:

1. **Experiment 1 — Backend Task Crash:** Stops one backend container (`podman stop`); Nomad performs an **in-place task restart** on the same allocation while the second replica serves traffic.
2. **Experiment 2 — Allocation Replacement:** Stops an entire Nomad allocation (`nomad alloc stop`); Nomad schedules a **replacement allocation** with a new allocation ID and Prometheus refreshes `file_sd` targets.
3. **Experiment 3 — History Service Failure:** Inserts a unique SQLite persistence marker, stops `resilience-cd-history`, observes `/readyz` return `HTTP 503`, and verifies Nomad restarts the single SQLite writer with zero data loss.
4. **Experiment 4 — Controlled Horizontal Scaling:** Scales `resilience-cd-backend` `2 → 3 → 2` via Nomad and verifies Prometheus target discovery and zero failed requests.
5. **Experiment 5 — Browser Disconnection & Recovery:** Stops both backend replicas while Playwright monitors `http://127.0.0.1:8086`, verifying genuine disconnected UI state, automatic reconnection, and missed-event replay.

---

## 5. Security Mechanisms

- **Fail-Closed Grype Gate:** Rejects any image with Critical or High vulnerabilities before registry publication (historical Build #6 blocked `90` backend / `94` frontend Critical+High CVEs; remediated via Chainguard Wolfi Python + patched Nginx Alpine Slim).
- **Private OCI Registry:** Loopback-bound (`https://127.0.0.1:5000`) with self-signed TLS and `htpasswd` basic authentication; deployments pin immutable `sha256` manifest digests.
- **Container Hardening:** Non-root execution, `readonly_rootfs = true`, `cap_drop = ["ALL"]`, `no-new-privileges`, explicit CPU/memory/PIDs limits, and no Podman socket mounted into application, Prometheus, or Grafana containers.
- **Nomad ACLs & Read-Only Telemetry:** Separate `resilience-reader` (read-only collector) and `resilience-deployer` (job-allowlisted deployment) policies; management tokens are never exposed to the web application.
- **Secret Sanitization:** All operational events and logs pass through regex secret redaction before persistence or SSE streaming.

---

## 6. Actual Verified Results

- **Buildbot Pipeline:** Build `#41` passed all **18 stages** (`results=0`, `build successful`).
- **Automated Tests:**
  - Backend: **29 passed** (`ruff` clean, `pytest` with `tests/backend/test_realtime_events.py` and `test_recovery_runner.py`).
  - Frontend: **16 passed** (`oxlint` 0 errors/warnings, `tsc --noEmit` clean, `vitest` across `workspace.test.tsx` & `realtime.test.tsx`, `vite build` clean).
- **Measured Real-Time Command Center Latencies (Live Experiment 1):**
  - Browser notification latency (`INJECTING` banner): `< 250 ms`
  - UI recovery reflection latency (`RECOVERED` without refresh): `41 ms`
  - Nomad failure detection time: `8,688 ms` (`8.7 s`)
  - Total in-place recovery duration: `17,894.2 ms` (`17.9 s`, restarts `1 → 2`, `12/12` sampled requests OK)
  - Offline/reconnect missed-event replay: **Verified**

---

## 7. Prerequisites & Setup

### Prerequisites
- Windows 11 with **WSL2 (Ubuntu 24.04)**
- **Mercurial 6.7.2**, **Podman 4.9.3** (`crun`), **HashiCorp Nomad 2.1.1** + Podman driver `0.6.6`
- **Buildbot 4.3.0**, **Anchore Grype 0.122.1**, **Prometheus**, **Grafana**
- **Python 3.14+**, **Node.js 24+**

### Startup & Verification Commands
```bash
# 1. Start all RESILIENCE services in dependency order (WSL Ubuntu-24.04)
./scripts/start-resilience.sh

# 2. Check service status and verify all endpoints
./scripts/status-resilience.sh
./scripts/verify-resilience.sh

# 3. Run local test suites
.venv/bin/ruff check backend/app infra/recovery tests/backend
PYTHONPATH=. .venv/bin/python -m pytest -q tests/backend
npm --prefix frontend test

# 4. Run a controlled recovery experiment (open http://127.0.0.1:8086 first)
./scripts/run-recovery-experiment.sh --experiment 1
```

### Local Endpoints (Loopback Only)
- **RESILIENCE Command Center:** `http://127.0.0.1:8086`
- **HashiCorp Nomad UI:** `http://127.0.0.1:4646`
- **Buildbot CI/CD:** `http://127.0.0.1:8010`
- **Prometheus:** `http://127.0.0.1:9090`
- **Grafana:** `http://127.0.0.1:3001`
- **Private OCI Registry:** `https://127.0.0.1:5000`

---

## 8. Screenshots

| Overview & Live Topology | Real-Time Failure Banner |
| :---: | :---: |
| ![Overview Live Topology](docs/screenshots/01-overview-live-topology.png) | ![Real-Time Failure Banner](docs/screenshots/02-realtime-failure-banner.png) |

| Real-Time Recovery | Live Topology State Transition |
| :---: | :---: |
| ![Real-Time Recovered](docs/screenshots/03-realtime-recovered.png) | ![Topology Restarting](docs/screenshots/04-topology-restarting-failed.png) |

| Buildbot 18-Stage Pipeline | Grype Security Gate |
| :---: | :---: |
| ![Buildbot Pipelines](docs/screenshots/05-buildbot-pipelines.png) | ![Grype Security](docs/screenshots/06-grype-security.png) |

| Deployments & Rollback | Grafana Operations Dashboard |
| :---: | :---: |
| ![Deployments](docs/screenshots/07-deployments-rollback.png) | ![Grafana Dashboard](docs/screenshots/08-grafana-dashboard.png) |

---

## 9. Known Limitations

- **Single-Node Laboratory:** All services run on a single WSL2 host; this demonstrates container/task self-healing and rolling updates rather than multi-node hardware high availability.
- **Controlled Scaling:** Backend scaling (`2 → 3 → 2`) is operator-triggered via Nomad rather than an automatic metric-driven autoscaler.
- **Single SQLite Writer:** `resilience-cd-history` runs as a single writer allocation to preserve SQLite consistency; brief `/readyz` `503` degradation occurs during history container restarts while data remains persisted on the mounted volume.
