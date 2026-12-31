"use client";

import { useEffect, useState } from "react";
import { officerApi, type Insights } from "@/lib/officer-api";
import { HBarChart } from "./Charts";
import { Card, ErrorNote } from "./ui";

const pct = (v: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);

/** Where cases get stuck. Every figure comes from /api/sla/insights. */
export function InsightsPanel() {
  const [d, setD] = useState<Insights | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    officerApi.insights().then(setD).catch((e) => setError(e.message));
  }, []);
  if (!d) return error ? <ErrorNote error={error} /> : <p className="text-muted">Loading…</p>;
  const b = d.department_bottlenecks;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[["Past cases resolved", String(d.history.resolved_cases)], ["Missed the deadline", pct(d.history.breach_rate_resolved)],
          ["Live cases warned early", String(d.live.early_warned)], ["Fixed after a warning, in time", String(d.live.breaches_prevented)]].map(([l, v]) => (
          <div key={l} className="rounded-2xl border border-line bg-white px-4 py-3">
            <p className="text-xs font-semibold text-muted">{l}</p>
            <p className="mt-0.5 text-3xl font-extrabold tabular-nums">{v}</p>
          </div>
        ))}
      </div>
      <Card title="Average days beyond the deadline, by department">
        <HBarChart valueLabel="days beyond SLA" data={b.slice(0, 12).map((x) => ({ label: x.department, value: x.avg_delay_over_sla_days }))} />
      </Card>
      <Card title="Departments in detail">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-muted">
              <tr>{["Department", "Missed deadline", "Avg days", "Days beyond SLA", "Open now", "Slowest categories"].map((h) => <th key={h} className="border-b border-line px-2 py-1.5">{h}</th>)}</tr>
            </thead>
            <tbody>
              {b.map((x) => (
                <tr key={x.department_id} className="border-b border-line last:border-0">
                  <td className="px-2 py-2 font-semibold">{x.department}</td>
                  <td className="px-2 py-2 tabular-nums">{pct(x.breach_rate)}</td>
                  <td className="px-2 py-2 tabular-nums">{x.avg_days}</td>
                  <td className="px-2 py-2 tabular-nums">{x.avg_delay_over_sla_days}</td>
                  <td className="px-2 py-2 tabular-nums">{x.open_now}</td>
                  <td className="px-2 py-2 text-xs text-muted">{x.top_breaching_categories.map((c) => `${c.subcategory} (${pct(c.breach_rate)})`).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Categories that miss the deadline most">
          <HBarChart valueLabel="share late" data={d.history.by_category.slice(0, 8).map((x) => ({ label: x.subcategory, value: x.breach_rate }))} />
        </Card>
        <Card title="Talukas that miss the deadline most">
          <HBarChart valueLabel="share late" data={d.history.by_taluka.slice(0, 8).map((x) => ({ label: x.taluka, value: x.breach_rate }))} />
        </Card>
      </div>
      <p className="text-xs text-muted">Past figures come from the organisers&apos; synthetic history. {d.history.note} &quot;Open now&quot; and the warning figures are live.</p>
    </div>
  );
}
