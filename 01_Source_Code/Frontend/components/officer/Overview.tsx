"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type Overview as Data } from "@/lib/officer-api";
import { TALUKAS } from "@/lib/places";
import { Icon } from "../site/Icon";
import { ErrorNote } from "./ui";

const LEVEL: Record<string, string> = { DUTY: "Duty officer", SUPERVISOR: "Supervisor", SENIOR: "Senior officer" };
/** What a tile opens in the queue: one of its views, or a status. */
export type Pick = { view: "New complaints" | "Overdue" | "High priority" } | { status: string };

/** Who is signed in, for which department, and that department's work. Every number is counted by the server for this account. */
export function Overview({ onPick }: { onPick: (p: Pick) => void }) {
  const [d, setD] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.overview().then((r) => { setD(r); setError(null); }).catch((e) => setError(e instanceof Error ? e.message : "Failed to load")), []);
  useLive("officer", load, ["grievances", "tasks", "messages", "photos", "alerts"]);
  if (!d) return <div className="bg-white px-4 lg:px-6"><ErrorNote error={error} /></div>;
  const { officer: o, cases: c, tasks: t, performance: p } = d;
  const places = o.talukas.length ? o.talukas : o.department_talukas;
  const area = o.role === "ADMIN" || o.district ? "Nanded district" : (places.length && places.length < TALUKAS.length ? places.join(", ") : "All talukas of Nanded district");
  const facts: [string, string][] = [
    ["Officer", `${o.name} (${o.username})`],
    ["Department", o.department ? `${o.department} (${o.department_id})` : "All departments"],
    ["Designation", o.role === "ADMIN" ? "Administrator" : LEVEL[o.level ?? "DUTY"]],
    ["Jurisdiction", area],
  ];
  return (
    <section aria-label="My department" data-testid="overview" className="border-b border-line bg-white px-4 py-4 lg:px-6">
      <dl className="flex flex-wrap gap-x-8 gap-y-2 text-sm">
        {facts.map(([k, v]) => <div key={k} className="min-w-0"><dt className="text-xs text-muted">{k}</dt><dd className="break-words font-bold">{v}</dd></div>)}
      </dl>
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
        <Tile n={c.new} label="New in 24 hours" onClick={() => onPick({ view: "New complaints" })} />
        <Tile n={c.pending} label="Pending" note="not assigned yet or reopened" />
        <Tile n={c.assigned} label="Assigned" onClick={() => onPick({ status: "ASSIGNED" })} />
        <Tile n={c.in_progress} label="In progress" onClick={() => onPick({ status: "IN_PROGRESS" })} />
        <Tile n={c.overdue} label="Overdue" alert={c.overdue > 0} onClick={() => onPick({ view: "Overdue" })} />
        <Tile n={c.due_24h} label="Due in 24 hours" />
        <Tile n={c.high_priority} label="High priority" onClick={() => onPick({ view: "High priority" })} />
        <Tile n={c.completed} label="Completed" note="resolved or closed" />
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
        <Link href="/officer/tasks" className="inline-flex min-h-11 items-center gap-1.5 font-bold underline underline-offset-4"><Icon name="arrow" className="h-4 w-4" /> Department tasks: {t.ready} ready, {t.in_progress} in progress, {t.waiting} waiting</Link>
        <span>Shared with other departments: <b>{t.shared_cases}</b></span>
        <span>Citizen replies to read: <b>{d.replies}</b></span>
        <span>Photo evidence to check: <b>{d.evidence_to_check}</b></span>
      </p>
      <p className="text-sm text-muted">
        Last {p.days} days: {p.resolved === 0 ? "no complaint resolved yet." : <><b className="text-ink">{p.resolved}</b> resolved{p.in_time !== null && <>, <b className="text-ink">{p.in_time} of {p.with_deadline}</b> before the deadline</>}{p.average_days !== null && <>, on average in <b className="text-ink">{p.average_days} days</b></>}.</>}
      </p>
    </section>
  );
}

function Tile({ n, label, note, alert, onClick }: { n: number; label: string; note?: string; alert?: boolean; onClick?: () => void }) {
  const body = <><span className={`block text-2xl font-extrabold tabular-nums ${alert ? "text-danger-700" : ""}`}>{n}</span><span className="block text-sm font-semibold leading-tight">{label}</span>{note && <span className="block text-xs text-muted">{note}</span>}</>;
  const box = "flex flex-col items-start rounded-2xl bg-mist px-3 py-2 text-left";
  return onClick ? <button type="button" onClick={onClick} className={`${box} ring-ink hover:ring-2`}>{body}</button> : <div className={box}>{body}</div>;
}
