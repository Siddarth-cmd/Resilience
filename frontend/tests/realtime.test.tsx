import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { GlobalIncidentBanner, LiveIncidentPanel } from "../src/incidents_live";
import { TopologyMap } from "../src/topology";
import type { LiveIncident, TopologyState } from "../src/realtime";

afterEach(() => {
  cleanup();
});

const sampleTopo: TopologyState = {
  nginx: { id: "nginx", label: "Nginx Edge (8086)", status: "healthy" },
  frontend: {
    id: "frontend",
    label: "Frontend (Nginx)",
    alloc_id: "b8d93f65",
    container: "frontend-b8d93f65",
    status: "healthy",
  },
  backends: [
    {
      id: "backend-667568bc",
      label: "Backend (667568bc)",
      alloc_id: "667568bc",
      container: "backend-667568bc",
      status: "failed",
      restarts: 2,
    },
    {
      id: "backend-ab3c6de7",
      label: "Backend (ab3c6de7)",
      alloc_id: "ab3c6de7",
      container: "backend-ab3c6de7",
      status: "healthy",
      restarts: 0,
    },
  ],
  history: {
    id: "history",
    label: "History (SQLite)",
    alloc_id: "799dbce8",
    container: "history-799dbce8",
    status: "restarting",
    restarts: 1,
  },
  nomad: { id: "nomad", label: "Nomad (4646)", status: "healthy" },
  buildbot: { id: "buildbot", label: "Buildbot (8010)", status: "deploying", latest_build: 39 },
  registry: { id: "registry", label: "Registry (5000)", status: "healthy" },
  monitoring: { id: "monitoring", label: "Prometheus + Grafana", status: "unavailable" },
};

const sampleIncident: LiveIncident = {
  incident_id: "exp1-live",
  category: "recovery_experiment",
  title: "Experiment 1 — Backend Task Crash",
  workload: "resilience-cd-backend",
  alloc_id: "667568bc",
  container: "backend-667568bc",
  severity: "critical",
  status: "DETECTED",
  started_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  diagnosis: "Container process exited; Nomad detected stopped task.",
  recovery_mechanism: "in_place_task_restart",
  metrics: {
    detection_ms: 3200,
    restarts_before: 0,
    restarts_after: 1,
    requests_ok: 12,
    requests_failed: 1,
  },
  timeline: [
    {
      seq: 1,
      timestamp: new Date().toISOString(),
      phase: "fault_injected",
      status: "INJECTING",
      message: "Stopped backend container",
    },
    {
      seq: 2,
      timestamp: new Date().toISOString(),
      phase: "failure_detected",
      status: "DETECTED",
      message: "Nomad detected task failure",
    },
  ],
  logs: ["[12:00:00] [FAULT] Stopped backend container"],
};

describe("Real-time Command Center UI", () => {
  it("renders global incident banner and opens incident details", () => {
    const onOpen = vi.fn();
    render(
      <GlobalIncidentBanner
        incidents={[sampleIncident]}
        streamStatus="live"
        replayedCount={2}
        onOpenIncident={onOpen}
      />,
    );
    expect(screen.getByText(/Live \(SSE\)/)).toBeTruthy();
    expect(screen.getByText(/Replayed 2 missed/)).toBeTruthy();
    expect(screen.getByText("Experiment 1 — Backend Task Crash")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Open Incident Details/i }));
    expect(onOpen).toHaveBeenCalledWith("exp1-live");
  });

  it("renders topology states and inspects node details", () => {
    render(<TopologyMap topology={sampleTopo} />);
    const failedBtn = screen.getByText("Backend (667568bc)").closest("button")!;
    expect(failedBtn.className).toContain("tone-failed");
    fireEvent.click(failedBtn);
    expect(screen.getByText(/Alloc ID: 667568bc/)).toBeTruthy();
  });

  it("renders incident timeline, diagnosis, metrics, and logs", () => {
    const onSelect = vi.fn();
    render(
      <LiveIncidentPanel
        incidents={[
          sampleIncident,
          { ...sampleIncident, incident_id: "exp2-old", title: "Exp 2 — Old", status: "FAILED" },
        ]}
        selectedId="exp1-live"
        onSelect={onSelect}
      />,
    );
    expect(screen.getByText(/3200 ms/)).toBeTruthy();
    expect(screen.getByText(/in_place_task_restart/)).toBeTruthy();
    expect(screen.getAllByText(/Stopped backend container/).length).toBe(2);
    fireEvent.click(screen.getByText("Exp 2 — Old"));
    expect(onSelect).toHaveBeenCalledWith("exp2-old");
  });
});
