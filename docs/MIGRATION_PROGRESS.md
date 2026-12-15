# Migration progress

Phase 1 · Baseline preservation · VERIFIED. Archive, file manifest, baseline delta and legacy reference inventory verified. Authoritative workspace and cutover criteria documented in MIGRATION_PLAN.md. No new SCM repository created.

Phase 2 · Alternative environment setup · IN PROGRESS. Phases 3–15 · NOT STARTED.

## Alternative stack migration batch 1

Baseline preservation verified. Phase 2 blocked pending host Ubuntu WSL2 inventory and guest checks. See [environment assessment and commands](ALTERNATIVE_ENVIRONMENT.md) and [baseline record](LEGACY_BASELINE.md).

## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.


## Phase 3 verified on the Ubuntu host

PASS Phase 3
Author: Siddarth N
Application changeset: f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1
Files: 58
Private source: /home/lenovo/repos/resilience
Verified reader contents and history.
Authoritative workspace: /home/lenovo/projects/resilience

Phase 4 runtime results are recorded under docs/evidence/migration/phase-04.

## Phase 4 verified · 2026-12-06

PASS Phase 4 (Podman containerization)
Author: Siddarth N
Application changeset (embedded in images): f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1
Packaging changeset: e404fb36a11c99e07a6daebca721205fa62e165d (parent f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1, 12 files)
Backend/history image ID: 8436331860d462b14bc8eddfd651f03adde63fd9868e2668c6d06308cf216ba8
Frontend image ID: e1c7a8e4e932f9e56ecbc2ebb47c984426dafeaf51eda6d36957d168e6627960
Windows loopback 8084: GET /readyz -> ready; GET /api/version -> 0.0.0 / f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1
Evidence: docs/evidence/migration/phase-04/final-dbcedce9cd5447bdbd74ee1be474ee2c

## Phase 5 verified · 2026-12-06

PASS Phase 5 (HashiCorp Nomad + Podman orchestration)
Nomad: v2.1.1 (rootless single-node lab on 127.0.0.1:4646, ACLs enforced)
Driver: nomad-driver-podman v0.6.6 (rootless socket /run/user/1000/podman/podman.sock, driver.allowlist=podman)
Allocations: resilience-history (1), resilience-backend (2), resilience-frontend (1)
Windows loopback 8085: GET /readyz -> ready; GET /api/version -> 0.0.0 / f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1
Evidence: docs/evidence/migration/phase-05/

## Phase 6 verified · 2026-12-06

PASS Phase 6 (Buildbot 4.3.0 continuous integration)
Master & Worker: Buildbot 4.3.0 / buildbot-worker 4.3.0 (dedicated Python 3.12 venv, loopback 127.0.0.1:8010 & 9989)
Mercurial Integration: HgPoller on /home/lenovo/repos/resilience, isolated worker checkouts
Pipeline: 11 stages (checkout, deps, ruff, pytest 25 passed / 92% cov, oxlint, tsc, vitest 13 passed, vite build, Podman backend & frontend OCI builds, artifact archive)
Builds: Build #4 PASS (29s), Build #5 FAIL at Stage 4 failure-gate (downstream stages blocked), Build #6 PASS (26s)
Evidence: docs/evidence/migration/phase-06/

## Phase 7 verified · 2026-12-06

PASS Phase 7 (Grype security gate & Buildbot integration)
Grype: v0.122.1 (DB Schema v6.1.10, valid, 168h max age enforced)
Policy: Fail-closed (Critical/High block, DB freshness, report integrity, image ID match)
Build #6 real scan: Backend BLOCKED (12 Critical, 78 High; 53 unfixed in debian:12.15), Frontend BLOCKED (21 Critical, 73 High; alpine:3.24.2)
Gate tests: 7/7 controlled fixture tests passed (missing report, invalid JSON, stale DB, ID mismatch, High CVE block, clean pass, scanner error)
Buildbot: Extended with Stage 12 (DB readiness) and Stage 13 (Grype scan + fail-closed gate)
Evidence: docs/evidence/migration/phase-07/

## Phase 8 verified · 2026-12-06

