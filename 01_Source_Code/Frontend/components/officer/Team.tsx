"use client";

import { useCallback, useEffect, useState } from "react";
import { officerApi, type Department, type OfficerAccount } from "@/lib/officer-api";
import { TALUKAS } from "@/lib/places";
import { EditOfficer } from "./EditOfficer";
import { btnGhost, btnPrimary, Card, ErrorNote, field, parseUtc, Pill } from "./ui";

/** Administrators create individual officer accounts, limited to a department and optionally to talukas. */
export function Team() {
  const [rows, setRows] = useState<OfficerAccount[] | null>(null);
  const [deps, setDeps] = useState<Department[]>([]);
  const [f, setF] = useState({ username: "", name: "", role: "OFFICER", department_id: "", level: "DUTY", password: "" });
  const [talukas, setTalukas] = useState<string[]>([]);
  const [sure, setSure] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [coverage, setCoverage] = useState<Awaited<ReturnType<typeof officerApi.coverage>>>([]);
  const load = useCallback(() => {
    officerApi.coverage().then(setCoverage).catch(() => {});
    return officerApi.officers().then(setRows).catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    void load();
    officerApi.departments().then(setDeps).catch(() => {});
  }, [load]);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setError(null);
    setMsg(null);
    try {
      await fn();
      setMsg(ok);
      await load();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
      return false;
    }
  };
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
      <Card title="Officer accounts">
        {rows?.length === 0 && <p className="text-sm text-muted">No officer accounts yet. Only the main administrator can sign in.</p>}
        <ul className="divide-y divide-line">
          {rows?.map((o) => (
            <li key={o.username} className="flex flex-wrap items-center gap-3 py-3 text-sm">
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">{o.name} <span className="font-mono text-xs font-normal text-muted">{o.username}</span></span>
                <span className="block text-xs text-muted">
                  {o.role === "ADMIN" ? "Administrator" : deps.find((d) => d.department_id === o.department_id)?.department_name ?? o.department_id}
                  {o.role === "OFFICER" && o.level !== "DUTY" ? ` · ${o.level === "SENIOR" ? "senior officer" : "supervisor"}` : ""}
                  {o.talukas.length ? ` · ${o.talukas.join(", ")}` : " · all talukas"}
                </span>
                <span className="block text-xs text-muted">{o.last_login_at ? `last signed in ${parseUtc(o.last_login_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : "has not signed in yet"}{o.role === "OFFICER" && ` · ${o.open_cases ?? 0} open complaints, ${o.open_tasks ?? 0} open tasks assigned`}</span>
              </span>
              {o.can_view_identity && <Pill tone="safe">may open identities</Pill>}
              <Pill tone={o.active ? "brand" : "neutral"}>{o.active ? "active" : "inactive"}</Pill>
              <button type="button" className={btnGhost} onBlur={() => setSure(null)} onClick={() => {
                if (o.active && sure !== o.username) return setSure(o.username); // one press must not lock somebody out
                setSure(null);
                void run(() => officerApi.updateOfficer(o.username, { active: !o.active }), o.active ? `${o.name} is signed out and can no longer sign in` : `${o.name} can sign in again`);
              }}>
                {!o.active ? "Activate" : sure === o.username ? "Press again to switch off" : "Deactivate"}
              </button>
              <EditOfficer o={o} deps={deps} run={run} />
            </li>
          ))}
        </ul>
        {coverage.length > 0 && (
          <details className="mt-4">
            <summary className="min-h-11 cursor-pointer font-bold">Officers and open work per department</summary>
            <div className="overflow-x-auto"><table className="w-full text-left text-sm">
              <thead><tr className="border-b border-line"><th className="py-2">Department</th><th>Duty</th><th>Supervisor</th><th>Senior</th><th>Open complaints</th><th>Overdue</th><th>Open tasks</th></tr></thead>
              <tbody>{coverage.map((c) => <tr key={c.department_id} className="border-b border-line"><td className="py-1.5">{c.department_id} {c.department}</td>{[c.duty, c.supervisor, c.senior].map((n, i) => <td key={i} className={n ? "" : "font-bold text-danger-700"}>{n || "none"}</td>)}<td>{c.open_cases}</td><td className={c.overdue ? "font-bold text-danger-700" : ""}>{c.overdue}</td><td>{c.open_tasks}</td></tr>)}</tbody>
            </table></div>
            <p className="mt-2 text-xs text-muted">Departments come from the active policy files. Change them on the Policy updates page.</p>
          </details>
        )}
      </Card>
      <Card title="New officer">
        <form className="space-y-3 text-sm" autoComplete="off" onSubmit={async (e) => {
          e.preventDefault();
          if (await run(() => officerApi.createOfficer({ ...f, department_id: f.department_id || null, talukas }), `Account ${f.username} created`)) {
            setF({ username: "", name: "", role: "OFFICER", department_id: "", level: "DUTY", password: "" });
            setTalukas([]);
          }
        }}>
          <label className="block font-semibold">Full name<input className={`${field} mt-1`} required minLength={2} value={f.name} onChange={set("name")} /></label>
          <label className="block font-semibold">Username<input className={`${field} mt-1`} required minLength={3} value={f.username} onChange={set("username")} /></label>
          <label className="block font-semibold">Role
            <select className={`${field} mt-1`} value={f.role} onChange={set("role")}><option value="OFFICER">Department officer</option><option value="ADMIN">Administrator</option></select>
          </label>
          {f.role === "OFFICER" && (
            <>
              <label className="block font-semibold">Department
                <select className={`${field} mt-1`} required value={f.department_id} onChange={set("department_id")}>
                  <option value="">Choose…</option>
                  {deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
                </select>
              </label>
              <label className="block font-semibold">Level
                <select className={`${field} mt-1`} value={f.level} onChange={set("level")}>
                  <option value="DUTY">Duty officer</option><option value="SUPERVISOR">Supervisor (first escalation)</option><option value="SENIOR">Senior officer (second escalation)</option>
                </select>
              </label>
              <fieldset>
                <legend className="font-semibold">Talukas (none = all)</legend>
                <div className="mt-1 grid max-h-36 grid-cols-2 gap-1 overflow-y-auto rounded-xl border border-line p-2">
                  {TALUKAS.map((x) => {
                    const v = typeof x === "string" ? x : (x as { value: string }).value;
                    return (
                      <label key={v} className="flex items-center gap-2 text-xs">
                        <input type="checkbox" checked={talukas.includes(v)} onChange={(e) => setTalukas(e.target.checked ? [...talukas, v] : talukas.filter((y) => y !== v))} />{v}
                      </label>
                    );
                  })}
                </div>
              </fieldset>
            </>
          )}
          <label className="block font-semibold">First password
            <input type="password" autoComplete="new-password" className={`${field} mt-1`} required minLength={12} value={f.password} onChange={set("password")} />
            <span className="text-xs font-normal text-muted">At least 12 characters. Give it to the officer in person.</span>
          </label>
          <button type="submit" className={`${btnPrimary} w-full`}>Create account</button>
        </form>
        {msg && <p role="status" className="mt-3 rounded-xl bg-brand-50 px-3 py-2 text-sm text-brand-ink">✓ {msg}</p>}
        <ErrorNote error={error} />
      </Card>
    </div>
  );
}
