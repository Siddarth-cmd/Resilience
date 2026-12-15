# RESILIENCE — HashiCorp Nomad & Podman Lab Guide

## Overview

Resilience is orchestrated in a dedicated single-node HashiCorp Nomad laboratory running rootlessly under user `lenovo` (`UID 1000`) on `Ubuntu-24.04` (WSL2), using the official `nomad-driver-podman` task driver (`v0.6.6`) against the rootless Podman API socket (`unix:///run/user/1000/podman/podman.sock`).

> **Scope note:** This single-node laboratory is designed for local DevSecOps verification and academic demonstration, not production high availability.

## Installed Versions & Checksum Verification

- **Nomad:** `v2.1.1` (`~/.local/bin/nomad`), verified against official `nomad_2.1.1_SHA256SUMS`.
- **Podman Task Driver:** `nomad-driver-podman v0.6.6` (`~/.local/share/resilience-nomad/plugins/nomad-driver-podman`), verified against official `nomad-driver-podman_0.6.6_SHA256SUMS`.
- **Driver Allowlist:** `client.options["driver.allowlist"] = "podman"` (Docker, `exec`, and `raw_exec` are disabled).

## Topology & Security Controls

- **Nomad HTTP / RPC / Serf:** Bound to `127.0.0.1:4646`, `4647`, `4648` with ACLs enabled (`acl.enabled = true`). Unauthenticated API calls are rejected (`403 Permission denied`).
- **Credentials:** Management and operator tokens are stored outside the repository under `~/.local/share/resilience-nomad/acl/` (`0700` dir, `0600` files). The history authentication token is stored at `~/.local/share/resilience-nomad/secrets/history-token` (`0400`, owned by container UID `10001:10001` via `podman unshare`) and mounted read-only at `/run/secrets/history-token`.
- **Private Network:** `resilience-phase5-net` (internal Netavark bridge + Aardvark DNS).
- **Persistent Storage:** `resilience-phase5-history` Podman volume mounted at `/data` in `resilience-history` only (single SQLite writer).
- **Workloads:**
  - `resilience-history` (`count = 1`, UID `10001`, `readonly_rootfs = true`, `cap_drop = ["ALL"]`, `no-new-privileges`)
  - `resilience-backend` (`count = 2`, UID `10001`, `readonly_rootfs = true`, `cap_drop = ["ALL"]`, `no-new-privileges`, both talking to `http://resilience-history:8000`)
  - `resilience-frontend` (`count = 1`, UID `101`, `readonly_rootfs = true`, `cap_drop = ["ALL"]`, `no-new-privileges`, published on `127.0.0.1:8085->8080`)

## Commands

```bash
# Start Nomad lab, Podman socket, network, volume, secret, and ACLs
./scripts/start-nomad.sh

# Deploy jobs (with operator token)
export NOMAD_ADDR=http://127.0.0.1:4646
export NOMAD_TOKEN=$(cat ~/.local/share/resilience-nomad/acl/operator.token)
nomad job validate infra/nomad/jobs/resilience-history.nomad.hcl
nomad job run infra/nomad/jobs/resilience-history.nomad.hcl
nomad job run infra/nomad/jobs/resilience-backend.nomad.hcl
nomad job run infra/nomad/jobs/resilience-frontend.nomad.hcl

# Verify cluster, services, dual-backend shared history, WebKit UI, and resource usage
./scripts/smoke-nomad.sh

# Stop Nomad lab
./scripts/stop-nomad.sh
```
