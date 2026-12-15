# Resilience architecture

## Phase 7 · Kubernetes deployment

Phase 7 is BLOCKED on local image import. Docker Desktop Kubernetes v1.36.1 is Ready. All lab objects passed server-side dry run and were applied in resilience. PVC Bound, 128 MiB. Reader RBAC verified: namespace pods list yes, delete no, other namespace list no. Two backend pods, one history and one frontend cannot start: ErrImageNeverPull. Codex Docker pipe denied. See KUBERNETES_GUIDE.md and evidence/phase-07. Phase 8 is NOT STARTED.

## Phase 6 closure · 5 December 2026

VERIFIED and COMPLETE. The host runner reported runtime isolation and UID checks, eight HTTP 200s, ten-page navigation, and successful readback of the isolated SQLite row after backend restart and UI reconnection. Host-reported exit code 0. See docs/evidence/phase-06/container-smoke.txt.

## Phase 2 target architecture

This design guides subsequent phases. The foundation contains directory boundaries, configuration defaults and dependency manifests.

```mermaid
flowchart LR
  Git[GitHub] --> CI[Jenkins]
  CI --> Tests[Tests and image build]
  Tests --> Gate[Trivy policy gate]
  Gate --> Registry[Docker Hub]
  CI -->|approved branch and passing gate| K[Kubernetes rollout]
  Registry -->|immutable image| K
  Browser --> UI[React frontend]
  UI -->|same-origin API| API[FastAPI]
  API -->|namespace reads| K
  API -->|read-only build metadata| CI
  Gate --> Reports[Archived scan reports]
  Reports --> API
  K --> Collector[Event collector]
  Collector --> Store[Persistent event store]
  Store --> API
  Prom[Prometheus] -->|scrape| API
  Graf[Grafana] --> Prom
  API -->|monitoring queries| Prom
```

### Runtime and data ownership

The frontend polls typed API endpoints, displays sample times and distinguishes missing configuration from failed requests. FastAPI reports health, readiness, version and request metrics. It reads namespace-scoped pod, event and Deployment metadata. Metrics Server or an exporter supplies resource measurements when available. Jenkins supplies build metadata and archives real Trivy JSON. Store integration credentials on the server. Use timeouts and sanitize integration errors.

A single collector owns event ingestion and persistent SQLite writes on a lab volume. Deduplicate by source identity and event revision. API replicas read incident history through the collector's internal interface. Record recovery duration only when both failure and recovery were observed. Revisit storage before scaling the writer.

### Delivery and failure boundaries

A trusted Jenkins worker tests, builds and scans before publishing approved images by commit SHA. A dedicated deployment identity updates permitted resources in the local namespace. Record the previous revision, await rollout, smoke-test and restore that revision on failure. Kubernetes reconciles failed pods. A disabled-by-default Recovery Lab uses confirmed local CLI experiments in its dedicated namespace. Keep UI credentials read-only and reserve destructive actions for the local operator.

### Interface and configuration conventions

Use industrial minimalism, Geist Sans for labels and Geist Mono for versions, timestamps and measurements. Use compact navigation, restrained navy and charcoal surfaces, accessible status text and genuine measurements. Linear, Vercel, Grafana and Lens inform density and hierarchy. Show availability, source and last observation time.

Use snake_case for Python modules and JSON fields, PascalCase for React components, camelCase for TS values, kebab-case for Kubernetes names and uppercase environment variables. Prefix lab resources with resilience where ownership is ambiguous. Keep credentials outside Git. Browser-visible configuration may contain only public values. See the root environment template for local port choices.

## Phase 1 environment boundary

The named host workspace is the OneDrive Resilience directory. Native PowerShell is the proposed entry point for local Git and the application runtimes. The future Linux container layer depends on a reachable Docker Engine. Minikube with the Docker driver is the candidate for the local production-like environment.

The full application, deployment topology, communication flows and access boundaries are Phase 2 design work. Phase 1 verified host tooling only. See the [environment compatibility report](ENVIRONMENT.md) and [decisions](DECISIONS.md).


## Phase 3 · Backend development

The native API runs one Uvicorn worker. Typed read adapters call namespace-scoped Kubernetes APIs, the latest Jenkins build, Prometheus queries or a local Trivy file. SQLite records observed Deployment resource versions and Warning events during successful item parsing. Collection is request-driven and may miss changes between reads. Before running multiple replicas, deploy one writer and a shared history service backed by a persistent volume, or migrate all replicas to a shared transactional database. Independent per-pod SQLite files cannot provide coherent history.

## Phase 4 · Frontend workspace

The React workspace runs on loopback port 5173. Vite forwards /api, /readyz, /healthz and /metrics to FastAPI on loopback port 8000. Native development uses the existing restricted CORS configuration. Production hosting requires a same-origin reverse proxy for these paths. A shared polling hook runs bounded requests in batches, waits for completion before scheduling another batch, and cancels requests on teardown. Preferences use local browser storage. Recovery Lab has read-only workload data and educational experiment descriptions.

Phase 5 exercises native processes through the real proxy. Mocked external data exists only in tests. Trivy file reads run in a worker thread.

Phase 6 Compose specifies a loopback Nginx frontend, private backend DNS and a single-writer history volume. The runtime design and verification status are in [Docker guide](DOCKER_GUIDE.md).



## Alternative stack migration batch 1

Baseline preservation verified. Phase 2 blocked pending host Ubuntu WSL2 inventory and guest checks. See [environment assessment and commands](ALTERNATIVE_ENVIRONMENT.md) and [baseline record](LEGACY_BASELINE.md).
