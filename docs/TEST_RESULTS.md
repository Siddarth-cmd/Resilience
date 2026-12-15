# Resilience test results

## Phase 7 · Kubernetes deployment

Phase 7 is BLOCKED on local image import. Docker Desktop Kubernetes v1.36.1 is Ready. All lab objects passed server-side dry run and were applied in resilience. PVC Bound, 128 MiB. Reader RBAC verified: namespace pods list yes, delete no, other namespace list no. Two backend pods, one history and one frontend cannot start: ErrImageNeverPull. Codex Docker pipe denied. See KUBERNETES_GUIDE.md and evidence/phase-07. Phase 8 is NOT STARTED.

## Phase 6 closure · 5 December 2026

VERIFIED and COMPLETE. The host runner reported runtime isolation and UID checks, eight HTTP 200s, ten-page navigation, and successful readback of the isolated SQLite row after backend restart and UI reconnection. Host-reported exit code 0. See docs/evidence/phase-06/container-smoke.txt.

## Manual host results supplied before Phase 2

PASS · Git hash-object exit 0 and work-tree detection true. PASS · Docker Hub pull and hello-world execution on Docker 29.7.2 Linux server. PASS · WSL docker-desktop running with default version 2. Observed · Java PID 8920 on 8080 and no listener on 8081. NOT RUN in this update · refreshed RAM, Task Manager screenshot and excluded-range verification. Original Codex observations below remain historical.

## Phase 1 · Environment audit and setup

Executed 4 December 2026 IST. [Environment report](ENVIRONMENT.md) · [Command log](COMMANDS.md)

- **E01 PASS** · PowerShell listed the initially empty Resilience directory and found no local `.git` entry.
- **E02 PASS** · Git executable returned 2.53.0.windows.2.
- **E03 FAIL** · Git workspace/hash probes exited 128 with permission errors, including the post-grant project retry. Ordinary host-terminal behavior remains unverified.
- **E04 PASS** · Python 3.14.6, global pip 26.3 and isolated Python with venv pip 26.1.2, SSL and SQLite.
- **E05 PASS** · Node v24.12.0, npm 11.6.2, execution of a scratch npm script and offline lockfile generation on a dependency-free package. The exploratory `npm pkg get name` probe returned ENOENT before its scratch manifest existed. The subsequent functional smoke test passed.
- **E06 PASS** · Docker CLI 29.7.2, Compose v5.5.0 and context `desktop-linux`.
- **E07 FAIL** · Docker CLI could not connect to the Linux named pipe. Desktop status also could not be retrieved. No conclusion about the ordinary Windows terminal's engine access.
- **E08 PASS** · WSL package/kernel version probe.
- **E09 BLOCKED** · WSL status and distro enumeration returned `Wsl/E_ACCESSDENIED`. Virtualization runtime readiness remains unverified.
- **E10 PASS** · Java Temurin 25.0.5 and kubectl client v1.36.1.
- **E11 PASS** · Host build and edition ID, CPU model and logical count, RAM and disk snapshot collected with fallback APIs.
- **E12 BLOCKED** · Host TCP listener and excluded-port inventory unavailable. Confirm from Windows PowerShell.
- **E13 FAIL** · Minikube and Trivy commands were unavailable on PATH. Both are deferred to their implementation phases.
- **E14 BLOCKED** · Jenkins service query denied, the Jenkins CLI was absent from PATH, and container inventory was unavailable.
- **E15 BLOCKED** · WinGet alias detected but could not launch in this session.

Application tests, container workloads, cluster tests and final T01–T25 validation are **NOT RUN**.


## Phase 2 · Codex acceptance results

PASS · git rev-parse returned the named Resilience directory. Git status reported main with no commits and the expected untracked foundation. git ls-files returned no tracked files. Ignore checks matched .env, node_modules and .venv and excluded .env.example from the ignore match. The template contains only local settings.

PASS · Directory inventory includes the frontend, backend, tests, Docker, Kubernetes base and lab overlay, monitoring, security, scripts and evidence locations. Architecture, conventions and setup are documented.

PASS · Python 3.14.6 installed 24 locked distributions using Windows-compatible wheels. pip check found no broken requirements and all six direct imports passed. Reapplying the lock to the installed environment with --no-index succeeded.

PASS · Node 24.12.0 and npm 11.6.2 completed npm ci, importing React, React DOM, Recharts, Vite, React and Tailwind plugins, Vitest and TypeScript. npm ls --depth=0 succeeded. Application tests and builds await implementation.

## Phase 3 · Backend development

VERIFIED on Python 3.14.6. pip check reported no broken requirements. compileall succeeded. Pytest passed 3 tests with 0 failures and one Starlette HTTPX deprecation warning. Tests exercised a 503 readiness failure with healthy liveness, SQLite reopen and deduplication using an isolated fixture, bounded labels and sanitized integration failures. A cross-process client initially timed out. A same-process TCP client then verified all 16 URLs on a real Uvicorn socket, null data for all six unconfigured sources, and a health request counter increase from 0 to 1. External source connectivity and separate-process browser access remain unverified. See evidence/phase3-http.txt, evidence/phase3-loopback.txt and evidence/phase3-tests.txt.

## Phase 4 · Final verification

PASS · npm ci, npm ls --depth=0, TypeScript check and Vite production build. The separate-process direct and proxied HTTP checks passed. All twelve frontend JSON paths returned 200. The actual backend shutdown yielded 502 through the proxy and restart restored health.

PASS · WebKit 27.2 exercised all ten pages, both themes, reload persistence, desktop collapse, Ctrl+K and Enter, mobile navigation, and 1440/1024/768/390 px widths. The final run saw no connected-state console errors. It observed the disconnected alert and subsequent connected badge after restarting the real API. The desktop and mobile Overview screenshots were inspected.

Earlier diagnostics: Edge and headless Chromium failed during launch; the in-app browser timed out. One HTTP smoke attempt encountered an occupied port. The first WebKit run exposed a Tailwind class collision hiding the collapse button. The final WebKit run passed after renaming the class. External-source populated states await real integrations. Backend files were not changed.

## Phase 5 · VERIFIED

24 pytest and 13 Vitest cases passed, with zero failures and skips in the permanent suites. One real WebKit journey passed E01–E12. Backend statement coverage 220/240 (91.67%); frontend lines 185/221 (83.71%). Lint, pip check, syntax, types and production build passed. Isolated failure gate exited 1. Chromium closed and Edge timed out.

## Phase 6 · BLOCKED

Compose configuration passed. The registry supplied all three pinned base digests. Windows pip downloaded all 18 target-compatible Linux Python 3.14 runtime wheels. The build retry exited 1 with engine named-pipe access denied. Linux execution, image contents/size, actual health and UIDs, container proxy/UI, resource use, restart and persistence remain unverified. The native Phase 5 browser results apply only to native processes.

## Phase 6 host follow-up · 5 December 2026

Host builds, non-root identities, healthy containers and proxy recovery are verified by user-supplied PowerShell evidence. Codex independently verified containerized WebKit navigation and eight proxy responses on port 8082. Remaining: runtime isolation inspection, browser disconnect/reconnect and an isolated SQLite row across restart. See docs/evidence/phase-06/host-verification.md.



## Alternative stack migration batch 1

Baseline preservation verified. Phase 2 blocked pending host Ubuntu WSL2 inventory and guest checks. See [environment assessment and commands](ALTERNATIVE_ENVIRONMENT.md) and [baseline record](LEGACY_BASELINE.md).

## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.
