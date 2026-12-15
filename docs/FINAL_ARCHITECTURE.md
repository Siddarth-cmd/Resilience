# RESILIENCE Final Infrastructure Architecture

## 1. Platform & Stack Summary

- **Host & OS:** Windows 11 + WSL2 (`Ubuntu 24.04.5 LTS`), `systemd` enabled.
- **Source Control:** Mercurial `6.7.2` (`/home/lenovo/projects/resilience` -> private `/home/lenovo/repos/resilience`, Author: `Siddarth N`).
- **Container Runtime:** Rootless Podman `4.9.3` with `crun 1.14.1`, Netavark, and Aardvark DNS.
- **Orchestrator:** HashiCorp Nomad `2.1.1` + `nomad-driver-podman 0.6.6` (`http://127.0.0.1:4646`), enforcing namespace ACLs (`reader` / `deployer`) and application-level CD job allowlists.
- **CI/CD:** Buildbot `4.3.0` + `buildbot-worker 4.3.0` (`http://127.0.0.1:8010`), `HgPoller`-triggered 18-stage pipeline with isolated worker checkouts and lockfile-pinned Python `3.14.6` / Node.js `24.12.0` checks.
- **Security Gate:** Grype `0.122.1` (Schema `v6.1.10`) fail-closed gate blocking Critical/High CVEs, stale DBs (>168h), missing/corrupt reports, and image ID mismatches.
- **Private OCI Registry:** CNCF Distribution (`docker.io/library/registry:2`) on `https://127.0.0.1:5000` with local CA TLS, bcrypt htpasswd auth, and `@sha256` manifest digest pinning.
- **Application Containers:**
  - Backend & History: Chainguard Wolfi distroless Python `3.15.2` (UID `10001`, read-only rootfs, `cap_drop = ["ALL"]`, `no-new-privileges`).
  - Frontend: Patched `nginx-unprivileged:alpine-slim` (UID `101`, read-only rootfs with tmpfs `/tmp`, `/var/cache/nginx`, `/var/run`).
- **Observability:** Prometheus (`127.0.0.1:9090`), Grafana `13.0.2` (`127.0.0.1:3001`), and read-only telemetry collector (`127.0.0.1:9105/metrics` + sanitized `snapshot.json`).
- **Active Environments (Isolated):**
  - Phase 4 Podman baseline: `http://127.0.0.1:8084` (`resilience-phase4-net`, `resilience-phase4-history`)
  - Phase 5 Nomad baseline: `http://127.0.0.1:8085` (`resilience-phase5-net`, `resilience-phase5-history`)
  - Phase 9–14 Active CD Stack: `http://127.0.0.1:8086` (`resilience-phase9-net`, `resilience-phase9-history`, 1 `resilience-cd-history` single-writer + 2 `resilience-cd-backend` + 1 `resilience-cd-frontend`)

## 2. Prohibited Tools Confirmation

Zero active dependencies on Git, Docker Engine, Docker Compose, Kubernetes, Minikube, or Jenkins in the RESILIENCE pipeline.
