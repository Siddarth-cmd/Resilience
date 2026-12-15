# Resilience evidence checklist

## Phase 7 · Kubernetes deployment

Phase 7 is BLOCKED on local image import. Docker Desktop Kubernetes v1.36.1 is Ready. All lab objects passed server-side dry run and were applied in resilience. PVC Bound, 128 MiB. Reader RBAC verified: namespace pods list yes, delete no, other namespace list no. Two backend pods, one history and one frontend cannot start: ErrImageNeverPull. Codex Docker pipe denied. See KUBERNETES_GUIDE.md and evidence/phase-07. Phase 8 is NOT STARTED.

## Phase 6 closure · 5 December 2026

VERIFIED and COMPLETE. The host runner reported runtime isolation and UID checks, eight HTTP 200s, ten-page navigation, and successful readback of the isolated SQLite row after backend restart and UI reconnection. Host-reported exit code 0. See docs/evidence/phase-06/container-smoke.txt.

## Host evidence and Phase 2 capture list

The user supplied textual PowerShell evidence for Git hash and work-tree checks, Docker client/server, image pull and hello-world, WSL mode and the two Jenkins port candidates. No screenshots were supplied. Defer Task Manager virtualization and refreshed RAM evidence. Capture project-root git status, the directory listing, pip check and npm dependency output for the Phase 2 record. Avoid unrelated user-profile repository contents.

## Phase 1 · Screenshots to capture

Use ordinary Windows PowerShell in the Resilience directory. Save screenshots locally as you capture them. Hide account identifiers if visible. Exclude credentials and unrelated process details.

1. **Host capacity** · Open Task Manager → Performance → CPU and capture logical processors and the Virtualization row. Open Memory and capture total and available RAM. Capture the C: capacity using `Get-PSDrive -Name C | Format-List Name,Used,Free`.
2. **Initial development tools** · Capture successful output from `git --version`, the Git hash smoke probe in [Commands](COMMANDS.md), `python --version`, `python -m pip --version`, `node --version` and `npm.cmd --version`.
3. **Candidate port inventory** · Capture the filtered port and process-owner results and both excluded-range outputs from [Commands](COMMANDS.md). If the filtered query returns no listeners, keep the explicit no-match line in frame.
4. **Container readiness follow-up** · Capture the Docker Desktop engine status or `docker version` with both Client and Server, plus `docker compose version`, `wsl --status` and `wsl --list --verbose`. If any command fails, capture its exact error for diagnosis.

Audit observations are recorded in [Test results](TEST_RESULTS.md). Screenshot capture is pending.


## Phase 3 · Backend development

Start Uvicorn using COMMANDS.md. Capture the terminal showing the listener, then capture /docs, /healthz, /api/version, /metrics after requesting /healthz, and /api/kubernetes/pods with KUBERNETES_API_URL unset. Use http://127.0.0.1:8000 as the base. The evidence directory contains actual command output. Screenshots remain pending.

## Phase 4 · Actual browser evidence

The phase-04 directory contains Overview in both themes, all other pages, collapsed navigation, 1024/768/390 px layouts, disconnected and reconnected states, a proxied health response, and the captured production build output. webkit-final.txt records the successful browser check. Earlier failed runs remain available alongside it.

## Phase 5

See evidence/phase-05 for JUnit XML, coverage, build, failure-gate and browser output and actual screenshots.

Phase 6 evidence/phase-06 holds environment, engine and build diagnostics, Compose config and Linux wheel resolution. Collect the outstanding build, image size, UID, health, dashboard, proxy, logs, stats and restart/persistence outputs using DOCKER_GUIDE.md.

## Phase 6 host follow-up · 5 December 2026

Host builds, non-root identities, healthy containers and proxy recovery are verified by user-supplied PowerShell evidence. Codex independently verified containerized WebKit navigation and eight proxy responses on port 8082. Remaining: runtime isolation inspection, browser disconnect/reconnect and an isolated SQLite row across restart. See docs/evidence/phase-06/host-verification.md.



## Alternative stack migration batch 1

Baseline preservation verified. Phase 2 blocked pending host Ubuntu WSL2 inventory and guest checks. See [environment assessment and commands](ALTERNATIVE_ENVIRONMENT.md) and [baseline record](LEGACY_BASELINE.md).

## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.
