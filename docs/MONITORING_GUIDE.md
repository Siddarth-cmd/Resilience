# RESILIENCE Continuous Monitoring Guide (Phase 11)

## 1. Architecture Overview

Phase 11 deploys continuous observability for the active Phase 9/10 Continuous Deployment (CD) stack (`resilience-cd-history`, `resilience-cd-backend`, `resilience-cd-frontend` on `http://127.0.0.1:8086`) using rootless Podman:

- **Prometheus (`resilience-prometheus`)**: Bound to `127.0.0.1:9090` (`--network host`), pinned by SHA-256 digest (`docker.io/prom/prometheus@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06`), persistent TSDB volume `resilience-phase11-prometheus` (7-day / 512MB retention).
- **Grafana (`resilience-grafana`)**: Bound to `127.0.0.1:3001` (`*:3000` was already occupied on the host), pinned by SHA-256 digest (`docker.io/grafana/grafana-oss@sha256:5dad0df181cb644a14e13617b913b261a54f7d4fd4510721dba420929f35bea2`), persistent state volume `resilience-phase11-grafana`.
- **Telemetry Collector (`infra/collector/collector.py`)**:
  - Discovers active `resilience-cd-backend` allocations dynamically from Nomad and writes `/etc/prometheus/targets/cd-targets.json` (`~/.local/share/resilience-collector/cd-targets.json`) so Prometheus scrapes each backend replica individually by allocation label.
  - Exposes `http://127.0.0.1:9105/metrics` with Nomad CD/baseline allocation counts, container CPU/memory stats (`podman stats`), and collector health.
  - Publishes Prometheus target, alert rule, and resource summaries into `snapshot.json` (`prometheus` section) for read-only consumption by `/api/monitoring/summary`.

## 2. Security & Resource Hardening

- **Loopback-only binding**: Prometheus (`127.0.0.1:9090`), Grafana (`127.0.0.1:3001`), and the collector exporter (`127.0.0.1:9105`) are bound strictly to localhost.
- **Container hardening**: Both containers run with `--cap-drop=all`, `--security-opt=no-new-privileges`, `--memory 256m`, `--cpus 1`, and `--pids-limit 64`.
- **Grafana authentication**: Anonymous access is disabled (`GF_AUTH_ANONYMOUS_ENABLED=false`). Admin user is `resilience-admin` with a generated password stored locally at `~/.local/share/resilience-monitoring/grafana.pass` (`0600`), never committed to Mercurial.

## 3. Alert Rules

Defined in [alerts.yml](file:///home/lenovo/projects/resilience/infra/monitoring/prometheus/alerts.yml):

1. `ResilienceBackendTargetDown` (critical): A `resilience-cd-backend` target `up == 0` for 30s.
2. `ResilienceBackendReplicasDegraded` (warning): Fewer than 2 healthy `resilience-cd-backend` replicas for 30s.
3. `ResilienceHistoryUnavailable` (critical): `resilience-cd-history` not running in Nomad for 30s.
4. `ResilienceElevatedHttpErrorRate` (warning): 5xx error ratio above 5% over 2m.
5. `ResilienceElevatedLatencyP95` (warning): 95th-percentile HTTP latency above 0.5s over 2m.
6. `ResilienceStaleTelemetryCollector` (warning): Collector scrape down for 30s.

## 4. Provisioned Grafana Dashboard

- Datasource: [prometheus.yml](file:///home/lenovo/projects/resilience/infra/monitoring/grafana/provisioning/datasources/prometheus.yml) (`http://127.0.0.1:9090`)
- Dashboard: [resilience-operations.json](file:///home/lenovo/projects/resilience/infra/monitoring/grafana/provisioning/dashboards/resilience-operations.json) (`uid: resilience-ops`, title: `RESILIENCE CD Operations`)

## 5. Lifecycle & Verification Commands

```bash
./scripts/start-monitoring.sh   # Starts collector, resilience-prometheus, resilience-grafana
./scripts/smoke-monitoring.sh   # Verifies readiness, auth, target discovery, metric delta, alert rules, restart persistence
./scripts/stop-monitoring.sh    # Stops monitoring containers cleanly while preserving volumes
```
