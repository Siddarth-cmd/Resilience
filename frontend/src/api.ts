import { useEffect, useState, useCallback, useRef } from "react";
export type Row = Record<string, unknown>;
export interface Service extends Row {
  id: string;
  status: string;
  updated_at: string;
  reason: string;
}
export interface History extends Row {
  id: string;
  resource: string;
  timestamp: string;
  source: string;
  status: string;
  metadata: Row;
}
export interface Metric {
  value: number | null;
  unit: string;
  sampled_at: string | null;
}
export interface Envelope<T> {
  integration: string;
  configured: boolean;
  availability: string;
  updated_at: string;
  last_success_at: string | null;
  reason: string;
  data: T | null;
}
export interface NomadData {
  nodes: Row[];
  jobs: Row[];
  allocations: Row[];
  services: string[];
  cd_running_count?: number;
  cd_backend_replicas?: number;
  baseline_running_count?: number;
}
export interface BuildbotData {
  builds: Row[];
  latest: Row | null;
}
export interface SecurityData {
  latest: {
    build: string;
    aggregate: Row | null;
    backend: Row | null;
    frontend: Row | null;
    findings: Row[];
  } | null;
  baseline_build6: {
    backend: Row | null;
    frontend: Row | null;
  };
}
export interface RegistryData {
  endpoint: string;
  repositories: Record<string, string[]>;
  approved_releases: Row[];
  latest_deployed: Row | null;
  release_state?: Row | null;
}
export interface RecoveryData {
  updated_at?: string;
  baseline_reconnect_ms?: number;
  baselines_untouched?: Row;
  experiments: Row[];
}
export interface Data {
  health: { status: string };
  ready: { status: string };
  version: { version: string; commit: string | null };
  services: Service[];
  nomad: Envelope<NomadData>;
  pipeline: Envelope<BuildbotData>;
  security: Envelope<SecurityData>;
  registry: Envelope<RegistryData>;
  monitoring: Envelope<Record<string, Metric>>;
  recovery: Envelope<RecoveryData>;
  deployments: History[];
  incidents: History[];
}
export const paths = {
  health: "/api/health",
  ready: "/readyz",
  version: "/api/version",
  services: "/api/services",
  nomad: "/api/nomad/workloads",
  pipeline: "/api/pipelines",
  security: "/api/security/latest",
  registry: "/api/registry/latest",
  monitoring: "/api/monitoring/summary",
  recovery: "/api/recovery/summary",
  deployments: "/api/deployments",
  incidents: "/api/incidents",
} satisfies Record<keyof Data, string>;
export type Key = keyof Data;
type States = {
  [K in Key]?: { value?: Data[K]; error?: string; time?: string };
};
export function useData(seconds: number) {
  const [state, set] = useState<States>({}),
    [busy, setBusy] = useState(true);
  const trigger = useRef<() => void>(() => {});
  useEffect(() => {
    let active = true,
      running = false,
      failStreak = 0,
      timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    async function refresh() {
      if (!active || running) return;
      running = true;
      clearTimeout(timer);
      setBusy(true);
      let healthOk = true;
      await Promise.all(
        (Object.keys(paths) as Key[]).map(async (key) => {
          try {
            const res = await fetch(paths[key], {
              signal: AbortSignal.any([
                controller.signal,
                AbortSignal.timeout(12000),
              ]),
              headers: { Accept: "application/json" },
              cache: "no-store",
            });
            if (!res.ok) throw Error("HTTP " + res.status);
            const value = await res.json();
            if (active)
              set((prev) => ({
                ...prev,
                [key]: { value, time: new Date().toISOString() },
              }));
          } catch (e) {
            if (key === "health") healthOk = false;
            if (active)
              set((prev) => ({
                ...prev,
                [key]: {
                  ...prev[key],
                  error: e instanceof Error ? e.message : "Request failed",
                },
              }));
          }
        }),
      );
      failStreak = healthOk ? 0 : failStreak + 1;
      running = false;
      if (active) {
        setBusy(false);
        if (seconds) {
          const delayMs = healthOk
            ? seconds * 1000
            : Math.min(seconds * 1000, 5000 * Math.pow(2, failStreak - 1));
          timer = setTimeout(refresh, delayMs);
        }
      }
    }
    trigger.current = refresh;
    void refresh();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [seconds]);
  return { state, busy, refresh: useCallback(() => trigger.current(), []) };
}