PASS Phase 8 (Secure private OCI registry & Buildbot Stage 14 integration)
Registry: docker.io/library/registry:2 (rootless Podman on https://127.0.0.1:5000, local CA TLS + bcrypt htpasswd)
Application release status: BLOCKED (Build #6/#8/#9 images fail Phase 7 Critical/High gate; Stage 14 publication blocked)
Registry mechanics verified: TLS rejection without CA, HTTP 401/200 auth, blocked publication on vulnerable images, benign scratch OCI artifact scanned/pushed/pulled by @sha256 digest and persisted across registry restart
Evidence: docs/evidence/migration/phase-08/

## Phase 8.5 verified · 2026-12-06

PASS Phase 8.5 (Container security hardening, remediation & Buildbot release)
Changeset: 4ffba65a22912b963883e2610c18a0dc6b8c5f21
Backend: Chainguard Python 3.15.2 distroless (Wolfi) -> 0 Critical, 0 High (3 total: 1 Med, 1 Low, 1 Neg)
Frontend: nginxinc/nginx-unprivileged:alpine-slim + apk upgrade -> 0 Critical, 0 High (4 total: 4 Med)
Security gate fix: scan-images.sh archives both backend/frontend reports + aggregate-gate.json on failure
Buildbot Build #10: All 14 stages PASSED (91s); both images published to https://127.0.0.1:5000 and verified by @sha256 digest pull
Evidence: docs/evidence/migration/phase-08-remediation/ and docs/CONTAINER_SECURITY_REMEDIATION.md

## Phase 9 verified · 2026-12-06

PASS Phase 9 (Secure continuous deployment using Nomad)
Buildbot Build #15: All 18 stages PASSED (136s, commit-to-deployment)
Revision deployed: b4d2298e0fb4580e9ba599690b13d06b67d36c7c
Backend digest: sha256:3c6642c5340fe75be2c5e0eaaa2e0b8496d0394ab17f064e9303346022d96f10 (2 allocations)
Frontend digest: sha256:ab389e5ce3720580cd1ab534c2eaf843f4f7c3e84afc8240c04ccd71480dbb94 (1 allocation)
History writer: 1 allocation on resilience-phase9-history
Endpoint: http://127.0.0.1:8086 (Windows loopback /readyz & /api/version verified)
Failure gates: 6/6 verified (least-privilege deployer ACL, rejected release, incomplete pub, invalid digest, stale build, invalid jobspec)
Evidence: docs/evidence/migration/phase-09/

## Phase 10 verified · 2026-12-06

PASS Phase 10 (Real infrastructure dashboard integration)
Collector: infra/collector/collector.py (least-privilege read-only snapshot mounted at /telemetry:ro)
Backend: 17/17 pytest tests passed, ruff clean; read-only GET adapters for Nomad, Buildbot, Grype, Registry
Frontend: 13/13 Vitest tests passed, oxlint & tsc clean, Vite build 618ms; all 10 pages verified in Playwright WebKit on http://127.0.0.1:8086
Auto-deployed via Buildbot Build #18 (all 18 stages PASSED, revision 7c0c7b7bbcd9bd50e06aed0f898c34599cde559e)
Evidence: docs/evidence/migration/phase-10/ (10 page screenshots) and docs/DASHBOARD_INTEGRATION_GUIDE.md

## Phase 11 verified · 2026-12-06

PASS Phase 11 (Continuous monitoring using Prometheus and Grafana)
Pre-flight: Backend test count restored (20/20 pytest, 96% cov, ruff clean), CD vs Phase 5 baseline scope distinguished, deploy-release.sh CD job allowlist added, host ports/resources audited (port 3000 occupied -> Grafana bound to 127.0.0.1:3001)
Prometheus: Rootless Podman on http://127.0.0.1:9090 (pinned SHA-256, persistent volume resilience-phase11-prometheus, file_sd targeting both CD backend allocations + collector 127.0.0.1:9105/metrics)
Grafana: Rootless Podman on http://127.0.0.1:3001 (pinned SHA-256, persistent volume resilience-phase11-grafana, anonymous disabled, non-default admin resilience-admin, provisioned Prometheus datasource & resilience-ops dashboard)
Alerts: 6 alert rules loaded; ResilienceBackendTargetDown verified through pending (18s) -> firing (39s) -> resolved (6s)
Dashboard UI: Monitoring page updated with live Prometheus targets and alert rule states; frontend tests 13/13 passed
Evidence: docs/evidence/migration/phase-11/ and docs/MONITORING_GUIDE.md

## Phase 12 verified · 2026-12-06

PASS Phase 12 (Automated self-healing & controlled recovery experiments)
Nomad Hardening: Added bounded reschedule policies and check_restart on CD jobs; fixed resilience-cd-history health check path to /readyz
Recovery Framework: infra/recovery/runner.py + scripts/run-recovery-experiment.sh + scripts/smoke-recovery.sh (strictly allowlisted to resilience-cd-*, refuses Phase 5 baseline jobs)
Experiments (5/5 passed on http://127.0.0.1:8086):
- Exp 1 (Backend task failure): Same alloc 401275bb restarted in-place (0 -> 1, 25347.5 ms recovery, 24/24 requests ok)
- Exp 2 (Allocation replacement): 401275bb replaced by 4bd82219, Prometheus targets refreshed (28639.8 ms, shared history 200)
- Exp 3 (History service recovery): Observed /readyz 503 during outage, restarted (0 -> 1, 18923.3 ms), single-writer=1, SQLite marker persisted
- Exp 4 (Controlled scaling 2 -> 3 -> 2): Scale-out 17792.8 ms (3/3 Prometheus UP, 8/8 requests ok), scale-in 13695.8 ms
- Exp 5 (Browser recovery): Playwright WebKit detected disconnect in 123 ms, auto-reconnected in 32041 ms (vs Phase 4 baseline 30066.72 ms)
Dashboard & Tests: /api/recovery/summary added; Recovery Lab updated with live experiment evidence; 21/21 backend tests (96% cov, ruff clean); 13/13 frontend tests (oxlint, tsc, vite clean)
Baselines preserved: http://127.0.0.1:8084 (200) and http://127.0.0.1:8085 (200)
Evidence: docs/evidence/migration/phase-12/ and docs/SELF_HEALING_GUIDE.md

## Phase 13 verified · 2026-12-06

PASS Phase 13 (Rolling updates and secure automated rollback)
Release State: Durable atomic LKG tracking in ~/.local/share/resilience-nomad/release-state/state.json (infra/deployment/release_state.py)
Rolling Update: Nomad update stanzas (max_parallel=1, min_healthy_time=5s, healthy_deadline=90s, progress_deadline=120s) on CD jobs
Safe Rolling Update: Buildbot Build #29 (b44fc33446e7acc5aab9ea9b9cf5f6b57bb8b046) rolled out in 141.7s total (20201.5 ms rollout, min 1 healthy backend replica, 68 ok / 3 failed requests = 95.77% availability)
Controlled Failed Deploy & Auto-Rollback: Build #1029 (lab-fail-readiness) failed Nomad health check, triggered automatic rollback in 19064.6 ms restoring complete LKG Build #29 (b44fc33446e7acc5aab9ea9b9cf5f6b57bb8b046, backend sha256:abc19b8b..., frontend sha256:eaa9190e...), 42 ok / 2 failed requests, SQLite history preserved
Dashboard UI: Deployments page updated with Release state & rollback lifecycle table (CLI/CD-only)
Evidence: docs/evidence/migration/phase-13/ and docs/ROLLBACK_GUIDE.md

## Phase 14 verified · 2026-12-06

PASS Phase 14 (Complete end-to-end system validation)
Acceptance Matrix: 36/36 checks PASSED (infra/validation/acceptance_36.py, scripts/verify-resilience.sh)
Backend & Runtime: 21/21 pytest passed (96% cov), ruff clean; Python 3.15.2 candidate OCI runtime verified
Frontend & UI: oxlint, tsc, vitest (13/13), vite build passed; 10/10 dashboard pages + mobile viewport verified in Playwright WebKit (0 console errors)
Browser Reconnection: Bounded exponential backoff (5s->10s->20s->30s) deployed in Build #30; disconnect 129 ms, auto-reconnect 36638 ms (documented against 30066.72 ms Phase 4 baseline)
Security (Build #30): Backend 0 Crit/High (3 total: 1 Med, 1 Low, 1 Neg); Frontend 0 Crit/High (4 total: 4 Med)
Lifecycle Scripts: scripts/{start,status,stop,verify}-resilience.sh + scripts/resilience.ps1
Windows Loopback: 8084, 8085, 8086, 9090, 3001 all HTTP 200
Docs & Evidence: docs/FINAL_VALIDATION.md, docs/OPERATIONS_GUIDE.md, docs/DEMONSTRATION_COMMANDS.md, docs/FINAL_ARCHITECTURE.md, docs/evidence/migration/phase-14/

## Phase 14.5 verified · 2026-12-06

PASS Phase 14.5 (Complete live demonstration, Grafana root-cause fix & video recording)
Live Demonstration: All 13 chapters executed live (startup, 10-page UI, Build #32 live CI/CD, Build #34 Stage 4 test failure & Build #35 fix, Build #6 vs #35 Grype gate, Podman/Nomad, Prometheus/Grafana, Exp 1 backend crash 21584.9 ms, Exp 3 history recovery 22980.6 ms, Exp 4 scaling 2->3->2, Exp 5/Phase 13 auto-rollback 13699.4 ms, Build #36 restoration)
Grafana Root-Cause Fix: Diagnosed 256m memory thrashing (46.6s SQLite lease/HTTP timeouts causing "failed to load its application files") in resilience-grafana; raised to 512m / 128 PIDs and set explicit GF_SERVER_DOMAIN=127.0.0.1 + GF_SERVER_ROOT_URL=http://127.0.0.1:3001 in scripts/start-monitoring.sh (changeset 148a9e31c5d7721082d941febd627f62877971cd, Build #37 18/18 stages PASSED)
Videos (1920x1080 H.264 30fps + AAC + mov_text + .srt/.vtt): RESILIENCE-Complete-Live-Demonstration.mp4 (466.08s), RESILIENCE-Lecturer-Demonstration.mp4 (345.01s), RESILIENCE-Error-Diagnosis-and-Recovery.mp4 (236.81s) in C:\Users\LENOVO\Documents\RESILIENCE-Live-Demonstration\

Phase 15 (Academic report preparation) · NOT STARTED (awaiting user approval).
