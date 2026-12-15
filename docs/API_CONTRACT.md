# Backend HTTP contract

Base URL is http://127.0.0.1:8000. Open /docs for interactive examples and /openapi.json for the machine-readable field schemas. All operational routes are GET. Timestamps use ISO 8601 with an offset.

- /healthz and /api/health return process status and updated_at.
- /readyz returns ready (200) when SQLite can acquire a write transaction and read the event schema, or unready (503). Optional sources are independent.
- /api/version returns version, nullable commit and updated_at. APP_VERSION defaults to 0.0.0. Supply GIT_COMMIT_SHA at build or launch.
- /api/services returns service IDs, status, reason and observation time. It probes one representative endpoint per optional integration.
- /api/kubernetes/pods returns names, phases, creation times, container images and nullable ready/restart counts. /api/kubernetes/deployments returns namespace deployments, UID, resource version, replica counts and images. /api/kubernetes/events returns event UID, resource, reason, type and time.
- /api/pipelines returns the latest configured job build, duration in milliseconds, status and nullable commit.
- /api/security/latest returns the Trivy scan timestamp when supplied, severity counts and vulnerability IDs, packages and severities. Gate status stays not_evaluated until the pipeline publishes its policy decision.
- /api/monitoring/summary returns request and server-error rates from Prometheus over five minutes, each with value, unit and sample time. Missing samples have null values. CPU, memory and uptime percentages have no Phase 3 source.
- /api/deployments and /api/incidents return newest-first stored observations. Empty arrays mean no records. Optional limit defaults to 100 and accepts 1 through 500. Records contain id, event_type, timestamp, source, resource, status and metadata.
- /metrics exposes Prometheus text with a completed-request counter, duration histogram in seconds, uptime in seconds and build metadata. The scrape reflects requests completed before collection.

## Optional integration envelope

The Kubernetes, pipeline, scan and monitoring routes return integration, configured, availability, updated_at, last_success_at, reason and data. An available response carries typed data. A not_configured or unavailable response carries null data and a reason with HTTP 200. Last success is process-local and per endpoint. A successful empty list is a real observation. HTTP 422 indicates invalid query input. Unexpected handler errors return a generic 500.

## Server-side configuration

Set environment variables in the launch shell. Optional sources are disabled when their primary variable is absent. The repository template lists example service addresses and is not loaded automatically.

- Kubernetes uses KUBERNETES_API_URL, KUBERNETES_NAMESPACE (default resilience), optional KUBERNETES_TOKEN_FILE and KUBERNETES_CA_FILE. Use namespace read-only RBAC.
- Jenkins uses JENKINS_URL and JENKINS_JOB (one simple job name), with optional paired JENKINS_USER and JENKINS_TOKEN.
- Prometheus uses PROMETHEUS_URL. Use a dedicated lab Prometheus or scope its scrape targets to this application. 
- Trivy reads the local JSON file named by TRIVY_REPORT_PATH, up to 16 MiB.
- RESILIENCE_DB_PATH overrides the default .resilience/history.sqlite3. Keep the native backend single-instance until shared persistence is implemented.

## Phase 4 · Frontend workspace

The browser uses relative URLs and reads all twelve JSON resources through the Vite proxy. Each resource keeps its own last success, fetch error and refresh timestamp. A later failed refresh leaves the previous observation marked stale. Polling includes dashboard requests in backend metrics. The Jenkins contract supplies one latest build and no stage observations. Monitoring buffers at most 60 distinct timestamps locally. Historical release and incident detail fields depend on stored metadata.
