import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Activity,
  ArrowUpDown,
  ChevronRight,
  CircleCheck,
  CircleDashed,
  CircleAlert,
  Search,
  X,
  Inbox,
} from "lucide-react";
import type { Row } from "./api";
export const fmt = (v: unknown): string =>
  v == null
    ? "Unavailable"
    : typeof v === "object"
      ? JSON.stringify(v)
      : String(v);
export const title = (v: string) =>
  v.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export const time = (v: unknown) =>
  v ? new Date(String(v)).toLocaleString() : "Unavailable";
export function Badge({ value }: { value: string }) {
  const good = ["healthy", "available", "ready", "connected"].includes(value),
    bad = ["unavailable", "disconnected", "unready", "degraded"].includes(
      value,
    );
  const Icon = good ? CircleCheck : bad ? CircleAlert : CircleDashed;
  return (
    <span className={"badge " + (good ? "good" : bad ? "bad" : "")}>
      <Icon size={12} />
      {value === "available" ? "Healthy" : title(value)}
    </span>
  );
}
export function Panel({
  name,
  children,
  action,
}: {
  name: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="panel">
      <header>
        <h2>{name}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}
export function Empty({ name, detail }: { name: string; detail?: string }) {
  return (
    <div className="empty">
      <Inbox size={18} />
      <div>
        <strong>{name}</strong>
        {detail && <small>{detail}</small>}
      </div>
    </div>
  );
}
export function Dialog({
  name,
  close,
  children,
}: {
  name: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={name}>
      <header>
        <h2>{name}</h2>
        <button aria-label="Close" onClick={close}>
          <X size={16} />
        </button>
      </header>
      {children}
    </dialog>
  );
}
export function Grid({
  rows,
  columns,
  empty = "No records",
  filter = true,
}: {
  rows: Row[];
  columns: string[];
  empty?: string;
  filter?: boolean;
}) {
  const [query, q] = useState(""),
    [sort, s] = useState(""),
    [desc, d] = useState(false),
    [detail, open] = useState<Row | null>(null);
  const filtered = rows
    .filter((r) =>
      JSON.stringify(r).toLowerCase().includes(query.toLowerCase()),
    )
    .sort((a, b) =>
      sort
        ? fmt(a[sort]).localeCompare(fmt(b[sort]), undefined, {
            numeric: true,
          }) * (desc ? -1 : 1)
        : 0,
    );
  return (
    <>
      {filter && rows.length > 0 && (
        <label className="search">
          <Search size={14} />
          <input
            aria-label="Search records"
            value={query}
            onChange={(e) => q(e.target.value)}
            placeholder="Search records"
          />
        </label>
      )}
      {filtered.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c}>
                    <button
                      onClick={() => {
                        s(c);
                        d(sort === c && !desc);
                      }}
                    >
                      {title(c)}
                      <ArrowUpDown size={11} />
                    </button>
                  </th>
                ))}
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r, i) => (
                <tr key={i}>
                  {columns.map((c) => (
                    <td key={c}>
                      {c === "status" ? (
                        <Badge value={String(r[c])} />
                      ) : c === "id" && "reason" in r ? (
                        <span className="service">
                          <Activity size={14} />
                          {title(String(r[c]))}
                        </span>
                      ) : c.endsWith("_at") || c === "timestamp" ? (
                        time(r[c])
                      ) : (
                        fmt(r[c])
                      )}
                    </td>
                  ))}
                  <td>
                    <button
                      aria-label={"Inspect " + fmt(r[columns[0]])}
                      onClick={() => open(r)}
                    >
                      <ChevronRight size={15} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty name={query ? "No matching records" : empty} />
      )}
      {detail && (
        <Dialog name="Record details" close={() => open(null)}>
          <dl>
            {Object.entries(detail).map(([k, v]) => (
              <div key={k}>
                <dt>{title(k)}</dt>
                <dd>{fmt(v)}</dd>
              </div>
            ))}
          </dl>
        </Dialog>
      )}
    </>
  );
}
