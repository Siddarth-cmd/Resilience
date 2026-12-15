import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Clock,
  Radio,
  Terminal,
  XCircle,
} from "lucide-react";
import type { LiveIncident, StreamStatus } from "./realtime";

function isActiveStatus(status: string): boolean {
  return [
    "RUNNING",
    "INJECTING",
    "DETECTED",
    "RECOVERING",
    "SCALING",
    "ROLLBACK_IN_PROGRESS",
  ].includes(status);
}

function useElapsedSeconds(startedAt: string, resolvedAt?: string | null) {
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (resolvedAt) return;
    const id = setInterval(() => setNowMs(Date.now()), 250);
    return () => clearInterval(id);
  }, [resolvedAt, startedAt]);

  const startMs = Date.parse(startedAt);
  const endMs = resolvedAt ? Date.parse(resolvedAt) : nowMs;
  if (Number.isNaN(startMs) || Number.isNaN(endMs)) return "0.0s";
  return `${Math.max(0, (endMs - startMs) / 1000).toFixed(1)}s`;
}

export function GlobalIncidentBanner({
  incidents,
  streamStatus,
  replayedCount,
  onOpenIncident,
}: {
  incidents: LiveIncident[];
  streamStatus: StreamStatus;
  replayedCount: number;
  onOpenIncident: (incidentId: string) => void;
}) {
  const active =
    incidents.find((i) => isActiveStatus(i.status)) ??
    incidents.find((i) => {
      if (!["FAILED", "INTERRUPTED", "REJECTED"].includes(i.status)) return false;
      const ageMs = Date.now() - Date.parse(i.updated_at);
      return ageMs < 120000;
    });

  const elapsed = useElapsedSeconds(
    active?.started_at ?? new Date().toISOString(),
    active?.resolved_at,
  );

  return (
    <div className="live-banners">
      <div className={`stream-pill stream-${streamStatus}`}>
        <Radio size={13} />
        <span>
          Event stream:{" "}
          {streamStatus === "live"
            ? "Live (SSE)"
            : streamStatus === "reconnecting"
              ? "Reconnecting (Polling fallback)"
              : "Connection lost — replaying missed events on reconnect"}
        </span>
        {replayedCount > 0 && (
          <small className="replayed-tag">Replayed {replayedCount} missed</small>
        )}
      </div>

      {active && (
        <div
          role="status"
          aria-live="polite"
          className={`global-incident-banner sev-${active.severity} st-${active.status.toLowerCase()}`}
        >
          <div className="gib-left">
            <AlertTriangle size={16} />
            <div>
              <div className="gib-title">
                <strong>{active.title}</strong>
                <span className="gib-badge">{active.status}</span>
                <span className="gib-sev">{active.severity.toUpperCase()}</span>
                <span className="gib-workload">{active.workload}</span>
                {active.alloc_id && (
                  <span className="gib-alloc">alloc {active.alloc_id}</span>
                )}
              </div>
              <p className="gib-msg">
                {active.diagnosis ||
                  active.timeline[active.timeline.length - 1]?.message ||
                  "Experiment in progress"}
              </p>
            </div>
          </div>
          <div className="gib-right">
            <span className="gib-timer">
              <Clock size={13} /> {elapsed}
            </span>
            <button
              type="button"
              className="gib-open"
              onClick={() => onOpenIncident(active.incident_id)}
            >
              Open Incident Details <ChevronRight size={14} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function LiveIncidentPanel({
  incidents,
  selectedId,
  onSelect,
}: {
  incidents: LiveIncident[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const selected =
    incidents.find((i) => i.incident_id === selectedId) ?? incidents[0] ?? null;

  const elapsed = useElapsedSeconds(
    selected?.started_at ?? new Date().toISOString(),
    selected?.resolved_at,
  );

  if (!selected) {
    return (
      <div className="live-empty">
        No live incidents recorded yet. Run a CLI experiment (e.g.{" "}
        <code>./scripts/run-recovery-experiment.sh --experiment 1</code>) to
        observe real-time events here.
      </div>
    );
  }

  const m = selected.metrics || {};

  return (
    <div className="live-incident-grid">
      <div className="live-incident-list">
        <h3>Persisted Incidents ({incidents.length})</h3>
        {incidents.map((inc) => (
          <button
            type="button"
            key={inc.incident_id}
            className={`inc-item ${inc.incident_id === selected.incident_id ? "active" : ""}`}
            onClick={() => onSelect(inc.incident_id)}
          >
            <div className="inc-item-top">
              <strong>{inc.title}</strong>
              <span className={`inc-status st-${inc.status.toLowerCase()}`}>
                {inc.status}
              </span>
            </div>
            <small>
              {inc.workload} · {new Date(inc.started_at).toLocaleTimeString()}
            </small>
          </button>
        ))}
      </div>

      <div className="live-incident-detail">
        <div className="inc-detail-head">
          <div>
            <h3>{selected.title}</h3>
            <small>
              Workload: <b>{selected.workload}</b>
              {selected.alloc_id ? ` · Alloc: ${selected.alloc_id}` : ""}
              {selected.container ? ` · Container: ${selected.container}` : ""}
            </small>
          </div>
          <div className="inc-detail-badges">
            <span className={`inc-status st-${selected.status.toLowerCase()}`}>
              {selected.status === "RECOVERED" && <CheckCircle2 size={13} />}
              {["FAILED", "REJECTED", "INTERRUPTED"].includes(
                selected.status,
              ) && <XCircle size={13} />}
              {selected.status}
            </span>
            <span className="inc-timer">
              <Clock size={13} /> {elapsed}
            </span>
          </div>
        </div>

        <div className="inc-metrics-strip">
          <div>
            <small>Detection Time</small>
            <strong>
              {m.detection_ms != null ? `${m.detection_ms} ms` : "Pending"}
            </strong>
          </div>
          <div>
            <small>Recovery Duration</small>
            <strong>
              {m.recovery_ms != null ? `${m.recovery_ms} ms` : elapsed}
            </strong>
          </div>
          <div>
            <small>Restarts</small>
            <strong>
              {m.restarts_before != null || m.restarts_after != null
                ? `${m.restarts_before ?? 0} → ${m.restarts_after ?? 0}`
                : "—"}
            </strong>
          </div>
          <div>
            <small>Requests OK / Fail</small>
            <strong>
              {m.requests_ok != null || m.requests_failed != null
                ? `${m.requests_ok ?? 0} / ${m.requests_failed ?? 0}`
                : "—"}
            </strong>
          </div>
        </div>

        {(selected.diagnosis || selected.recovery_mechanism) && (
          <div className="inc-diagnosis">
            {selected.diagnosis && (
              <div>
                <strong>Diagnosis:</strong> {selected.diagnosis}
              </div>
            )}
            {selected.recovery_mechanism && (
              <div>
                <strong>Recovery Mechanism:</strong>{" "}
                <code>{selected.recovery_mechanism}</code>
              </div>
            )}
          </div>
        )}

        <div className="inc-timeline">
          <h4>Live Event Timeline</h4>
          <ol>
            {selected.timeline.map((step) => (
              <li key={step.seq} className={`tl-step st-${step.status.toLowerCase()}`}>
                <span className="tl-phase">{step.phase}</span>
                <span className="tl-time">
                  {new Date(step.timestamp).toLocaleTimeString()}
                </span>
                <span className="tl-msg">{step.message}</span>
              </li>
            ))}
          </ol>
        </div>

        {selected.logs && selected.logs.length > 0 && (
          <div className="inc-logs">
            <h4>
              <Terminal size={13} /> Sanitized Operational Logs
            </h4>
            <pre>{selected.logs.join("\n")}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
