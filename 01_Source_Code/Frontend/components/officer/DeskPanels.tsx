"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type Alert, type IncidentDetail } from "@/lib/officer-api";
import { ALERT_LABEL, ALERT_LEVEL } from "./Alerts";
import { btnGhost, btnPrimary, ErrorNote } from "./ui";

/** The groups that still wait for a person, on warm yellow. */
export function GroupsPanel() {
  const [groups, setGroups] = useState<IncidentDetail[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action
  const load = useCallback(async () => {
    const open = (await officerApi.incidents()).filter((i) => !["RESOLVED", "CLOSED", "SPLIT"].includes(i.status) && i.member_count > 1);
    open.sort((a, b) => Number(a.confirmed_by_officer) - Number(b.confirmed_by_officer));
    setGroups(await Promise.all(open.slice(0, 2).map((i) => officerApi.incident(i.id))));
    setLoadError(null);
  }, []);
  const show = useCallback(() => load().catch((e) => setLoadError(e instanceof Error ? e.message : "Failed to load")), [load]);
  useLive("officer", show, ["incidents", "grievances"]);
  return (
    <section aria-label="Similar complaints" className="bg-ticket px-4 py-5 lg:px-6">
      <h2 className="text-xl font-extrabold">Same problem, several citizens</h2>
      <p className="text-sm">Each complaint keeps its own number and its own updates.</p>
      <ErrorNote error={error ?? loadError} />
      {groups?.length === 0 && <p className="mt-3 font-semibold">No open groups right now.</p>}
      {groups?.map((d) => (
        <div key={d.id} className="mt-4">
          <p className="font-bold">{d.subcategory ?? "Problem"}, {[d.locality, d.taluka].filter(Boolean).join(", ")} <span className="font-normal">({d.id})</span></p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {d.member_details.slice(0, 4).map((m) => (
              <li key={m.id}><Link href={`/officer/grievances/${m.id}`} className="block rounded-2xl bg-white px-3 py-2 text-sm ring-ink hover:ring-2"><b className="block">{m.id}</b>{m.citizen_ref}</Link></li>
            ))}
            {d.member_details.length > 4 && <li className="self-center font-bold">+{d.member_details.length - 4}</li>}
          </ul>
          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            {!d.confirmed_by_officer ? (
              <button type="button" className={btnPrimary} onClick={() => void officerApi.confirmIncident(d.id).then(() => setError(null)).then(load).catch((e) => setError(e instanceof Error ? e.message : "Action failed"))}>Same problem</button>
            ) : <span className="text-sm font-bold">Confirmed by an officer</span>}
            <Link href="/officer/incidents" className={`${btnGhost} inline-flex items-center`}>{d.confirmed_by_officer ? "Act on the group" : "Not the same, split"}</Link>
          </div>
        </div>
      ))}
    </section>
  );
}

const RANK = { critical: 0, serious: 1, warning: 2, good: 3 };

/** The most pressing unread alerts, on charcoal. */
export function AlertsPanel() {
  const [alerts, setAlerts] = useState<Alert[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.alerts().then((a) => { setAlerts(a); setError(null); }).catch((e) => setError(e.message)), []);
  useLive("officer", load, ["alerts"]);
  const level = (a: Alert) => ALERT_LEVEL[a.type] ?? "warning";
  const unread = (alerts ?? []).filter((a) => !a.acknowledged).sort((a, b) => RANK[level(a)] - RANK[level(b)]);
  return (
    <section aria-label="Needs attention" className="bg-ink px-4 py-5 text-white lg:px-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold">Needs attention{unread.length ? ` (${unread.length})` : ""}</h2>
        <Link href="/officer/alerts" className="inline-flex min-h-11 items-center font-bold text-sun underline underline-offset-4">Open the full list</Link>
      </div>
      <ErrorNote error={error} />
      {alerts && !unread.length && <p className="mt-2">Nothing is waiting.</p>}
      <ul className="mt-1 divide-y divide-white/15">
        {unread.slice(0, 5).map((a) => (
          <li key={a.id} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 py-2.5 text-sm sm:grid-cols-[11rem_1fr_auto]">
            <span className={`w-fit rounded-lg px-2 py-0.5 font-bold ${level(a) === "critical" ? "bg-bus text-white" : level(a) === "serious" ? "bg-sun text-ink" : "bg-white text-ink"}`}>{ALERT_LABEL[a.type] ?? a.type}</span>
            <span className="order-last col-span-2 line-clamp-2 sm:order-none sm:col-span-1">{a.message}</span>
            <Link href={a.grievance_id ? `/officer/grievances/${a.grievance_id}` : a.incident_id ? "/officer/incidents" : "/officer/alerts"} aria-label={`Open ${a.grievance_id ?? a.incident_id ?? "this notice"}`}
              className="inline-flex min-h-11 items-center px-1 font-bold text-sun underline underline-offset-4">Open</Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
