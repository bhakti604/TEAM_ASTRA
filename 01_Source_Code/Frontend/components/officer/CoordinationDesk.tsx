"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type Desk, type DeskCase, type DeskTask } from "@/lib/officer-api";
import { Card, Countdown, ErrorNote, Pill, StatusChip } from "./ui";

const LEVEL = ["duty officer", "supervisor", "senior officer"];
const STATE: Record<string, string> = { READY: "ready", IN_PROGRESS: "in progress", BLOCKED: "waiting", DONE: "done", STOPPED: "stopped" };

function Cases({ title, rows, empty }: { title: string; rows: DeskCase[]; empty: string }) {
  return (
    <Card title={`${title} (${rows.length})`}>
      {rows.length === 0 ? <p className="text-sm text-muted">{empty}</p> : (
        <ul className="divide-y divide-line text-sm">
          {rows.map((g) => (
            <li key={g.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <Link href={`/officer/grievances/${g.id}`} className="font-bold underline underline-offset-4">{g.id}</Link>
              <span className="min-w-0 flex-1">{g.category ?? "Protected"} · {g.taluka ?? "place not known"} · {g.lead_name ?? "no department yet"}</span>
              {g.needs_intervention && <StatusChip level="critical">a person must step in</StatusChip>}
              {g.level > 0 && <Pill>with the {LEVEL[Math.min(g.level, 2)]}</Pill>}
              {g.disputes > 0 && <Pill>disputed {g.disputes > 1 ? `${g.disputes} times` : ""}</Pill>}
              <Countdown due={g.deadline} />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Tasks({ title, rows, empty }: { title: string; rows: DeskTask[]; empty: string }) {
  return (
    <Card title={`${title} (${rows.length})`}>
      {rows.length === 0 ? <p className="text-sm text-muted">{empty}</p> : (
        <ul className="divide-y divide-line text-sm">
          {rows.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <Link href={`/officer/grievances/${t.grievance_id}`} className="font-bold underline underline-offset-4">{t.grievance_id}</Link>
              <span className="min-w-0 flex-1">{t.title} · {t.department}{t.officer ? ` · ${t.officer}` : ""}{t.completed_by ? ` · finished by ${t.completed_by}` : ""}</span>
              {t.safety && <Pill tone="safe">safety first</Pill>}
              {t.level > 0 && t.state !== "DONE" && <Pill>with the {LEVEL[Math.min(t.level, 2)]}</Pill>}
              <Countdown due={t.due_at} closed={t.state === "DONE"} />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** For supervisors and senior officers: their department. For the coordination cell and administrators: the whole district. */
export function CoordinationDesk() {
  const [d, setD] = useState<Desk | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.desk().then((r) => { setD(r); setError(null); }).catch((e) => setError(e.message)), []);
  useLive("officer", load, ["tasks", "grievances", "photos", "alerts"]);
  if (!d) return error ? <ErrorNote error={error} /> : <p className="text-muted">Loading…</p>;
  const s = d.scope;
  return (
    <div className="space-y-4" data-testid="desk">
      <p className="rounded-2xl bg-white px-4 py-3">
        <b>{s.district ? "The whole district" : s.department}</b>: {d.totals.open} open complaints, {d.totals.overdue} past the deadline, {d.totals.tasks_open} open tasks, {d.totals.tasks_blocked} of them waiting for another department.
      </p>
      <ErrorNote error={error} />
      {d.shared_cases && (
        <Card title={`Complaints with several departments (${d.shared_cases.length})`}>
          {d.shared_cases.length === 0 ? <p className="text-sm text-muted">None open.</p> : (
            <ul className="space-y-3 text-sm">
              {d.shared_cases.map((g) => (
                <li key={g.id} className="rounded-2xl bg-mist p-3">
                  <p className="flex flex-wrap items-center gap-2"><Link href={`/officer/grievances/${g.id}`} className="font-bold underline underline-offset-4">{g.id}</Link> {g.category ?? "Protected"} · led by {g.lead_name ?? "nobody yet"} <span className="ml-auto"><Countdown due={g.deadline} /></span></p>
                  <ol className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {g.tasks.map((t) => (
                      <li key={t.id} className="rounded-xl bg-white p-2"><b>{t.department}</b><br />{t.title}<br />
                        {t.state === "STOPPED" ? <StatusChip level="serious">hand-off loop: decide the owner</StatusChip> : <Pill tone={t.state === "DONE" ? "brand" : "neutral"}>{STATE[t.state] ?? t.state}{t.waiting_for.length ? ` for ${t.waiting_for.join(", ")}` : ""}</Pill>}
                        {t.overdue && <StatusChip level="serious">late</StatusChip>}</li>
                    ))}
                  </ol>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-xs text-muted">Open a complaint to change the leading department, a task&apos;s department or the order of the work.</p>
        </Card>
      )}
      <div className="grid gap-4 xl:grid-cols-2">
        <Tasks title="Finished work to check" rows={d.tasks_to_check} empty="Nothing waits for your check." />
        <Tasks title="Hand-offs that go in circles" rows={d.stopped_tasks} empty="None." />
        <Cases title="Past the deadline" rows={d.overdue_cases} empty="No complaint is late." />
        <Tasks title="Late tasks" rows={d.late_tasks} empty="No task is late." />
        <Cases title="Escalated" rows={d.escalated_cases} empty="None." />
        <Cases title="Disputed by the citizen" rows={d.disputed_cases} empty="None." />
        <Cases title="Photo evidence to decide" rows={d.evidence_cases} empty="None." />
        <Card title="Officers and their work">
          {d.team.length === 0 ? <p className="text-sm text-muted">Nobody has open work.</p> : (
            <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line"><th className="py-2">Officer</th><th>Complaints</th><th>Tasks</th><th>Late</th></tr></thead>
              <tbody>{d.team.map((o) => <tr key={o.username} className="border-b border-line"><td className="py-1.5">{o.name} <span className="text-xs text-muted">{s.district ? `${o.department_id}, ` : ""}{o.level.toLowerCase()}</span></td><td>{o.cases}</td><td>{o.tasks}</td><td className={o.late ? "font-bold text-danger-700" : ""}>{o.late}</td></tr>)}</tbody></table></div>
          )}
        </Card>
      </div>
      {d.departments && (
        <Card title="Departments and deadlines">
          <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line"><th className="py-2">Department</th><th>Open</th><th>Past deadline</th><th>Tasks</th><th>Late tasks</th><th>Resolved in time</th></tr></thead>
            <tbody>{d.departments.map((x) => <tr key={x.department_id} className="border-b border-line"><td className="py-1.5">{x.department_id} {x.department}</td><td>{x.open}</td><td className={x.overdue ? "font-bold text-danger-700" : ""}>{x.overdue}</td><td>{x.tasks_open}</td><td className={x.tasks_late ? "font-bold text-danger-700" : ""}>{x.tasks_late}</td><td>{x.resolved ? `${x.in_time} of ${x.resolved}` : "none yet"}</td></tr>)}</tbody></table></div>
        </Card>
      )}
    </div>
  );
}
