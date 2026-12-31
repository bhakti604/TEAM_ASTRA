"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { officerApi, type PolicyCases, type PolicyErrorRow, type PolicyOverview, type PolicyResult } from "@/lib/officer-api";
import { btnGhost, btnPrimary, Card, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";

const FILES = [["categories", "grievance_category_master.csv"], ["departments", "department_directory.csv"], ["rules", "local_rules.csv"], ["fields", "fields.csv"]] as const;
const REPORT: Record<string, string> = { open_cases_checked: "open cases checked", cases_moved: "moved to a new department", deadlines_changed: "deadlines changed", review_added: "now need human review", cases_with_new_questions: "with new questions" };

/** Administrator: check, activate and test policy versions while the system runs. */
export function PolicyPanel() {
  const [o, setO] = useState<PolicyOverview | null>(null);
  const [result, setResult] = useState<PolicyResult | null>(null);
  const [errors, setErrors] = useState<PolicyErrorRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [up, setUp] = useState<Record<string, File>>({});
  const [upVersion, setUpVersion] = useState("");
  const [cases, setCases] = useState<PolicyCases | null>(null);
  const [cv, setCv] = useState("V2");
  const [q, setQ] = useState("");
  const load = useCallback(() => officerApi.policy().then(setO).catch((e) => setError(e.message)), []);
  useEffect(() => {
    void load();
  }, [load]);
  const run = async (fn: () => Promise<PolicyResult>) => {
    setBusy(true);
    setError(null);
    setErrors([]);
    setResult(null);
    try {
      setResult(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
      const d = e instanceof ApiError ? (e.data as { errors?: PolicyErrorRow[] } | undefined) : undefined;
      setErrors(d?.errors ?? []);
    } finally {
      setBusy(false);
      await load();
    }
  };
  const runCases = async () => {
    setError(null);
    try {
      setCases(await officerApi.policyCases(cv, q));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  };
  if (!o) return <><ErrorNote error={error} /><p className="text-muted">Loading…</p></>;
  const next = `V${Number(o.active.slice(1)) + 1}`;
  const canNext = o.supplied.includes(next);

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Active policy" right={<span data-testid="active-policy"><Pill tone="brand">{o.active}</Pill></span>}>
          <p className="text-sm">{o.categories} categories · {o.departments} departments · {o.local_rules} local rules · {o.fields.length} intake questions</p>
          <p className="mt-1 text-sm text-muted">A new version is checked completely first. If anything is wrong, nothing changes. Complaint numbers, history and filing dates always stay.</p>
          {canNext ? (
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className={btnGhost} disabled={busy} onClick={() => run(() => officerApi.activatePolicy(next, { dry_run: true }))}>Check {next}</button>
              <button type="button" className={btnPrimary} disabled={busy} onClick={() => run(() => officerApi.activatePolicy(next))}>{busy ? "Working…" : `Activate ${next}`}</button>
            </div>
          ) : <p className="mt-3 text-sm">The newest supplied version is active.</p>}
          <button type="button" className={`${btnGhost} mt-2`} disabled={busy || o.active === "V1"} onClick={() => run(() => officerApi.activatePolicy(o.active))}>Send {o.active} again (must change nothing)</button>
        </Card>
        <Card title="Refusal test">
          <p className="text-sm text-muted">Sends the V3 update with one faulty file. Every one must be refused while {o.active} stays active.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {o.bad_files.map((b) => (
              <button key={b} type="button" className={btnGhost} disabled={busy} onClick={() => run(() => officerApi.activatePolicy("V3", { bad_master: b }))}>{b}</button>
            ))}
          </div>
        </Card>
      </div>

      {result && (
        <div role="status" className="rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-ink">
          <p className="font-semibold">✓ {result.message}</p>
          <p>{Object.entries(REPORT).filter(([k]) => typeof result[k] === "number").map(([k, l]) => `${result[k]} ${l}`).join(" · ")}</p>
        </div>
      )}
      <ErrorNote error={error} />
      {errors.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted"><tr><th className="p-2">File</th><th className="p-2">Row</th><th className="p-2">Column</th><th className="p-2">Problem</th></tr></thead>
            <tbody>{errors.map((e, i) => <tr key={i} className="border-t border-line"><td className="p-2">{e.file}</td><td className="p-2">{e.row ?? "—"}</td><td className="p-2">{e.column ?? "—"}</td><td className="p-2">{e.message}</td></tr>)}</tbody>
          </table>
        </div>
      )}

      <Card title="Upload a new version">
        <form className="space-y-3 text-sm" onSubmit={(e) => {
          e.preventDefault();
          const dry = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") !== "activate";
          void run(() => officerApi.uploadPolicy(upVersion.trim(), up, dry));
        }}>
          <label className="block font-semibold">Version<input className={`${field} mt-1 block sm:w-40`} required pattern="V[1-9][0-9]{0,3}" placeholder={next} value={upVersion} onChange={(e) => setUpVersion(e.target.value)} /></label>
          <div className="grid gap-3 sm:grid-cols-2">
            {FILES.map(([k, name]) => (
              <label key={k} className="block font-semibold">{name}
                <input type="file" required accept=".csv,text/csv" className={`${field} mt-1`} onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) setUp((u) => ({ ...u, [k]: f }));
                }} />
              </label>
            ))}
          </div>
          <div className="flex gap-2">
            <button type="submit" value="check" className={btnGhost} disabled={busy}>Check only</button>
            <button type="submit" value="activate" className={btnPrimary} disabled={busy}>Check and activate</button>
          </div>
        </form>
      </Card>

      <Card title="Test with the supplied policy cases">
        <p className="mb-2 text-sm text-muted">Runs policy_cases.csv through the same rules as real complaints. Test data only: nothing is stored.</p>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void runCases(); }}>
          <select aria-label="Version of the cases" className={`${field} sm:w-28`} value={cv} onChange={(e) => setCv(e.target.value)}>{o.supplied.map((v) => <option key={v}>{v}</option>)}</select>
          <input aria-label="Find a case" className={`${field} sm:w-72`} placeholder="Test ID, category, taluka or department" value={q} onChange={(e) => setQ(e.target.value)} />
          <button type="submit" className={btnPrimary}>Run cases</button>
          <button type="button" className={btnGhost} onClick={() => officerApi.policyCasesCsv(cv).catch((e) => setError(e.message))}>Download all results (CSV)</button>
        </form>
        {cases && (
          <>
            <p className="mt-3 text-sm" role="status">{cases.total.toLocaleString("en-IN")} cases · {cases.summary.review_required} need human review · {cases.summary.protected} protected · {cases.summary.missing_answers} with missing answers · {cases.summary.invalid_answers} with invalid answers{cases.matching !== cases.total ? ` · ${cases.matching} match your search` : ""}</p>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-muted"><tr>{["Test", "Filed", "Category", "Taluka", "Department", "Due", "Review", "Protected", "Missing", "Invalid", "Evidence", "Escalation (h)"].map((h) => <th key={h} className="p-2">{h}</th>)}</tr></thead>
                <tbody>{cases.rows.map((r) => (
                  <tr key={r.test_id} className="border-t border-line">
                    {[r.test_id, r.submitted_on, r.category_id, r.taluka, r.department_id, r.due_date, r.review_required ? "yes" : "no", r.protected ? "yes" : "no", r.missing.join(", ") || "—", r.invalid.join(", ") || "—", r.evidence_mode ?? "—", r.escalation_hours.join(" | ")].map((c, i) => <td key={i} className="p-2">{c}</td>)}
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </>
        )}
      </Card>

      <Card title="Update log">
        <ul className="divide-y divide-line text-sm">
          {o.log.length === 0 && <li className="text-muted">No update yet: the original three CSV files (V1) are active.</li>}
          {o.log.map((l) => (
            <li key={l.id} className="py-2">
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-semibold">{l.version}</span>
                <StatusChip level={l.status === "REJECTED" ? "critical" : l.status === "ACTIVE" ? "good" : "warning"}>{l.status.toLowerCase()}</StatusChip>
                <span className="text-xs text-muted">{parseUtc(l.at).toLocaleString("en-IN")} · {l.actor}</span>
              </span>
              {l.errors?.[0] && <span className="text-xs text-muted">{l.errors[0].message}</span>}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
