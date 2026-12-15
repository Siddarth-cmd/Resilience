import { useState, useEffect } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from "recharts";
import { Empty } from "./ui";
import type { Metric } from "./api";
export default function Chart({
  metrics,
}: {
  metrics: Record<string, Metric>;
}) {
  const [points, set] = useState<
    { stamp: number; rate: number | null; errors: number | null }[]
  >([]);
  useEffect(() => {
    const m = metrics.request_rate,
      e = metrics.error_rate;
    const stamps = new Set([m?.sampled_at, e?.sampled_at].filter(Boolean));
    set((old) => {
      const map = new Map(old.map((p) => [p.stamp, p]));
      for (const s of stamps) {
        const stamp = Date.parse(s!);
        map.set(stamp, {
          stamp,
          rate: m?.sampled_at === s ? m.value : null,
          errors: e?.sampled_at === s ? e.value : null,
        });
      }
      return [...map.values()].sort((a, b) => a.stamp - b.stamp).slice(-60);
    });
  }, [metrics]);
  if (!points.some((p) => p.rate !== null || p.errors !== null))
    return <Empty name="No sampled rates available" />;
  return (
    <>
      <small>
        Five-minute rates · requests/second ·{" "}
        {new Date(points[0].stamp).toLocaleTimeString()} –{" "}
        {new Date(points.at(-1)!.stamp).toLocaleTimeString()}
      </small>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={points}>
          <XAxis
            dataKey="stamp"
            tickFormatter={(v) => new Date(v).toLocaleTimeString()}
          />
          <YAxis />
          <Tooltip
            labelFormatter={(v) => new Date(Number(v)).toLocaleTimeString()}
          />
          <Legend />
          <Line
            dataKey="rate"
            name="Requests/s"
            stroke="var(--accent)"
            isAnimationActive={false}
          />
          <Line
            dataKey="errors"
            name="Server errors/s"
            stroke="var(--critical)"
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </>
  );
}
