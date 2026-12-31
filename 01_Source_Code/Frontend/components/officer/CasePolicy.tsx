"use client";

import { useCallback, useEffect, useState } from "react";
import type { Answer } from "@/lib/api";
import { officerApi, type Grievance, type Timeline } from "@/lib/officer-api";
import { useSession } from "@/lib/session";
import { useDemo } from "./useDemo";
import { QuestionFields } from "../QuestionFields";
import { btnGhost, btnPrimary, Card, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");
const when = (iso: string | null) => (iso ? parseUtc(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—");
const EVIDENCE: Record<string, string> = { before_after: "before and after photo, accepted by an officer", officer_note: "a written officer note" };

/** Which policy version applies, what it demands, and the answers it needs. */
export function CasePolicy({ g, onDone }: { g: Grievance; onDone: () => Promise<void> }) {
  const [values, setValues] = useState<Record<string, Answer>>({});
  const [error, setError] = useState<string | null>(null);
  const p = g.policy;
  if (!p) return null;
  return (
    <Card title="Policy" right={<Pill tone="brand">{p.version ?? "V1"}</Pill>}>
      <ul className="space-y-1 text-sm">
        <li>Responsible: {p.department_id ?? "—"} · {p.sla_days ?? "—"} day(s) from the original submission{p.local_rule ? " · local rule for this taluka" : ""}</li>
        <li>Human review: {p.review_required ? "always required" : "only when the policy gate asks for it"}</li>
        {p.evidence_mode && <li>To resolve it needs {EVIDENCE[p.evidence_mode] ?? p.evidence_mode}</li>}
        {p.escalation_hours && <li>After a missed deadline: supervisor has {p.escalation_hours[0]} h, senior officer {p.escalation_hours[1]} h</li>}
      </ul>
      {!!g.answers?.length && (
        <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
          {g.answers.map((a) => <div key={a.field_id}><dt className="text-xs text-muted">{a.prompt}</dt><dd>{typeof a.value === "boolean" ? (a.value ? "Yes" : "No") : String(a.value)}</dd></div>)}
        </dl>
      )}
      {!!g.questions?.length && g.status !== "CLOSED" && (
        <form className="mt-3 rounded-2xl bg-saffron-100 p-3" onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            const r = await officerApi.answers(g.id, values);
            if (r.rejected.length) setError("Some answers are not valid. Please check them.");
            setValues({});
            await onDone();
          } catch (err) {
            setError(message(err));
          }
        }}>
          <p className="mb-2 text-sm font-semibold">Waiting for the citizen: {g.questions.length} question(s). You can enter the answers after a call.</p>
          <QuestionFields questions={g.questions} values={values} onChange={setValues} yes="Yes" no="No" choose="Choose…" className={field} />
          <button type="submit" className={`${btnPrimary} mt-3`} disabled={!Object.keys(values).length}>Save answers</button>
        </form>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}

const LEVELS = ["Duty officer", "Supervisor", "Senior officer"];

/** Who is responsible now, by when, and everything that led there. Original date and earlier deadlines stay visible. */
export function CaseEscalation({ g, onDone }: { g: Grievance; onDone: () => Promise<void> }) {
  const s = useSession("officer");
  const demo = useDemo();
  const [t, setT] = useState<Timeline | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action
  const load = useCallback(() => officerApi.timeline(g.id).then((r) => { setT(r); setLoadError(null); }).catch((e) => setLoadError(message(e))), [g.id]);
  useEffect(() => {
    void load();
  }, [load, g]);
  if (!t) return <ErrorNote error={loadError} />;
  const open = !["RESOLVED", "CLOSED"].includes(g.status);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setNote("");
      await onDone();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Responsibility and history" right={t.needs_intervention ? <StatusChip level="critical">needs a person now</StatusChip> : undefined}>
      <ol className="flex flex-wrap items-center gap-2 text-sm" aria-label="Escalation level">
        {LEVELS.map((l, i) => (
          <li key={l} className="flex items-center gap-2">
            <span aria-current={i === t.level ? "step" : undefined} className={`rounded-full px-3 py-1 font-semibold ${i === t.level ? "bg-brand-700 text-ink" : i < t.level ? "bg-brand-50 text-brand-ink" : "border border-line text-muted"}`}>{l}</span>
            {i < 2 && <span aria-hidden className="text-muted">→</span>}
          </li>
        ))}
      </ol>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
        <div><dt className="text-xs text-muted">Filed</dt><dd>{when(t.filed_at)}</dd></div>
        <div><dt className="text-xs text-muted">Responsible now</dt><dd>{t.owner ?? "not assigned"}</dd></div>
        <div><dt className="text-xs text-muted">Original deadline</dt><dd>{when(t.original_deadline)}</dd></div>
        <div><dt className="text-xs text-muted">Current deadline</dt><dd className="font-semibold">{when(t.current_deadline)}</dd></div>
      </dl>
      {open && t.needs_intervention && (
        <div className="mt-3 flex gap-2">
          <input aria-label="Plan for this case" className={field} placeholder="What will you do?" value={note} onChange={(e) => setNote(e.target.value)} />
          <button type="button" className={btnPrimary} disabled={busy || note.trim().length < 3} onClick={() => run(() => officerApi.takeOver(g.id, note.trim()))}>Take over (24 h)</button>
        </div>
      )}
      <ol className="mt-4 max-h-96 space-y-2 overflow-y-auto border-l-2 border-line pl-3 text-sm" aria-label="Case timeline">
        {t.items.map((i, n) => (
          <li key={n}>
            <span className="block text-xs text-muted">{when(i.at)} · <span className="font-semibold">{i.kind.toLowerCase()}</span> · {i.by}</span>
            {i.text}
            {i.data.previous_deadline && <span className="block text-xs text-muted">Deadline {when(i.data.previous_deadline)} → {when(i.data.next_deadline ?? null)}</span>}
          </li>
        ))}
      </ol>
      {demo.time_travel && open && s?.role === "ADMIN" && t.current_deadline && !t.needs_intervention && (
        <button type="button" className={`${btnGhost} mt-3`} disabled={busy} onClick={() => run(() => officerApi.simulateDeadline(g.id, t.current_deadline!))}>
          Demo clock: pretend the current deadline has passed
        </button>
      )}
      <ErrorNote error={error ?? loadError} />
    </Card>
  );
}
