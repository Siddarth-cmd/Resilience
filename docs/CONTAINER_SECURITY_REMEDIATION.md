# RESILIENCE — Phase 8.5 Container Security Remediation

## 1. Original vs. Remediated Vulnerability Counts

| Image | Baseline (Build #6) | Remediated (Build #10) | Delta |
|---|---|---|---|
| **Backend** | `343` total (`12` Critical, `78` High, `148` Medium, `29` Low, `74` Negligible, `2` Unknown) | `3` total (`0` Critical, `0` High, `1` Medium, `1` Low, `1` Negligible) | **-90** Crit/High (`-100%`) |
| **Frontend** | `121` total (`21` Critical, `73` High, `22` Medium, `3` Low, `2` Unknown) | `4` total (`0` Critical, `0` High, `4` Medium) | **-94** Crit/High (`-100%`) |
| **Combined** | `464` total (`33` Critical, `151` High — `184` blocking) | `7` total (`0` Critical, `0` High — `0` blocking) | **-184** Crit/High (`-100%`) |

## 2. Base-Image Candidate Comparison

| Candidate | Distro | Size | Total Findings | Critical | High | Decision |
|---|---|---|---|---|---|---|
| `python:3.14.6-slim-bookworm` (baseline) | Debian 12.15 | 160 MB | 343 | 12 | 78 | Rejected (`53` unfixed/`wont-fix` Crit/High) |
| `python:3.14-slim-trixie` | Debian 13 | 124 MB | 230 | 0 | 83 | Rejected (`wont-fix` OS Highs in `gcc-14-base`, `ncurses`, `perl-base`, `util-linux`) |
| `python:3.14-alpine` (+ `apk upgrade`) | Alpine 3.24 | ~50 MB | 24 | 0 | 5 | Rejected (`sqlite-libs` & `python@3.14.10` Highs) |
| `cgr.dev/chainguard/python:latest` (`3.15.2`) | Wolfi 20230201 | 107.5 MB (final) | **3** | **0** | **0** | **Selected** (distroless, pinned digest) |
| `nginx-unprivileged:stable-alpine` (baseline) | Alpine 3.24.2 | 62.4 MB | 121 | 21 | 73 | Rejected (unpatched `curl`, `nginx`, `openssl`, `libxml2`) |
| `nginx-unprivileged:alpine-slim` (+ `apk upgrade`) | Alpine 3.24.4 | 29.9 MB (final) | **4** | **0** | **0** | **Selected** (minimal attack surface, pinned digest) |

## 3. Remediation & Gate Hardening Summary

- **Backend (`backend/Containerfile`):** Switched builder to `cgr.dev/chainguard/python:latest-dev@sha256:b00f13b4fa2adacf63ae845c9189b0d124577fb3e00fc90cbe0190bb6bd9f5c3` and distroless runtime to `cgr.dev/chainguard/python:latest@sha256:a60f60d6c19d4a9244ad739fbab8927df8f885a7779bfb160f842d7970a7a334` (`Python 3.15.2`), retaining `USER 10001:10001`, `/run/secrets/history-token`, `0755`/`0644` permissions, and `uvicorn` entrypoint compatibility.
- **Frontend (`frontend/Containerfile`):** Switched runtime to `docker.io/nginxinc/nginx-unprivileged:alpine-slim@sha256:a8cb0f33d51fa107c96fd2bd3a71aaf564ec131e9d2bdf8700944f0ed8b170d7` with `apk upgrade --no-cache` and cache cleanup, retaining `USER 101:101` and read-only Nginx reverse proxy config.
- **Security Gate (`scripts/scan-images.sh`):** Fixed the `set -e` short-circuit inside `scan_one` so **both** backend and frontend reports plus `aggregate-gate.json` are always archived even when one image fails the gate.

## 4. Buildbot Release & Registry Verification (Build #10)

- **Mercurial changeset:** `4ffba65a22912b963883e2610c18a0dc6b8c5f21`
- **Buildbot Build #10:** All 14 stages passed in `91s` (`25` backend tests `92%` cov, `13` frontend tests, `ruff`, `oxlint`, `tsc`, `vite build`, Podman builds, Grype DB check, dual-image Grype scans `APPROVED`, and authenticated registry push).
- **Published Backend:** `127.0.0.1:5000/resilience/resilience-backend:ci-4ffba65a2291-b10` (`sha256:96eddda2ec4981874b48991f2beef5943967d32444c36bc8688089de4c371a13`, `107,453,187` bytes, report SHA-256 `9b0d767bf39722c574d7c5ffd3e5e990db31cd26279b9c72a76649125b8526ad`).
- **Published Frontend:** `127.0.0.1:5000/resilience/resilience-frontend:ci-4ffba65a2291-b10` (`sha256:b2378e42f869705850b07849ee522298ce2d9ce4f206928c2b21779a8c8e043b`, `29,937,231` bytes, report SHA-256 `084a3084541bdd11db906192bf6963e1bf1a6d2e8c0371913a16d60cb3dcdbf4`).
- **Immutable tag & digest pull:** Verified `@sha256` pulls via authenticated TLS and confirmed overwrite rejection (`exit 10`).
