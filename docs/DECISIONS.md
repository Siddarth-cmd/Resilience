# Resilience decisions

## Phase 7 · Kubernetes deployment

Phase 7 is BLOCKED on local image import. Docker Desktop Kubernetes v1.36.1 is Ready. All lab objects passed server-side dry run and were applied in resilience. PVC Bound, 128 MiB. Reader RBAC verified: namespace pods list yes, delete no, other namespace list no. Two backend pods, one history and one frontend cannot start: ErrImageNeverPull. Codex Docker pipe denied. See KUBERNETES_GUIDE.md and evidence/phase-07. Phase 8 is NOT STARTED.

## Phase 6 closure · 5 December 2026

VERIFIED and COMPLETE. The host runner reported runtime isolation and UID checks, eight HTTP 200s, ten-page navigation, and successful readback of the isolated SQLite row after backend restart and UI reconnection. Host-reported exit code 0. See docs/evidence/phase-06/container-smoke.txt.

## Phase 2 decisions

The authoritative project is C:\Users\LENOVO\OneDrive\Documents\Desktop\Resilience. All seven prior records existed there. The ancestor user-profile repository explained the earlier positive host work-tree check. Initialize an independent main branch at the requested project root to isolate its history. Reserve 8081 as the Jenkins candidate unless PID 8920 is later confirmed suitable. Leave that process untouched. Use exact frontend dependencies and a Windows Python lock. Defer infrastructure manifests and operational routes to their assigned phases.

## Phase 1 · 4 December 2026 IST

- **Use the installed development runtimes.** Python 3.14.6 ran in isolation and Node 24.12.0 with npm 11.6.2 completed an offline smoke test. Validate app dependency pins against those runtimes in the appropriate phases.
- **Resolve Git and port visibility at the Windows terminal.** Git returned permission errors in this session and native listener enumeration was denied. The ordinary terminal results determine whether setup fixes are necessary.
- **Start with native development, then add Linux containers as needed.** Docker Desktop is already installed. Verify engine startup and WSL availability before running container workloads.
- **Start the cluster small.** On this 15.71 GiB host, the initial cluster sizing proposal is two CPUs and about 3 GiB when sufficient host memory is available. Reassess after measuring the cluster, Jenkins, and monitoring together.
- **Use versioned container distributions for supporting tools.** Select and pin Jenkins, Trivy, Prometheus and Grafana in their corresponding phases. Keep the development tools and service ports local. Confirm actual port availability before committing to a mapping.


## Phase 3 · Backend development

Use the pinned HTTPX and Prometheus clients. Keep upstream raw documents, credentials, logs and event messages out of the API. Allow browser reads from the two local frontend origins. Bind the native API to loopback. Preserve unknown values as null. Process-local last-success timestamps reset after restart. Recovery duration and pipeline stage history await genuine evidence.

## Phase 4 · Frontend workspace

Use locally bundled Geist variable fonts and Lucide React for the specified typography and icons. Playwright Core is a development dependency for browser smoke checks and screenshots. Chart code is loaded on demand to reduce initial script size. Configure VITE_GRAFANA_URL only for an existing HTTP(S) destination. Keep SQLite shared history, transient Kubernetes observations and the Starlette HTTPX warning on their previously assigned roadmap. Live external sources remain deferred.

Phase 5 isolates test dependencies and SQLite. WebKit is the validated real browser. httpx2 is test-only.

Phase 6 pins base manifest digests, uses a runtime-only Python lock and publishes only frontend loopback port 8082. Keep the backend single-instance until shared persistence is implemented.



## Alternative stack migration batch 1

Baseline preservation verified. Phase 2 blocked pending host Ubuntu WSL2 inventory and guest checks. See [environment assessment and commands](ALTERNATIVE_ENVIRONMENT.md) and [baseline record](LEGACY_BASELINE.md).

## Migration Phase 2 closure · 2026-12-06

VERIFIED from manual host evidence. The reviewed guest.txt transcript records Ubuntu 24.04.5 LTS x86_64, kernel 6.18.33.2-microsoft-standard-WSL2, lenovo UID/GID 1000, systemd services, cgroup v2, user namespaces, HTTP 200 and repository/home access. Guest memory was 7.6 GiB total and 5.7 GiB available with 2 GiB swap. Physical host headroom was about 51 GB. The user separately confirmed sudo -v, sudo whoami (root) and apt update. System Python was present. Application runtimes and regressions are Phase 3 checks.

Codex read docs/evidence/migration/phase-02/guest.txt (SHA-256 1c76d07eeb09fd04f9162b7d04614be7a7a02d4be72fcc78ce5014285bbb31fb). Its independent wsl.exe -d Ubuntu-24.04 -- id probe returned Wsl/E_ACCESSDENIED. Phase 3 host execution is pending. The selected destination is /home/lenovo/projects/resilience, following the latest request; Windows remains the source until cutover is verified. Phase 4 awaits Phase 3 acceptance.
