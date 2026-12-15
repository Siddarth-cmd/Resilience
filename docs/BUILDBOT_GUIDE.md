# RESILIENCE — Buildbot Continuous Integration Guide

## Overview

Resilience uses **Buildbot 4.3.0** (master + worker) in a dedicated Python 3.12 virtual environment (`~/.local/share/resilience-buildbot/venv`) to automate testing and rootless Podman OCI image builds on every Mercurial changeset pushed to `/home/lenovo/repos/resilience`.

## Architecture & Security Controls

- **Isolated Environment:** Buildbot runs in `~/.local/share/resilience-buildbot/venv` (separate from the Python 3.14 application `.venv`).
- **Loopback-Only Bindings:**
  - Web UI / REST API: `http://127.0.0.1:8010` (`UserPasswordAuth` + `RolesFromUsername` restricting control endpoints to `resilience-admin`).
  - Worker PB Protocol: `tcp:9989:interface=127.0.0.1`.
- **Credentials:** Worker and UI passwords are generated at runtime into `~/.local/share/resilience-buildbot/secrets/` (`0700` dir, `0600` files) and are never stored in Mercurial.
- **Isolated Checkouts:** `steps.Mercurial(mode="full", method="fresh")` clones into `~/.local/share/resilience-buildbot/worker/resilience-ci/build`, never modifying `/home/lenovo/projects/resilience`.

## 11-Stage CI Pipeline

1. **Mercurial source checkout** (`HgPoller` -> `SingleBranchScheduler` -> isolated `steps.Mercurial`)
2. **Dependency restoration** (Python 3.14 `.ci-venv` + `requirements-test.lock` and `npm ci`)
3. **Backend lint** (`ruff check backend/app tests/backend`)
4. **Backend unit and integration tests** (`pytest tests/backend --cov=backend/app`)
5. **Frontend lint** (`npm --prefix frontend run lint`)
6. **TypeScript verification** (`npm --prefix frontend run typecheck`)
7. **Frontend unit tests** (`npm --prefix frontend test`)
8. **Production frontend build** (`npm --prefix frontend run build`)
9. **Podman backend OCI image build** (`podman --remote=false build --format oci`)
10. **Podman frontend OCI image build** (`podman --remote=false build --format oci`)
11. **Archive test results and build metadata** (`~/.local/share/resilience-buildbot/artifacts/build-<n>/`)

Every mandatory stage sets `haltOnFailure=True`, preventing downstream image builds when any lint, typecheck, or test gate fails.

## Commands

```bash
# Start Buildbot master and worker
./scripts/start-buildbot.sh

# Verify Buildbot master, worker, builds, and artifacts
./scripts/smoke-buildbot.sh

# Stop Buildbot master and worker
./scripts/stop-buildbot.sh
```
