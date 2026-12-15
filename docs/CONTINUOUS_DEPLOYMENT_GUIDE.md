# RESILIENCE — Phase 9 Continuous Deployment Guide

## Architecture

Buildbot automates deployment of security-approved OCI releases from the authenticated private registry (`https://127.0.0.1:5000`) to HashiCorp Nomad (`http://127.0.0.1:4646`) using immutable `@sha256:...` manifest digests.

- **Deployment Environment:** Dedicated isolated Phase 9 stack (`resilience-cd-history`, `resilience-cd-backend` x2, `resilience-cd-frontend`) on `resilience-phase9-net` (`--internal`), persistent volume `resilience-phase9-history`, and loopback port `127.0.0.1:8086` (preserving Phase 4 on `8084` and Phase 5 on `8085`).
- **Least-Privilege Authorization:** Buildbot authenticates to Nomad using `~/.local/share/resilience-nomad/acl/deployer.token` (`resilience-deployer` policy: `namespace "default" write`, `node read`). Management and operator tokens are never used by Buildbot or mounted into application containers.
- **Serialization & Stale-Build Protection:** `scripts/deploy-release.sh` acquires `flock` on `~/.local/share/resilience-nomad/deploy.lock` and rejects any build older than `~/.local/share/resilience-nomad/last-deployed-build.json`.

## Pipeline Stages (15–18+)

- **Stage 15:** `infra/deployment/validate_release.py` (verifies `PUBLISHED` status, changeset, `APPROVED` security gates, DB freshness `<= 168h`, Grype report hashes, OCI revisions, and registry manifest `HEAD` checks).
- **Stage 16:** `infra/deployment/render_jobs.py` + `nomad job validate` (renders digest-pinned HCL specs).
- **Stage 17:** `nomad job plan` (dry-run scheduling verification).
- **Stage 18:** `scripts/deploy-release.sh` (serialized `nomad job run`, allocation health & HTTP `/readyz` + `/api/version` verification on both backend allocations and `127.0.0.1:8086`, and deployment metadata archival).
