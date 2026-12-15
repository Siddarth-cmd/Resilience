import { useEffect, useRef, useState } from "react";

export interface TopologyNode {
  id: string;
  label: string;
  job_id?: string;
  alloc_id?: string;
  container?: string;
  container_state?: string;
  status: string;
  restarts?: number;
  latest_build?: number | null;
  firing_alerts?: number;
}

export interface TopologyState {
  updated_at?: string | null;
  release_status?: string | null;
  nginx: TopologyNode;
  frontend: TopologyNode;
  backends: TopologyNode[];
  history: TopologyNode;
  nomad: TopologyNode;
  buildbot: TopologyNode;
  registry: TopologyNode;
  monitoring: TopologyNode;
}

export interface LiveTimelineStep {
  seq: number;
  timestamp: string;
  phase: string;
  status: string;
  message: string;
}

export interface LiveIncident {
  incident_id: string;
  experiment_id?: string | null;
  category: string;
  title: string;
  workload: string;
  alloc_id?: string | null;
  container?: string | null;
  severity: string;
  status: string;
  started_at: string;
  detected_at?: string | null;
  resolved_at?: string | null;
  updated_at: string;
  diagnosis?: string | null;
  recovery_mechanism?: string | null;
  metrics: Record<string, number | boolean | string | null>;
  timeline: LiveTimelineStep[];
  logs: string[];
}

export interface LiveEvent {
  seq: number;
  timestamp: string;
  incident_id: string;
  category: string;
  experiment_id?: string | null;
  phase: string;
  severity: string;
  workload: string;
  alloc_id?: string | null;
  container?: string | null;
  status: string;
  title: string;
  message: string;
  diagnosis?: string | null;
  recovery_mechanism?: string | null;
  metrics?: Record<string, number | boolean | string | null>;
  log_line?: string | null;
}

export type StreamStatus = "live" | "reconnecting" | "disconnected";

function applyEventToIncidents(
  prev: LiveIncident[],
  ev: LiveEvent,
): LiveIncident[] {
  const existing = prev.find((i) => i.incident_id === ev.incident_id);
  const step: LiveTimelineStep = {
    seq: ev.seq,
    timestamp: ev.timestamp,
    phase: ev.phase,
    status: ev.status,
    message: ev.message,
  };
  if (!existing) {
    const created: LiveIncident = {
      incident_id: ev.incident_id,
      experiment_id: ev.experiment_id,
      category: ev.category,
      title: ev.title,
      workload: ev.workload,
      alloc_id: ev.alloc_id,
      container: ev.container,
      severity: ev.severity,
      status: ev.status,
      started_at: ev.timestamp,
      detected_at: ev.phase === "failure_detected" ? ev.timestamp : null,
      resolved_at: ["RECOVERED", "FAILED", "INTERRUPTED", "ROLLED_BACK", "REJECTED"].includes(ev.status)
        ? ev.timestamp
        : null,
      updated_at: ev.timestamp,
      diagnosis: ev.diagnosis ?? null,
      recovery_mechanism: ev.recovery_mechanism ?? null,
      metrics: { ...ev.metrics },
      timeline: [step],
      logs: ev.log_line ? [ev.log_line] : [],
    };
    return [created, ...prev].slice(0, 100);
  }

  const hasStep = existing.timeline.some((s) => s.seq === ev.seq);
  const updated: LiveIncident = {
    ...existing,
    status: ev.status,
    severity: ev.severity,
    alloc_id: ev.alloc_id ?? existing.alloc_id,
    container: ev.container ?? existing.container,
    diagnosis: ev.diagnosis ?? existing.diagnosis,
    recovery_mechanism: ev.recovery_mechanism ?? existing.recovery_mechanism,
    updated_at: ev.timestamp,
    detected_at:
      existing.detected_at ??
      (ev.phase === "failure_detected" ? ev.timestamp : null),
    resolved_at: ["RECOVERED", "FAILED", "INTERRUPTED", "ROLLED_BACK", "REJECTED"].includes(ev.status)
      ? ev.timestamp
      : existing.resolved_at,
    metrics: { ...existing.metrics, ...ev.metrics },
    timeline: hasStep ? existing.timeline : [...existing.timeline, step],
    logs:
      ev.log_line && !existing.logs.includes(ev.log_line)
        ? [...existing.logs, ev.log_line].slice(-80)
        : existing.logs,
  };
  return [updated, ...prev.filter((i) => i.incident_id !== ev.incident_id)];
}

