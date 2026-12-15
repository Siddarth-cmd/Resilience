# RESILIENCE — Phase 10 Real Infrastructure Dashboard Integration Guide

## Architecture & Read-Only Collector

Because `resilience-cd-backend` runs inside an isolated internal Podman network (`resilience-phase9-net`) with no access to host loopback management APIs or the Podman socket, a least-privilege host collector (`infra/collector/collector.py`) runs as `lenovo` (`UID 1000`) and writes a sanitized JSON snapshot every 10 seconds to `~/.local/share/resilience-collector/snapshot.json` (`0644`), mounted read-only into `resilience-cd-backend` at `/telemetry:ro` (`RESILIENCE_TELEMETRY_FILE=/telemetry/snapshot.json`).

- **Zero Secrets Exposed:** The collector authenticates to Nomad using `reader.token` (`resilience-reader` read-only policy) and to the private registry using `ca.crt` + `registry.pass`, stripping all credentials before writing `snapshot.json`.
- **Fail-Safe Unavailable States:** If any upstream source is unreachable or `snapshot.json` is missing/corrupt/oversized (`> 16 MiB`), `Sources.observe()` returns `availability: "unavailable"` with sanitized error reasons.

## Backend Endpoints (All Read-Only `GET`)

- `/api/health`, `/readyz`, `/api/version`, `/metrics`
- `/api/services` — Aggregates `backend`, `nomad`, `buildbot`, `grype`, `registry`, and `prometheus` (`not_configured` until Phase 11)
- `/api/nomad/workloads` — Nomad nodes, jobs, allocations, and service registrations
- `/api/pipelines` — Buildbot builds (`#18`..`#5` including historical failures) and stage results
- `/api/security/latest` — Grype scan reports (latest approved build + Build #6 baseline comparison)
- `/api/registry/latest` — Private OCI registry catalog, approved releases, and latest deployed digest
- `/api/deployments`, `/api/incidents` — SQLite history records
- `/api/monitoring/summary` — Prometheus summary (`not_configured` until Phase 11)

## Refresh & Theme Behavior

The React frontend polls every `30s` by default (configurable to `Manual`, `15s`, `30s`, `60s` on Settings) and supports Graphite Dark and Off-White Light themes, `Ctrl+K` quick navigation, and responsive mobile layout.
