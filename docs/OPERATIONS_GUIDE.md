# RESILIENCE Operations Guide

## 1. Consolidated Lifecycle Commands

All RESILIENCE services can be started, inspected, verified, and stopped idempotently without disturbing unrelated workloads:

```bash
./scripts/start-resilience.sh    # Dependency-ordered startup (Podman socket -> Registry -> Phase 4 -> Nomad -> Buildbot -> Monitoring)
./scripts/status-resilience.sh   # Read-only HTTP status check across all 9 endpoints
./scripts/verify-resilience.sh   # Full regression + 36-check end-to-end acceptance suite
./scripts/stop-resilience.sh     # Scoped shutdown preserving volumes, Hg repo, and approved images
```

Windows PowerShell wrapper:

```powershell
.\scripts\resilience.ps1 -Action start|status|verify|stop
```

## 2. Service Endpoints

- Main CD Application: `http://127.0.0.1:8086`
- Phase 5 Nomad Baseline: `http://127.0.0.1:8085`
- Phase 4 Podman Baseline: `http://127.0.0.1:8084`
- Nomad Management: `http://127.0.0.1:4646`
- Buildbot CI/CD: `http://127.0.0.1:8010`
- Private OCI Registry: `https://127.0.0.1:5000`
- Prometheus: `http://127.0.0.1:9090`
- Grafana (`resilience-admin`): `http://127.0.0.1:3001`
- Telemetry Collector: `http://127.0.0.1:9105/metrics`

## 3. Recovery & Rollback Operations (CLI-Only)

- Self-healing experiments (strictly allowlisted to `resilience-cd-*`): `./scripts/run-recovery-experiment.sh --experiment <1..5|all>`
- Manual authorized rollback to Last-Known-Good: `./scripts/rollback-release.sh --reason "<reason>"`
- Controlled failed-deployment & automatic rollback verification: `./scripts/smoke-rollback.sh`
