"use client";

import { useCallback, useEffect, useState } from "react";
import { useLive } from "@/lib/live";
import { useSession } from "@/lib/session";
import { officerApi, type Evidence, type EvidenceStep, type Grievance, type Recurrence, type WorkOrder } from "@/lib/officer-api";
import { btnGhost, btnPrimary, Card, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";
import { WorkOrderRow } from "./WorkOrders";

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

/** The case's work orders, and a form to send a new one when none is open. */
export function CaseWorkOrder({ g, onDone }: { g: Grievance; onDone: () => Promise<void> }) {
  const [rows, setRows] = useState<WorkOrder[]>([]);
  const [form, setForm] = useState(false);
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [checks, setChecks] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action
  const load = useCallback(() => officerApi.workOrders({ grievance_id: g.id }).then((r) => { setRows(r); setLoadError(null); }).catch((e) => setLoadError(message(e))), [g.id]);
  useLive("officer", load, ["work_orders", "grievances"], g.id);
  const canCreate = g.assigned_dept && !["RESOLVED", "CLOSED"].includes(g.status) && !rows.some((r) => r.open);

  return (
    <Card title="Work order" right={canCreate && !form ? <button type="button" className={btnGhost} onClick={() => setForm(true)}>New work order</button> : undefined}>
      {rows.length === 0 && !form && <p className="text-sm text-muted">{g.assigned_dept ? "None yet." : "Assign a department first."}</p>}
      <ul className="space-y-3">
        {rows.map((w) => <WorkOrderRow key={w.id} w={w} compact onDone={async () => { await load(); await onDone(); }} />)}
      </ul>
      {form && (
        <form className="space-y-2" onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await officerApi.createWorkOrder({ grievance_id: g.id, title: title.trim(), details: details.trim(),
              checklist: checks.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 6) });
            setForm(false);
            await load();
            await onDone();
          } catch (err) {
            setError(message(err));
          } finally {
            setBusy(false);
          }
        }}>
          <input aria-label="Work order title" className={field} placeholder="Title, e.g. Clean the blocked drain" value={title} onChange={(e) => setTitle(e.target.value)} />
          <textarea aria-label="Instructions" className={field} rows={3} required minLength={2} placeholder="What the field team must do, and where" value={details} onChange={(e) => setDetails(e.target.value)} />
          <textarea aria-label="Checklist" className={field} rows={2} placeholder="Checklist, one item per line (optional)" value={checks} onChange={(e) => setChecks(e.target.value)} />
          <div className="flex gap-2">
            <button type="submit" className={btnPrimary} disabled={busy}>Send work order</button>
            <button type="button" className={btnGhost} onClick={() => setForm(false)}>Cancel</button>
          </div>
        </form>
      )}
      <ErrorNote error={error ?? loadError} />
    </Card>
  );
}

