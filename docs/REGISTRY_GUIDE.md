# RESILIENCE — Secure Private OCI Container Registry Guide

## Registry Selection & Rationale

- **Selected Software:** CNCF Distribution (`docker.io/library/registry:2`, OCI Distribution Spec v2) deployed via rootless Podman.
- **Rationale:** Quay.io free-tier repositories cannot be assumed to support private storage, and external image publication is not authorized. A local TLS-authenticated OCI Distribution registry provides full OCI manifest/digest compatibility without external dependencies or Docker Engine.
- **Differences from Hosted Quay:** Local single-container storage (`resilience-phase8-registry` volume) with `htpasswd` bcrypt authentication and a local CA (`~/.local/share/resilience-registry/certs/ca.crt`) rather than multi-tenant hosted RBAC and web UI.

## Endpoint, TLS & Authentication

- **Endpoint:** `https://127.0.0.1:5000` (loopback-only).
- **TLS Trust:** Local CA installed at `~/.config/containers/certs.d/127.0.0.1:5000/ca.crt` (TLS verification is never disabled).
- **Authentication:** `htpasswd` bcrypt credentials (`resilience-ci`) stored outside the repository at `~/.local/share/resilience-registry/auth/` (`0700` dir, `0600` files).
- **Immutability:** `storage.delete.enabled: false` and `scripts/publish-registry.sh` rejects overwriting existing `ci-<short_rev>-b<num>` tags.

## Published Release (Build #10)

- **Backend:** `127.0.0.1:5000/resilience/resilience-backend:ci-4ffba65a2291-b10` (`sha256:96eddda2ec4981874b48991f2beef5943967d32444c36bc8688089de4c371a13`)
- **Frontend:** `127.0.0.1:5000/resilience/resilience-frontend:ci-4ffba65a2291-b10` (`sha256:b2378e42f869705850b07849ee522298ce2d9ce4f206928c2b21779a8c8e043b`)

## Commands

```bash
# Start private rootless OCI registry
./scripts/start-registry.sh

# Verify TLS, auth, blocked gate, push/pull by digest, and restart persistence
./scripts/smoke-registry.sh

# Stop private OCI registry
./scripts/stop-registry.sh
```
