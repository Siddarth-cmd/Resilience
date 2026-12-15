import { useEffect, useState, type ReactNode } from "react";
import {
  Activity,
  Box,
  Boxes,
  ChevronDown,
  ChevronRight,
  Command,
  FlaskConical,
  GitBranch,
  Layers,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  RefreshCw,
  Search,
  Server,
  Settings,
  Shield,
  Sun,
  TriangleAlert,
  Radio,
  Clock,
  Lock,
  Network,
} from "lucide-react";
import { lazy, Suspense } from "react";
import {
  useData,
  type Key,
  type Envelope,
  type History,
  type Row,
} from "./api";
import { Badge, Dialog, Empty, Grid, Panel, fmt, time, title } from "./ui";
import { useLiveCommandCenter } from "./realtime";
import { TopologyMap } from "./topology";
import { GlobalIncidentBanner, LiveIncidentPanel } from "./incidents_live";
const Chart = lazy(() => import("./chart"));
const nav = [
  ["Workspace", ["Overview", "Services", "Workloads"]],
  ["Delivery", ["Pipelines", "Deployments", "Security"]],
  ["Observability", ["Monitoring", "Incidents"]],
  ["Laboratory", ["Recovery Lab"]],
  ["Preferences", ["Settings"]],
] as const;
const pages = nav.flatMap(([, items]) => [...items] as string[]);
const icons = [
  LayoutDashboard,
  Server,
  Boxes,
  GitBranch,
  Layers,
  Shield,
  Activity,
  TriangleAlert,
  FlaskConical,
  Settings,
];
const descriptions = [
  "Health, readiness, Nomad orchestration, Buildbot CI and security gate status.",
  "Service availability and the read-only sources behind each observation.",
  "HashiCorp Nomad nodes, jobs and Podman allocations.",
  "Buildbot CI/CD pipeline executions triggered from Mercurial.",
  "Approved OCI registry releases and Nomad deployment history.",
  "Anchore Grype vulnerability scans and fail-closed policy evaluation.",
  "Timestamped Prometheus metrics for the local application.",
  "Recorded operational incidents and pipeline failure evidence.",
  "Controlled experiments for observing Nomad and Podman recovery.",
  "Local workspace preferences, changeset identity and connection details.",
];
const route = () => {
  const p = decodeURIComponent(location.hash.slice(1));
  return pages.includes(p) ? p : "Overview";
};
function pref(key: string, fallback: string) {
  try {
    return localStorage.getItem("resilience." + key) ?? fallback;
  } catch {
    return fallback;
  }
}
function save(key: string, v: string) {
  try {
    localStorage.setItem("resilience." + key, v);
  } catch {
    /* Storage may be disabled. */
  }
}
function Mark() {
  return (
    <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#849BEB" />
      <path d="M6 22 13 8h7l-7 14zm12-7h5l4 9h-6z" fill="#101113" />
    </svg>
  );
}
const experiments = [
  [
    "Allocation replacement",
    "Observe Nomad rescheduling after a Podman allocation stops.",
    "Two healthy backend allocations and an approved CLI stop.",
    "Nomad schedules a replacement Podman allocation.",
    "Allocation IDs, timestamps and request results.",
  ],
  [
    "Health check recovery",
    "Measure container recovery after a failed HTTP health check.",
    "A lab-only failing readiness check.",
    "Nomad restarts the unhealthy task.",
    "Restart count and allocation events.",
  ],
  [
    "Allocation scaling",
    "Measure convergence on a new desired backend count.",
    "Capacity for an additional Podman allocation.",
    "The new allocation count becomes healthy.",
    "Desired and running counts before and after.",
  ],
  [
    "Rolling update",
    "Observe availability during an immutable digest upgrade.",
    "Two security-approved OCI image digests.",
    "Ready replacements progressively serve traffic.",
    "Changeset IDs, digests and smoke results.",
  ],
  [
    "Failed rollout rollback",
    "Restore a verified revision after rollout failure.",
    "A known-good digest and an unhealthy release.",
    "The deployment workflow restores the recorded revision.",
    "Rollout failure, restored digest and smoke results.",
  ],
];
export default function App() {
  const [page, go] = useState(route),
    [theme, setTheme] = useState(() =>
      pref("theme", "dark") === "light" ? "light" : "dark",
    ),
    [interval, intervalSet] = useState(() => {
      const n = Number(pref("interval", "30"));
      return [0, 15, 30, 60].includes(n) ? n : 30;
    }),
    [collapsed, collapse] = useState(
      () => pref("collapsed", "false") === "true",
    ),
    [mobile, mob] = useState(false),
    [dialog, dlg] = useState(""),
    [query, q] = useState(""),
    [tab, tabSet] = useState<"allocations" | "jobs" | "nodes">("allocations"),
    [severity, sev] = useState("All"),
    [incidentStatus, statusSet] = useState("All"),
    [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);
  const { state, busy, refresh } = useData(interval);
  const live = useLiveCommandCenter();
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    save("theme", theme);
  }, [theme]);
  useEffect(() => save("interval", String(interval)), [interval]);
  useEffect(() => save("collapsed", String(collapsed)), [collapsed]);
  function navigate(p: string) {
    location.hash = encodeURIComponent(p);
    go(p);
    dlg("");
    mob(false);
  }
  useEffect(() => {
    const hash = () => go(route()),
      keys = (e: KeyboardEvent) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
          e.preventDefault();
          q("");
          dlg((d) => (d === "search" ? "" : "search"));
        }
        if (e.key === "Escape") mob(false);
      };
    window.addEventListener("hashchange", hash);
    window.addEventListener("keydown", keys);
    return () => {
      window.removeEventListener("hashchange", hash);
      window.removeEventListener("keydown", keys);
    };
  }, []);
  const connected = state.health?.error
    ? "disconnected"
    : state.health?.value
      ? "connected"
      : "unknown";
  function guard(k: Key, body: () => ReactNode) {
    const s = state[k];
    if (!s) return <Empty name="Loading observation…" />;
    return (
      <>
        {s.error && (
          <div className="warning" role="status">
            {s.value ? "Stale observation" : "Data unavailable"} · {s.error}{" "}
            <button onClick={refresh}>Retry</button>
          </div>
        )}
        {s.value && body()}
      </>
    );
  }
  function source<T>(
    k: Key,
    e: Envelope<T> | undefined,
    label: string,
    render: (v: T) => ReactNode,
  ) {
    return guard(k, () =>
      e?.data != null ? (
        render(e.data)
      ) : (
        <Empty
          name={
            label +
            (e?.availability === "not_configured"
              ? " integration not configured."
              : " integration unavailable.")
          }
          detail={e?.reason ?? ""}
        />
      ),
    );
  }
  const services = state.services?.value ?? [],
    serviceTable = (full: boolean) => (
      <Grid
        rows={services.map((s) => ({
          ...s,
          configuration:
            s.id === "backend"
              ? "Native"
              : s.status === "not_configured"
                ? "Not configured"
                : s.status === "unknown"
                  ? "Unknown"
                  : "Configured",
        }))}
        columns={
          full
            ? ["id", "status", "configuration", "updated_at", "reason"]
            : ["id", "status", "updated_at"]
        }
        filter={full}
      />
    );
  const hist = (k: "deployments" | "incidents", short = false) =>
    guard(k, () => {
      const records = state[k]?.value ?? [];
      const rows = records
        .filter(
          (r) =>
            k !== "incidents" ||
            short ||
            incidentStatus === "All" ||
            r.status === incidentStatus,
        )
        .map((r: History) => ({ ...r, ...r.metadata }));
      return (
        <>
          {!short && k === "incidents" && records.length > 0 && (
            <select
              aria-label="Incident status"
              value={incidentStatus}
              onChange={(e) => statusSet(e.target.value)}
            >
              {["All", ...new Set(records.map((r) => r.status))].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          )}
          <Grid
            rows={short ? rows.slice(0, 3) : rows}
            columns={[
              "resource",
              "timestamp",
              "status",
              "source",
              ...["version", "commit", "recovery_duration"].filter((c) =>
                rows.some((r) => c in r),
              ),
            ]}
            empty={"No " + k + " recorded"}
            filter={!short}
          />
        </>
      );
    });
  const monitoring = () =>
    source("monitoring", state.monitoring?.value, "Monitoring", (data) => {
      const m = data as Record<string, unknown>;
      const chartMetrics: Record<string, { value: number | null; unit: string; sampled_at: string | null }> = {};
      if (m.request_rate && typeof m.request_rate === "object") {
        chartMetrics.request_rate = m.request_rate as { value: number | null; unit: string; sampled_at: string | null };
      }
      if (m.error_rate && typeof m.error_rate === "object") {
        chartMetrics.error_rate = m.error_rate as { value: number | null; unit: string; sampled_at: string | null };
      }
      const targets = Array.isArray(m.targets) ? (m.targets as Row[]) : [];
      const alerts = Array.isArray(m.alerts) ? (m.alerts as Row[]) : [];
      return (
        <>
          <Suspense fallback={<Empty name="Loading chart…" />}>
            <Chart metrics={chartMetrics} />
          </Suspense>
          {targets.length > 0 && (
            <>
              <h3>Prometheus Scrape Targets</h3>
              <Grid rows={targets} columns={["job", "instance", "allocation", "health", "lastScrape"]} />
            </>
          )}
          {alerts.length > 0 && (
            <>
              <h3>Prometheus Alert Rules</h3>
              <Grid rows={alerts} columns={["name", "severity", "state", "summary"]} />
            </>
          )}
          <small className="note">Live Prometheus telemetry (10s scrape interval).</small>
        </>
      );
    });

  const nomadData = state.nomad?.value?.data;
  const buildbotLatest = state.pipeline?.value?.data?.latest as Row | undefined;
  const secLatest = state.security?.value?.data?.latest;
  const regData = state.registry?.value?.data;

  const facts = [
    ["Application health", state.health?.value?.status, Activity],
    ["Backend readiness", state.ready?.value?.status, Radio],
    ["App version", state.version?.value?.version, GitBranch],
    [
      "Integrations",
      state.services?.value
        ? services.filter((s) => s.id !== "backend" && s.status === "available")
            .length +
          " / " +
          services.filter((s) => s.id !== "backend").length
        : undefined,
      Network,
    ],
  ] as const;
  function body() {
    switch (page) {
      case "Overview":
        return (
          <>
            <div className="strip">
              {facts.map(([name, value, Icon], i) => (
                <div key={name}>
                  <small>
                    <Icon size={14} />
                    {name}
                  </small>
                  <strong>{value ? title(value) : "—"}</strong>
                  <small>
                    {state[
                      (["health", "ready", "version", "services"] as const)[i]
                    ]?.error
                      ? "Stale or unavailable"
                      : [
                          "FastAPI process",
                          "History store",
                          "Build metadata",
                          "Available sources",
                        ][i]}
                  </small>
                </div>
              ))}
            </div>
            <Panel name="Live Infrastructure Topology">
              <TopologyMap topology={live.topology} />
            </Panel>
            <Panel name="Cluster & Delivery Summary">
              <Grid
                rows={[
                  {
                    metric: "Nomad node",
                    value: nomadData?.nodes?.[0]
                      ? `${String((nomadData.nodes[0] as Row).name)} (${String((nomadData.nodes[0] as Row).status)})`
                      : "Unavailable",
                  },
                  {
                    metric: "Active CD allocations",
                    value: nomadData
                      ? `${String(nomadData.cd_running_count ?? nomadData.allocations.filter((a) => a.client_status === "running").length)} running (${String(nomadData.cd_backend_replicas ?? 0)} backend replicas)`
                      : "Unavailable",
                  },
                  {
                    metric: "Phase 5 baseline allocations",
                    value: nomadData
                      ? `${String(nomadData.baseline_running_count ?? 0)} running (isolated baseline)`
                      : "Unavailable",
                  },
                  {
                    metric: "Latest Buildbot build",
                    value: buildbotLatest
                      ? `#${String(buildbotLatest.number)} · ${String(buildbotLatest.status)}`
                      : "Unavailable",
                  },
                  {
                    metric: "Latest security gate",
                    value: secLatest?.aggregate
                      ? `${secLatest.build} · ${String((secLatest.aggregate as Row).decision)}`
                      : "Unavailable",
                  },
                  {
                    metric: "Latest approved release",
                    value: regData?.approved_releases?.[0]
                      ? `Build #${String((regData.approved_releases[0] as Row).buildnumber)} · ${String((regData.approved_releases[0] as Row).revision).slice(0, 12)}`
                      : "Unavailable",
                  },
                  {
                    metric: "Latest deployed revision",
                    value: regData?.latest_deployed
                      ? `Build #${String((regData.latest_deployed as Row).buildnumber)} · ${String((regData.latest_deployed as Row).revision).slice(0, 12)}`
                      : "None",
                  },
                ]}
                columns={["metric", "value"]}
              />
            </Panel>
            <Panel
              name="Service health"
              action={
                <button onClick={() => navigate("Services")}>
                  View services <ChevronRight size={13} />
                </button>
              }
            >
              {guard("services", () => serviceTable(false))}
            </Panel>
            <div className="pair">
              <Panel name="Request activity">{monitoring()}</Panel>
              <Panel name="Recent incidents">{hist("incidents", true)}</Panel>
            </div>
            <Panel name="Recent deployments">{hist("deployments", true)}</Panel>
          </>
        );
      case "Services":
        return (
          <Panel name="Service inventory">
            {guard("services", () => serviceTable(true))}
          </Panel>
        );
      case "Workloads":
        return (
          <>
            <div className="tabs">
              {(["allocations", "jobs", "nodes"] as const).map((k, i) => (
                <button
                  aria-pressed={tab === k}
                  key={k}
                  onClick={() => tabSet(k)}
                >
                  {["Allocations", "Jobs", "Nodes"][i]}
                </button>
              ))}
            </div>
            <Panel name="HashiCorp Nomad resources">
              {source("nomad", state.nomad?.value, "Nomad", (data) => (
                <Grid
                  key={tab}
                  rows={
                    tab === "allocations"
                      ? data.allocations.map((a) => ({
                          id: a.id,
                          environment: a.environment ?? "cd",
                          job_id: a.job_id,
                          task_group: a.task_group,
                          client_status: a.client_status,
                          desired_status: a.desired_status,
                          node_name: a.node_name,
                        }))
                      : tab === "jobs"
                        ? data.jobs
                        : data.nodes
                  }
                  columns={
                    tab === "allocations"
                      ? [
                          "id",
                          "environment",
                          "job_id",
                          "task_group",
                          "client_status",
                          "desired_status",
                          "node_name",
                        ]
                      : tab === "jobs"
                        ? ["id", "type", "status"]
                        : ["id", "name", "datacenter", "status", "eligibility"]
                  }
                />
              ))}
            </Panel>
          </>
        );
      case "Pipelines":
        return (
          <>
            <Panel name="Buildbot CI/CD executions">
              {source("pipeline", state.pipeline?.value, "Buildbot", (v) => (
                <Grid
                  rows={v.builds}
                  columns={[
                    "number",
                    "status",
                    "duration_seconds",
                    "revision",
                    "state_string",
                  ]}
                />
              ))}
            </Panel>
            {Array.isArray(buildbotLatest?.steps) && (
              <Panel name={`Latest build stages (#${String(buildbotLatest.number)})`}>
                <Grid
                  rows={buildbotLatest.steps as Row[]}
                  columns={["number", "name", "status"]}
                />
              </Panel>
            )}
          </>
        );
      case "Deployments":
        return (
          <>
            <Panel name="Release state & rollback lifecycle" action={<Lock size={15} />}>
              {source("registry", state.registry?.value, "Registry", (r) => {
                const rs = (r.release_state ?? null) as Row | null;
                const lkg = (rs?.last_known_good ?? null) as Row | null;
                const rb = (rs?.rolled_back_release ?? null) as Row | null;
                const failed = (rs?.failed_deployment ?? null) as Row | null;
                const histRows = ((rs?.history as Row[] | undefined) ?? [])
                  .slice()
                  .reverse()
                  .slice(0, 12)
                  .map((h) => ({
                    event: String(h.event ?? "—"),
                    build: String(h.buildnumber ?? h.restored_build ?? "—"),
                    revision: String(h.revision ?? h.restored_revision ?? "—").slice(0, 12),
                    duration:
                      h.rollback_duration_ms != null
                        ? `${h.rollback_duration_ms} ms`
                        : h.deploy_seconds != null
                          ? `${h.deploy_seconds} s`
                          : "—",
                    timestamp: String(h.timestamp ?? "—"),
                  }));
                return (
                  <>
                    <p>
                      Status: <strong>{String(rs?.current_status ?? "UNKNOWN")}</strong>
                      {lkg ? ` · LKG Build #${String(lkg.buildnumber)} (${String(lkg.revision).slice(0, 12)})` : ""}
                      {failed ? ` · Last failed: Build #${String(failed.buildnumber)}` : ""}
                      {rb ? ` · Last rollback: Build #${String(rb.restored_build)} (${String(rb.rollback_duration_ms)} ms)` : ""}
                      {" · CLI/CD-only"}
                    </p>
                    <Grid
                      rows={histRows}
                      columns={["event", "build", "revision", "duration", "timestamp"]}
                      empty="No release lifecycle events recorded yet"
                    />
                  </>
                );
              })}
            </Panel>
            <Panel name="Approved & deployed releases">
              {source("registry", state.registry?.value, "Registry", (r) => (
                <Grid
                  rows={r.approved_releases.map((rel) => ({
                    buildnumber: rel.buildnumber,
                    release_status: rel.release_status,
                    revision: rel.revision,
                    backend_digest: (rel.backend as Row | undefined)?.manifest_digest,
                    frontend_digest: (rel.frontend as Row | undefined)?.manifest_digest,
                  }))}
                  columns={[
                    "buildnumber",
                    "release_status",
                    "revision",
                    "backend_digest",
                    "frontend_digest",
                  ]}
                  empty="No approved releases recorded"
                />
              ))}
            </Panel>
            <Panel name="Persisted deployment history">{hist("deployments")}</Panel>
          </>
        );
      case "Incidents":
        return (
          <>
            <Panel name="Live Incident Timeline & Persisted Evidence">
              <LiveIncidentPanel
                incidents={live.incidents}
                selectedId={selectedIncidentId}
                onSelect={setSelectedIncidentId}
              />
            </Panel>
            <Panel name="Recorded SQLite Incident History">
              {hist("incidents")}
            </Panel>
          </>
        );
      case "Security":
        return (
          <Panel name="Grype vulnerability report">
            {source("security", state.security?.value, "Grype", (s) => {
              const latest = s.latest;
              const findings = latest?.findings ?? [];
              const agg = latest?.aggregate as Row | undefined;
              const b6Back = s.baseline_build6?.backend as Row | undefined;
              const b6Front = s.baseline_build6?.frontend as Row | undefined;
              return (
                <>
                  <p>
                    Latest: {latest?.build ?? "None"} · Gate{" "}
                    {title(String(agg?.decision ?? "unknown"))} · Historical
                    Build #6 baseline:{" "}
                    {String(b6Back?.blocking_count ?? "—")} backend /{" "}
                    {String(b6Front?.blocking_count ?? "—")} frontend Crit+High
                    (BLOCKED)
                  </p>
                  <label>
                    Severity{" "}
                    <select
                      value={severity}
                      onChange={(e) => sev(e.target.value)}
                    >
                      {[
                        "All",
                        ...new Set(findings.map((r) => String(r.severity))),
                      ].map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </label>
                  <Grid
                    rows={findings.filter(
                      (r) => severity === "All" || r.severity === severity,
                    )}
                    columns={[
                      "image",
                      "vulnerability_id",
                      "package",
                      "version",
                      "severity",
                    ]}
                    empty="No matching findings"
                  />
                </>
              );
            })}
          </Panel>
        );
      case "Monitoring": {
        let url;
        try {
          url = new URL(import.meta.env.VITE_GRAFANA_URL);
        } catch {}
        return (
          <Panel
            name="Request and error rates"
            action={
              url &&
              ["http:", "https:"].includes(url.protocol) &&
              !url.username &&
              !url.password ? (
                <a href={url.href}>Open Grafana</a>
              ) : null
            }
          >
            {monitoring()}
          </Panel>
        );
      }
      case "Recovery Lab":
        return (
          <>
            <Panel name="Live Infrastructure Topology" action={<Lock size={15} />}>
              <TopologyMap topology={live.topology} />
            </Panel>
            <Panel name="Live Incident Timeline & Recovery Telemetry" action={<Lock size={15} />}>
              <LiveIncidentPanel
                incidents={live.incidents}
                selectedId={selectedIncidentId}
                onSelect={setSelectedIncidentId}
              />
            </Panel>
            <Panel name="Nomad allocation topology" action={<Lock size={15} />}>
              {source("nomad", state.nomad?.value, "Nomad", (data) => (
                <div className="topology">
                  {data.allocations.length ? (
                    data.allocations.map((a) => (
                      <div key={String(a.id)}>
                        <Box size={18} />
                        <strong>{fmt(a.job_id)}</strong>
                        <Badge value={String(a.client_status ?? "unknown")} />
                        <ul>
                          <li>Alloc {String(a.id)}</li>
                          <li>Group {String(a.task_group)}</li>
                        </ul>
                      </div>
                    ))
                  ) : (
                    <Empty name="No allocations observed" />
                  )}
                </div>
              ))}
            </Panel>
            <Panel name="Verified recovery experiments" action={<Lock size={15} />}>
              {source("recovery", state.recovery?.value, "Recovery", (r) => {
                const exps = r.experiments ?? [];
                const rows = exps.map((e) => ({
                  id: String(e.id ?? "—"),
                  title: String(e.title ?? "—"),
                  target_job: String(e.target_job ?? "—"),
                  status: String(e.status ?? "unknown"),
                  metric:
                    e.total_recovery_ms != null
                      ? `${e.total_recovery_ms} ms recovery`
                      : e.replacement_ms != null
                        ? `${e.replacement_ms} ms replacement`
                        : e.scale_out_ms != null
                          ? `${e.scale_out_ms} ms out / ${e.scale_in_ms} ms in`
                          : e.reconnect_ms != null
                            ? `${e.reconnect_ms} ms reconnect (baseline ${e.phase4_baseline_reconnect_ms} ms)`
                            : "—",
                  verified_at: String(e.verified_at ?? "—"),
                }));
                return (
                  <>
                    <p>
                      Phase 4 UI reconnection baseline:{" "}
                      {String(r.baseline_reconnect_ms ?? 30066.72)} ms · All
                      experiments executed via allowlisted CLI runner (
                      <code>scripts/run-recovery-experiment.sh</code>).
                    </p>
                    <Grid
                      rows={rows}
                      columns={[
                        "id",
                        "title",
                        "target_job",
                        "status",
                        "metric",
                        "verified_at",
                      ]}
                      empty="No recovery experiments recorded"
                    />
                  </>
                );
              })}
            </Panel>
            <Panel name="Recovery experiments">
              {experiments.map(([n, obj, pre, expected, evidence]) => (
                <details key={n}>
                  <summary>
                    <FlaskConical size={16} />
                    {n}
                    <span>CLI only</span>
                  </summary>
                  <dl>
                    {[
                      ["Objective", obj],
                      ["Preconditions", pre],
                      ["Expected behavior", expected],
                      ["Evidence", evidence],
                      ["Observed results", "Verified in Phase 12 (see Verified recovery experiments above)."],
                    ].map(([k, v]) => (
                      <div key={k}>
                        <dt>{k}</dt>
                        <dd>{v}</dd>
                      </div>
                    ))}
                  </dl>
                </details>
              ))}
            </Panel>
          </>
        );
      default:
        return (
          <>
            <Panel name="Display preferences">
              <label className="setting">
                Appearance
                <select
                  value={theme}
                  onChange={(e) => setTheme(e.target.value)}
                >
                  <option value="dark">Dark</option>
                  <option value="light">Light</option>
                </select>
              </label>
              <label className="setting">
                Refresh interval
                <select
                  value={interval}
                  onChange={(e) => intervalSet(+e.target.value)}
                >
                  {[0, 15, 30, 60].map((v) => (
                    <option key={v} value={v}>
                      {v ? v + " seconds" : "Manual"}
                    </option>
                  ))}
                </select>
              </label>
              <div className="setting">
                API connectivity
                <Badge value={connected} />
              </div>
              <div className="setting">
                Application version
                <span>{state.version?.value?.version ?? "Unavailable"}</span>
              </div>
              <div className="setting">
                Mercurial changeset
                <span>{state.version?.value?.commit ?? "Unavailable"}</span>
              </div>
            </Panel>
            <Panel name="Integration status">
              {guard("services", () => serviceTable(false))}
            </Panel>
          </>
        );
    }
  }
  const group = nav.find(([, items]) =>
    (items as readonly string[]).includes(page),
  )?.[0];
  return (
    <div
      className={
        "shell " +
        (collapsed ? "collapsed " : "") +
        (mobile ? "mobile-open" : "")
      }
    >
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip navigation
      </a>
      {mobile && (
        <button
          aria-label="Close navigation"
          className="scrim"
          onClick={() => mob(false)}
        />
      )}
      <aside>
        <div className="brand">
          <Mark />
          <b>Resilience</b>
        </div>
        <button
          className="workspace"
          aria-label="Local workspace menu"
          onClick={() => dlg("workspace")}
        >
          <Box size={17} />
          <span>Local Lab</span>
          <ChevronDown size={14} />
        </button>
        <nav>
          {nav.map(([g, items]) => (
            <section key={g}>
              <small>{g}</small>
              {items.map((p) => {
                const Icon = icons[pages.indexOf(p)];
                return (
                  <button
                    key={p}
                    title={p}
                    aria-label={p}
                    aria-current={page === p ? "page" : undefined}
                    onClick={() => navigate(p)}
                  >
                    <Icon size={16} />
                    <span>{p}</span>
                  </button>
                );
              })}
            </section>
          ))}
        </nav>
        <button
          className="collapse-nav"
          aria-label="Toggle sidebar"
          onClick={() => collapse(!collapsed)}
        >
          <PanelLeftClose size={16} />
          <span>Collapse sidebar</span>
        </button>
      </aside>
      <main id="main" tabIndex={-1}>
        <header className="top">
          <button
            className="hamb"
            aria-label="Open navigation"
            onClick={() => mob(true)}
          >
            <Menu size={18} />
          </button>
          <span>
            {group} <ChevronRight size={12} /> <b>{page}</b>
          </span>
          <div>
            <button
              aria-label="Search workspace"
              onClick={() => {
                q("");
                dlg("search");
              }}
            >
              <Search size={14} />
              <kbd>Ctrl K</kbd>
            </button>
            <button
              aria-label="Switch theme"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            </button>
          </div>
        </header>
        <div className="content">
          <div className="context">
            <span>
              <Box size={13} /> Local Lab
            </span>
            <Badge value={connected} />
          </div>
          <div className="heading">
            <div>
              <h1>{page}</h1>
              <p>{descriptions[pages.indexOf(page)]}</p>
            </div>
            <button className="refresh" onClick={refresh} disabled={busy}>
              <RefreshCw size={14} />
              {busy ? "Updating" : "Refresh"}
            </button>
          </div>
          <div className="stamp">
            <Clock size={12} /> Last health refresh · {time(state.health?.time)}
          </div>
          {connected === "disconnected" && (
            <div role="alert" className="warning">
              Backend disconnected. Previous observations may be stale.{" "}
              <button onClick={refresh}>Retry</button>
            </div>
          )}
          <GlobalIncidentBanner
            incidents={live.incidents}
            streamStatus={live.streamStatus}
            replayedCount={live.replayedCount}
            onOpenIncident={(id) => {
              setSelectedIncidentId(id);
              navigate("Recovery Lab");
            }}
          />
          {body()}
        </div>
      </main>
      {dialog && (
        <Dialog
          name={dialog === "search" ? "Search workspace" : "Local workspace"}
          close={() => dlg("")}
        >
          {dialog === "search" ? (
            <>
              <label className="search">
                <Command size={15} />
                <input
                  autoFocus
                  placeholder="Find a page…"
                  aria-label="Find a page"
                  value={query}
                  onChange={(e) => q(e.target.value)}
                  onKeyDown={(e) => {
                    const first = pages.find((p) =>
                      p.toLowerCase().includes(query.toLowerCase()),
                    );
                    if (e.key === "Enter" && first) navigate(first);
                  }}
                />
              </label>
              {pages
                .filter((p) => p.toLowerCase().includes(query.toLowerCase()))
                .map((p) => (
                  <button
                    className="choice"
                    key={p}
                    onClick={() => navigate(p)}
                  >
                    {p}
                    <ChevronRight size={14} />
                  </button>
                ))}
            </>
          ) : (
            <>
              <p>Local Lab · Native development</p>
              <button onClick={() => navigate("Settings")}>
                Workspace settings
              </button>
            </>
          )}
        </Dialog>
      )}
    </div>
  );
}