const DECIDED = { ACCEPTED: "✓ Accepted", REJECTED: "✗ Rejected", MORE_REQUESTED: "More evidence requested" } as const;
const stamp = (iso: string) => parseUtc(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const VERDICT = { PLAUSIBLE: ["good", "looks plausible"], NEEDS_REVIEW: ["critical", "suspicious: must be checked"], MORE_EVIDENCE: ["warning", "more evidence needed"] } as const;

/** Before / after photos and the automatic comparison. It only advises: an officer accepts or rejects.
 *  Photos are private: loaded with the officer's session and shown from memory. */
export function CasePhotos({ g, onDone }: { g: Grievance; onDone: () => Promise<void> }) {
  const id = g.id;
  const [items, setItems] = useState<{ id: string; kind: string; url: string | null }[]>([]);
  const me = useSession("officer");
  const decides = me?.role === "ADMIN" || me?.department_id === "D020" || me?.level === "SUPERVISOR" || me?.level === "SENIOR"; // the server checks it too
  const [ev, setEv] = useState<Evidence | null>(null);
  const [steps, setSteps] = useState<EvidenceStep[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action
  const load = useCallback(async () => {
    const [list, e, h] = await Promise.all([officerApi.photos(id), officerApi.evidence(id), officerApi.evidenceHistory(id)]);
    setSteps(h);
    setEv(e.verdict ? e : null);
    setItems(await Promise.all(list.map(async (p) => ({ ...p, url: await officerApi.photoUrl(id, p.id) }))));
  }, [id]);
  const show = useCallback(() => load().then(() => setLoadError(null)).catch((e) => setLoadError(message(e))), [load]);
  useLive("officer", show, ["photos"], id, true); // pictures are large: not on every poll
  useEffect(() => () => items.forEach((i) => i.url && URL.revokeObjectURL(i.url)), [items]);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setNote("");
      await load();
      await onDone();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };
  const upload = (kind: "before" | "after", label: string) => (
    <label className={`${btnGhost} inline-flex cursor-pointer items-center`}>
      {label}
      <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy} onChange={(e) => {
        const f = e.target.files?.[0];
        e.target.value = "";
        if (f) void run(() => officerApi.addPhoto(id, f, kind));
      }} />
    </label>
  );
  const own = !!ev?.uploaded_by && ev.uploaded_by === me?.username; // the server refuses it too
  const v = ev ? VERDICT[ev.verdict] : null;
  return (
    <Card title="Photo evidence" right={<span className="flex flex-wrap justify-end gap-2">{busy && <span className="text-xs text-muted">Working…</span>}{upload("before", "Add before photo")}{upload("after", "Add photo of the finished work")}</span>}>
      {items.length === 0 ? <p className="text-sm text-muted">No photos.</p> : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {items.map((p) => (
            <li key={p.id}>
              {/* eslint-disable-next-line @next/next/no-img-element -- private blob URL, cannot go through the image optimiser */}
              {p.url && <img src={p.url} alt={p.kind === "before" ? "The problem before the work" : "Finished work, sent by an officer"} className={`aspect-square w-full rounded-xl border-2 object-cover ${ev && (p.id === ev.after || p.id === ev.before) ? "border-brand-700" : "border-line"}`} />}
              <p className="mt-1 text-xs text-muted">{p.kind === "before" ? "Before the work" : "After the work"}{ev && (p.id === ev.after || p.id === ev.before) ? " · compared" : ""}</p>
            </li>
          ))}
        </ul>
      )}
      {ev && v && (
        <div className="mt-3 rounded-2xl border border-line p-3 text-sm" data-testid="evidence">
          <p><StatusChip level={v[0]}>{v[1]}</StatusChip></p>
          {ev.complaint && (
            <div className="mt-2 rounded-xl bg-paper px-3 py-2">
              <p><span className="font-semibold">The complaint:</span> {ev.complaint.problem}, {ev.complaint.place}, filed {stamp(ev.complaint.filed_at)}</p>
              <p className="text-xs text-muted">{ev.complaint.question}</p>
            </div>
          )}
          {([["Matches", ev.matched], ["Suspicious", ev.suspicious], ["Not known", ev.uncertain], ["Please add", ev.ask_for]] as const).map(([title, list]) => list.length > 0 && (
            <div key={title} className="mt-2"><p className="text-xs font-semibold text-muted">{title}</p><ul className="list-disc pl-5">{list.map((x) => <li key={x}>{x}</li>)}</ul></div>
          ))}
          <p className="mt-2 text-xs text-muted">{ev.note}</p>
          {ev.decision && (
            <p className="mt-2 font-semibold">{DECIDED[ev.decision]} by {ev.decided_by}{ev.decision_note ? `: ${ev.decision_note}` : ""}</p>
          )}
          {(!ev.decision || ev.decision === "MORE_REQUESTED") && !decides && <p className="mt-2 font-semibold">Your supervisor or a senior officer decides about these photos.</p>}
          {(!ev.decision || ev.decision === "MORE_REQUESTED") && decides && own && <p className="mt-2 font-semibold">You uploaded this photo, so another supervisor or senior officer must accept it.</p>}
          {(!ev.decision || ev.decision === "MORE_REQUESTED") && decides && (
            <div className="mt-3 flex flex-wrap gap-2">
              <input aria-label="Reason for the evidence decision" className={`${field} flex-1 basis-52`} placeholder="What did you check?" value={note} onChange={(e) => setNote(e.target.value)} />
              {!own && <button type="button" className={btnPrimary} disabled={busy} onClick={() => run(() => officerApi.decideEvidence(id, "ACCEPT", note.trim()))}>Accept evidence</button>}
              <button type="button" className={btnGhost} disabled={busy} onClick={() => run(() => officerApi.decideEvidence(id, "REJECT", note.trim()))}>Reject</button>
              {!ev.decision && <button type="button" className={btnGhost} disabled={busy} onClick={() => run(() => officerApi.decideEvidence(id, "MORE", note.trim()))}>Ask for more evidence</button>}
            </div>
          )}
        </div>
      )}
      {steps.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="min-h-8 cursor-pointer font-semibold">Verification history ({steps.length})</summary>
          <ol className="mt-1 space-y-1 border-l-2 border-line pl-3" aria-label="Verification history">
            {steps.map((x, i) => (
              <li key={i}><span className="block text-xs text-muted">{stamp(x.at)} · {x.by === "SYSTEM" ? "automatic check" : x.by}</span>{x.text}{[...(x.suspicious ?? []), ...(x.ask_for ?? []).map((a) => `needs ${a}`)].map((l) => <span key={l} className="block text-xs text-muted">{l}</span>)}</li>
            ))}
          </ol>
        </details>
      )}
      <ErrorNote error={error ?? loadError} />
    </Card>
  );
}