export function useLiveCommandCenter() {
  const [topology, setTopology] = useState<TopologyState | null>(null);
  const [incidents, setIncidents] = useState<LiveIncident[]>([]);
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("reconnecting");
  const [lastEventAt, setLastEventAt] = useState<string | null>(null);
  const [replayedCount, setReplayedCount] = useState(0);
  const lastSeqRef = useRef(0);

  useEffect(() => {
    let active = true;
    let es: EventSource | null = null;
    let pollTimer: ReturnType<typeof setTimeout> | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let failStreak = 0;

    async function fallbackPoll() {
      if (!active) return;
      try {
        const [topoRes, incRes, evRes] = await Promise.all([
          fetch("/api/topology", { cache: "no-store" }),
          fetch("/api/live/incidents", { cache: "no-store" }),
          fetch(`/api/events/recent?since_seq=${lastSeqRef.current}&limit=100`, {
            cache: "no-store",
          }),
        ]);
        if (!topoRes.ok || !incRes.ok || !evRes.ok) throw new Error("HTTP error");
        const topoData = (await topoRes.json()) as TopologyState;
        const incData = (await incRes.json()) as { incidents?: LiveIncident[] };
        const evData = (await evRes.json()) as {
          latest_seq?: number;
          events?: LiveEvent[];
        };
        if (!active) return;
        failStreak = 0;
        setTopology(topoData);
        if (Array.isArray(incData.incidents)) {
          setIncidents(incData.incidents);
        }
        if (Array.isArray(evData.events) && evData.events.length > 0) {
          setReplayedCount((c) => c + evData.events!.length);
          setLastEventAt(new Date().toISOString());
        }
        if (typeof evData.latest_seq === "number") {
          lastSeqRef.current = Math.max(lastSeqRef.current, evData.latest_seq);
        }
      } catch {
        failStreak += 1;
        if (active && failStreak >= 2) {
          setStreamStatus("disconnected");
        }
      } finally {
        if (active && (!es || es.readyState === EventSource.CLOSED)) {
          pollTimer = setTimeout(fallbackPoll, 1500);
        }
      }
    }

    function connectSSE() {
      if (!active || typeof EventSource === "undefined") {
        fallbackPoll();
        return;
      }
      const url = `/api/events/stream?since_seq=${lastSeqRef.current}`;
      es = new EventSource(url);

      es.addEventListener("snapshot", (msg) => {
        if (!active) return;
        try {
          const data = JSON.parse((msg as MessageEvent).data) as {
            latest_seq?: number;
            topology?: TopologyState;
            incidents?: LiveIncident[];
          };
          failStreak = 0;
          setStreamStatus("live");
          if (data.topology) setTopology(data.topology);
          if (Array.isArray(data.incidents)) setIncidents(data.incidents);
          if (typeof data.latest_seq === "number") {
            lastSeqRef.current = Math.max(lastSeqRef.current, data.latest_seq);
          }
        } catch {
          /* ignore malformed snapshot */
        }
      });

      es.addEventListener("incident_event", (msg) => {
        if (!active) return;
        try {
          const ev = JSON.parse((msg as MessageEvent).data) as LiveEvent;
          failStreak = 0;
          setStreamStatus("live");
          setLastEventAt(new Date().toISOString());
          if (ev.seq <= lastSeqRef.current) return;
          if (lastSeqRef.current > 0 && ev.seq > lastSeqRef.current + 1) {
            setReplayedCount((c) => c + 1);
          }
          lastSeqRef.current = Math.max(lastSeqRef.current, ev.seq);
          setIncidents((prev) => applyEventToIncidents(prev, ev));
        } catch {
          /* ignore malformed event */
        }
      });

      es.addEventListener("incidents_sync", (msg) => {
        if (!active) return;
        try {
          const doc = JSON.parse((msg as MessageEvent).data) as {
            incidents?: LiveIncident[];
          };
          if (Array.isArray(doc.incidents)) setIncidents(doc.incidents);
        } catch {
          /* ignore */
        }
      });

      es.addEventListener("topology", (msg) => {
        if (!active) return;
        try {
          const topo = JSON.parse((msg as MessageEvent).data) as TopologyState;
          setTopology(topo);
        } catch {
          /* ignore */
        }
      });

      es.onerror = () => {
        if (!active) return;
        setStreamStatus((prev) => (prev === "disconnected" ? "disconnected" : "reconnecting"));
        es?.close();
        es = null;
        if (!pollTimer) fallbackPoll();
        if (!reconnectTimer) {
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            if (active) connectSSE();
          }, 2000);
        }
      };
    }

    connectSSE();

    return () => {
      active = false;
      es?.close();
      if (pollTimer) clearTimeout(pollTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
    };
  }, []);

  return {
    topology,
    incidents,
    streamStatus,
    lastEventAt,
    replayedCount,
  };
}
