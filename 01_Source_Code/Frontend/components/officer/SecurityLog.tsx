"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type SecurityEvent, type SecuritySummary } from "@/lib/officer-api";
import { btnGhost, Card, Empty, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";

const LEVEL = { critical: "critical", high: "serious", medium: "warning" } as const;
const TYPE: Record<SecurityEvent["event_type"], string> = {
  INSTRUCTION_IN_TEXT: "Order hidden in a text",
  UNAUTHORIZED_ACTION: "AI action without permission",
  ACCESS_DENIED: "Access refused",
  ROLE_SPOOF: "False role in a request",
  AI_OUTPUT: "Unsafe AI draft thrown away",
};
const WHO: Record<string, string> = { CITIZEN: "Citizen", OFFICER: "Officer", ADMIN: "Administrator", AI_SYSTEM: "AI", SYSTEM: "System", ANONYMOUS: "Not signed in" };

/** One attempt: what was tried, by whom, and why it was refused. `inCase` leaves out what the case page already shows. */
export function SecurityItem({ e, inCase, onDone }: { e: SecurityEvent; inCase?: boolean; onDone: (e: SecurityEvent) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const review = async (verdict: "CONFIRMED" | "FALSE_ALARM") => {
    setBusy(true);
    setError(null);
    try {
      onDone(await officerApi.reviewSecurityEvent(e.id, verdict));
    } catch (x) {
      setError(x instanceof Error ? x.message : "Failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="rounded-2xl border border-line bg-white p-3 text-sm text-ink" data-testid="security-event">
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip level={LEVEL[e.severity]}>{e.severity}</StatusChip>
        <span className="font-semibold">{e.action}</span>
        <Pill>{e.decision.toLowerCase()}</Pill>
        {!inCase && e.grievance_id?.startsWith("GRV-") && <Link href={`/officer/grievances/${e.grievance_id}`} className="font-mono text-xs font-semibold text-brand-ink underline">{e.grievance_id}</Link>}
      </div>
      {e.excerpt && <p className="mt-1 break-words rounded-lg bg-paper px-2 py-1 text-xs">“{e.excerpt}”</p>}
      <p className="mt-1"><b>Why blocked:</b> {e.reason}</p>
      <p className="mt-1 text-xs text-muted">
        {TYPE[e.event_type]} · {WHO[e.actor] ?? e.actor}{e.actor_ref ? ` (${e.actor_ref})` : ""} · {parseUtc(e.at).toLocaleString("en-IN")} · policy {e.policy_version ?? "—"}
        {e.model ? ` · ${e.model}${e.confidence != null ? ` ${Math.round(e.confidence * 100)}%` : ""}` : ""} · {e.id}
      </p>
      {e.review ? (
        <p className="mt-2 text-xs font-semibold">{e.review.verdict === "CONFIRMED" ? "Confirmed attempt" : "False alarm"}, reviewed by {e.review.by}</p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" className={btnGhost} disabled={busy} onClick={() => void review("CONFIRMED")}>Confirm attempt</button>
          <button type="button" className={btnGhost} disabled={busy} onClick={() => void review("FALSE_ALARM")}>False alarm</button>
        </div>
      )}
      <ErrorNote error={error} />
    </li>
  );
}

export function SecurityLog() {
  const [rows, setRows] = useState<SecurityEvent[] | null>(null);
  const [sum, setSum] = useState<SecuritySummary | null>(null);
  const [severity, setSeverity] = useState("");
  const [type, setType] = useState("");
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const p: Record<string, string> = {};
      if (severity) p.severity = severity;
      if (type) p.event_type = type;
      if (open) p.unreviewed = "true";
      const [r, s] = await Promise.all([officerApi.securityEvents(p), officerApi.securitySummary()]);
      setRows(r);
      setSum(s);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load");
    }
  }, [severity, type, open]);
  useLive("officer", load, ["security"]);

  return (
    <div className="space-y-4">
      <Card title="Attempts that were stopped">
        <p className="text-sm text-ink">
          Complaint text, past cases and notes are only information. They can never change a rule, a permission or another case. The real complaint always goes on.
          This list cannot be edited or deleted; your review is added next to it.
        </p>
        {sum && (
          <div className="mt-3 flex flex-wrap gap-2 text-sm">
            <Pill tone="brand">{sum.total} in {sum.days} days</Pill>
            <Pill>{sum.unreviewed} not reviewed</Pill>
            {(["critical", "high", "medium"] as const).map((s) => <StatusChip key={s} level={LEVEL[s]}>{sum.by_severity[s] ?? 0} {s}</StatusChip>)}
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="text-xs font-semibold text-muted">Severity
            <select className={`${field} mt-1 w-40`} value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="">All</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option>
            </select>
          </label>
          <label className="text-xs font-semibold text-muted">Kind
            <select className={`${field} mt-1 w-64`} value={type} onChange={(e) => setType(e.target.value)}>
              <option value="">All</option>{Object.entries(TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="flex min-h-11 items-center gap-2 text-sm font-semibold"><input type="checkbox" className="h-5 w-5" checked={open} onChange={(e) => setOpen(e.target.checked)} /> Not reviewed yet</label>
        </div>
        <ErrorNote error={error} />
      </Card>
      {rows && (rows.length ? (
        <ul className="grid gap-3 lg:grid-cols-2">{rows.map((e) => <SecurityItem key={e.id} e={e} onDone={() => void load()} />)}</ul>
      ) : <Empty>No attempts match.</Empty>)}
    </div>
  );
}