/** Possibly one incident, but not certain: the officer decides. */
export function Suggested({ id, items, onDone }: { id: string; items: { grievance_id: string; score: number; explanation?: string }[]; onDone: () => Promise<void> }) {
  const [error, setError] = useState<string | null>(null);
  const decide = async (other: string, d: "GROUP" | "SEPARATE" | "RELATED") => {
    try {
      await officerApi.decideGrouping(id, other, d);
      await onDone();
    } catch (e) {
      setError(message(e));
    }
  };
  return (
    <Card title="Possibly the same problem">
      <p className="mb-2 text-sm text-muted">The AI is not sure enough to group these. Open the other complaint, compare, and decide. Photos side by side: see Groups.</p>
      <ul className="space-y-3">
        {items.map((s) => (
          <li key={s.grievance_id} className="space-y-1.5 text-sm">
            <a href={`/officer/grievances/${s.grievance_id}`} target="_blank" rel="noreferrer" className="font-mono text-xs font-semibold text-brand-ink underline">{s.grievance_id}</a>
            {s.explanation && <p className="text-muted">{s.explanation}</p>}
            <div className="flex flex-wrap gap-2">
              <button type="button" className={btnGhost} onClick={() => void decide(s.grievance_id, "GROUP")}>Same problem: link</button>
              <button type="button" className={btnGhost} onClick={() => void decide(s.grievance_id, "SEPARATE")}>Keep separate</button>
              <button type="button" className={btnGhost} onClick={() => void decide(s.grievance_id, "RELATED")}>Mark as related</button>
            </div>
          </li>
        ))}
      </ul>
      <ErrorNote error={error} />
    </Card>
  );
}

const KIND: Record<string, string> = { GROUPED: "grouped", SEPARATE: "kept separate", RELATED: "related, separate work", INFO_ASKED: "more information was asked", RECURS: "happened here before" };
/** What officers decided about this complaint and others, and what other citizens added to it. */
export function Relations({ id }: { id: string }) {
  const [r, setR] = useState<Awaited<ReturnType<typeof officerApi.relations>> | null>(null);
  useEffect(() => {
    officerApi.relations(id).then(setR).catch(() => {});
  }, [id]);
  if (!r?.relations.length && !r?.supporting.length) return null;
  return (
    <Card title="Connected reports">
      <ul className="space-y-1 text-sm">
        {r.relations.map((x, i) => <li key={i}><a href={`/officer/grievances/${x.other_id}`} className="font-mono text-xs font-semibold text-brand-ink underline">{x.other_id}</a>: {KIND[x.kind] ?? x.kind}{x.note && ` (${x.note})`}</li>)}
        {r.supporting.map((x, i) => <li key={`s${i}`}><b>Another citizen added:</b> {x.text}</li>)}
      </ul>
    </Card>
  );
}

/** The same kind of problem was repaired here before: link the earlier complaints. */
export function CaseRecurrence({ id }: { id: string }) {
  const [r, setR] = useState<Recurrence | null>(null);
  useEffect(() => {
    officerApi.recurrence(id).then(setR).catch(() => {});
  }, [id]);
  if (!r?.recurrence) return null;
  return (
    <Card title="It came back after a repair" right={<Pill tone="brand">problem {r.number} at this place</Pill>}>
      <ul className="space-y-1 text-sm" aria-label="Earlier problems here">
        {r.earlier.map((e, i) => (
          <li key={i}>Problem {i + 1}: {stamp(e.from)}, repaired {stamp(e.repaired_at)}. {e.ids.map((x) => (/^GRV-\d{4}-/.test(x)
            ? <a key={x} href={`/officer/grievances/${x}`} className="mr-2 font-mono text-xs font-semibold text-brand-ink underline">{x}</a>
            : <span key={x} className="mr-2 font-mono text-xs">{x}</span>))}</li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">Reported again {r.days_since_repair} days after the last repair. {r.note}</p>
      <a href="/officer/recurring" className="mt-1 inline-block text-sm font-semibold text-brand-ink underline">Possible causes and inspections</a>
    </Card>
  );
}
