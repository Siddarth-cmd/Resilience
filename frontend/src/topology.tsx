import { useEffect, useRef, useState } from "react";
import {
  Activity,
  Box,
  Database,
  GitBranch,
  Globe,
  HardDrive,
  Server,
  ShieldCheck,
} from "lucide-react";
import type { TopologyNode, TopologyState } from "./realtime";

export function stateTone(status: string): string {
  const s = (status || "unavailable").toLowerCase();
  if (s === "healthy" || s === "available" || s === "running") return "healthy";
  if (s === "failed" || s === "dead" || s === "rejected") return "failed";
  if (s === "restarting" || s === "recovering" || s === "warning")
    return "restarting";
  if (s === "deploying" || s === "scaling" || s === "building")
    return "deploying";
  return "unavailable";
}

function NodeIcon({ id }: { id: string }) {
  if (id === "nginx") return <Globe size={16} />;
  if (id === "frontend") return <Box size={16} />;
  if (id.startsWith("backend")) return <Server size={16} />;
  if (id === "history") return <Database size={16} />;
  if (id === "nomad") return <ShieldCheck size={16} />;
  if (id === "buildbot") return <GitBranch size={16} />;
  if (id === "registry") return <HardDrive size={16} />;
  return <Activity size={16} />;
}

export function TopologyMap({
  topology,
}: {
  topology: TopologyState | null;
}) {
  const [selected, setSelected] = useState<TopologyNode | null>(null);
  const [pulsing, setPulsing] = useState<Record<string, boolean>>({});
  const prevRef = useRef<Record<string, string>>({});

  const allNodes: TopologyNode[] = topology
    ? [
        topology.nginx,
        topology.frontend,
        ...(topology.backends || []),
        topology.history,
        topology.nomad,
        topology.buildbot,
        topology.registry,
        topology.monitoring,
      ]
    : [];

  useEffect(() => {
    if (!topology) return;
    const changed: string[] = [];
    for (const n of allNodes) {
      const prev = prevRef.current[n.id];
      if (prev && prev !== n.status) {
        changed.push(n.id);
      }
      prevRef.current[n.id] = n.status;
    }
    if (changed.length > 0) {
      setPulsing((p) => {
        const next = { ...p };
        for (const id of changed) next[id] = true;
        return next;
      });
      const timer = setTimeout(() => {
        setPulsing((p) => {
          const next = { ...p };
          for (const id of changed) delete next[id];
          return next;
        });
      }, 1800);
      return () => clearTimeout(timer);
    }
  }, [topology]);

  if (!topology) {
    return (
      <div className="topo-empty">
        Waiting for live topology snapshot from collector…
      </div>
    );
  }

  function renderCard(node: TopologyNode) {
    const tone = stateTone(node.status);
    const isSelected = selected?.id === node.id;
    const isPulsing = Boolean(pulsing[node.id]);
    return (
      <button
        type="button"
        key={node.id}
        className={`topo-node tone-${tone} ${isSelected ? "selected" : ""} ${isPulsing ? "topo-pulse" : ""}`}
        onClick={() => setSelected(node)}
      >
        <div className="topo-head">
          <NodeIcon id={node.id} />
          <strong>{node.label}</strong>
          <span className={`topo-dot tone-${tone}`} />
        </div>
        <div className="topo-meta">
          <span>Status: {node.status}</span>
          {node.alloc_id && <span>Alloc: {node.alloc_id}</span>}
          {node.container && <span>{node.container}</span>}
          {typeof node.restarts === "number" && (
            <span>Restarts: {node.restarts}</span>
          )}
          {typeof node.latest_build === "number" && (
            <span>Build #{node.latest_build}</span>
          )}
          {typeof node.firing_alerts === "number" &&
            node.firing_alerts > 0 && (
              <span>Alerts: {node.firing_alerts} firing</span>
            )}
        </div>
      </button>
    );
  }

  return (
    <div className="topo-wrap">
      <div className="topo-legend">
        <span>
          <i className="topo-dot tone-healthy" /> Healthy
        </span>
        <span>
          <i className="topo-dot tone-failed" /> Failed
        </span>
        <span>
          <i className="topo-dot tone-restarting" /> Restarting / Recovering
        </span>
        <span>
          <i className="topo-dot tone-deploying" /> Deploying / Scaling
        </span>
        <span>
          <i className="topo-dot tone-unavailable" /> Unavailable
        </span>
      </div>

      <div className="topo-tier-label">Application Data Plane</div>
      <div className="topo-row">
        {renderCard(topology.nginx)}
        <span className="topo-arrow" aria-hidden="true">
          →
        </span>
        {renderCard(topology.frontend)}
        <span className="topo-arrow" aria-hidden="true">
          →
        </span>
        <div className="topo-replicas">
          {(topology.backends || []).map((b) => renderCard(b))}
        </div>
        <span className="topo-arrow" aria-hidden="true">
          →
        </span>
        {renderCard(topology.history)}
      </div>

      <div className="topo-tier-label">Control, CI/CD & Monitoring Plane</div>
      <div className="topo-row topo-control">
        {renderCard(topology.nomad)}
        {renderCard(topology.buildbot)}
        {renderCard(topology.registry)}
        {renderCard(topology.monitoring)}
      </div>

      {selected && (
        <div className="topo-inspector">
          <div>
            <strong>{selected.label}</strong>
            <span>Status: {selected.status}</span>
            {selected.job_id && <span>Job: {selected.job_id}</span>}
            {selected.alloc_id && <span>Alloc ID: {selected.alloc_id}</span>}
            {selected.container && <span>Container: {selected.container}</span>}
            {selected.container_state && (
              <span>Container State: {selected.container_state}</span>
            )}
            {typeof selected.restarts === "number" && (
              <span>Restarts: {selected.restarts}</span>
            )}
          </div>
          <button type="button" onClick={() => setSelected(null)}>
            Close
          </button>
        </div>
      )}
    </div>
  );
}
