# RESILIENCE — Anchore Grype Vulnerability Scanning Guide

## Installation & Verification

- **Tool:** Anchore Grype `v0.122.1` (Syft `v1.57.2`, Supported DB Schema `6`)
- **Executable:** `~/.local/bin/grype` (verified against `grype_0.122.1_checksums.txt`)
- **Database:** `~/.cache/grype/db/6/vulnerability.db` (`Schema: v6.1.10`, `Status: valid`)
- **Max DB Age Policy:** `168` hours (7 days); stale or invalid DBs fail closed.

## Scanning OCI Images Without Docker Engine

`scripts/scan-images.sh` verifies each Podman image ID before and after scanning, exports an OCI archive (`podman --remote=false save --format oci-archive`), and scans `oci-archive:<tar>` with Grype to produce JSON (`*-grype.json`), table (`*-grype.txt`), and gate evaluation (`*-gate.json`) reports.

## Commands

```bash
# Update and verify Grype vulnerability database
grype db update
grype db status

# Scan backend and frontend images against fail-closed policy
./scripts/scan-images.sh docs/evidence/migration/phase-07/manual-scan \
  localhost/resilience-backend:ci-0d39b0b7b024-b6 \
  localhost/resilience-frontend:ci-0d39b0b7b024-b6

# Run Phase 7 gate verification suite (real scan + 7 fail-closed fixture tests)
./scripts/smoke-grype.sh
```

## Build #10 Remediated Baseline

- **Backend** (`cgr.dev/chainguard/python:latest` distroless `Python 3.15.2`, Wolfi): `3` findings (`0` Critical, `0` High, `1` Medium, `1` Low, `1` Negligible). **APPROVED**.
- **Frontend** (`nginxinc/nginx-unprivileged:alpine-slim` + `apk upgrade --no-cache`, Alpine `3.24.4`): `4` findings (`0` Critical, `0` High, `4` Medium). **APPROVED**.
