"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type Department, type Grievance, type SlaRisk, type WhyCard } from "@/lib/officer-api";
import { isOpen, isProtected, percent, placeText, registered, ruleWord, whySentence } from "@/lib/officer-words";
import { Icon } from "../site/Icon";
import { btnDanger, btnGhost, btnPrimary, ErrorNote, field } from "./ui";

/** The selected case beside the queue: what the citizen said, why it is here, and the most common actions. */
export function DetailPanel({ g, away, deps, onChange, onClose }: { g: Grievance; away?: boolean; deps: Department[]; onChange: () => Promise<void>; onClose: () => void }) {
  const [why, setWhy] = useState<WhyCard | null>(null);
  const [sla, setSla] = useState<SlaRisk | null>(null);
  const [form, setForm] = useState<"assign" | "escalate" | null>(null);
  const [dept, setDept] = useState(g.assigned_dept ?? "");
  const [reason, setReason] = useState("");
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action
  const load = useCallback(async () => {
    if (g.limited) return;
    try {
      await Promise.all([officerApi.why(g.id).then(setWhy), officerApi.sla(g.id).then(setSla).catch(() => setSla(null))]);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : "Failed to load");
    }
  }, [g.id, g.limited]);
  useLive("officer", load, ["grievances"], g.id);

  const run = async (fn: () => Promise<string>) => {
    setBusy(true);
    setError(null);
    setMsg(null);
    try {
      setMsg(await fn());
      setForm(null);
      setReason("");
      await onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };
  const summary = g.description || g.raw_text;
  if (g.limited)
    return (
      <article aria-label={`Selected complaint ${g.id}`} className="space-y-4 p-4 lg:p-5">
        <div className="flex items-start justify-between gap-2"><p className="text-sm"><b>{g.id}</b></p>
          <button type="button" onClick={onClose} aria-label="Close this panel" className="-mr-2 -mt-2 grid h-11 w-11 place-items-center rounded-full hover:bg-white"><Icon name="close" /></button></div>
        <p className="font-semibold">Your department has a task in this complaint. Another department leads it.</p>
        <Link href={`/officer/grievances/${g.id}`} className={`${btnPrimary} flex items-center justify-center gap-2`}>Open your task <Icon name="arrow" className="h-4 w-4" /></Link>
      </article>
    );

  return (
    <article aria-label={`Selected complaint ${g.id}`} className="space-y-4 p-4 lg:p-5">
      <div>
        <div className="flex items-start justify-between gap-2">
          <p className="text-sm"><b>{g.id}</b> · {g.citizen_ref}</p>
          <button type="button" onClick={onClose} aria-label="Close this panel" className="-mr-2 -mt-2 grid h-11 w-11 place-items-center rounded-full hover:bg-white"><Icon name="close" /></button>
        </div>
        {away && <p role="status" className="mb-2 rounded-2xl bg-ticket px-4 py-2 text-sm font-semibold">This complaint has left your list: it is finished, or another department has it now. It stays open here until you close it.</p>}
        <h2 className="line-clamp-3 text-xl font-extrabold leading-snug">{summary}</h2>
        <p className="mt-0.5 text-sm">{placeText(g)} · {g.assigned_dept ? deps.find((d) => d.department_id === g.assigned_dept)?.department_name ?? g.assigned_dept : "no department yet"}</p>
        <p className="text-sm">Registered {registered(g)}</p>
      </div>
      <div className="rounded-2xl bg-white px-4 py-3">
        <p className="text-sm text-muted">In the citizen&apos;s words</p>
        <p className="line-clamp-5" lang={g.language === "auto" ? undefined : g.language}>{g.raw_text}</p>
      </div>
      <div className="rounded-2xl bg-ticket p-4">
        <p className="font-extrabold leading-snug">Why? {whySentence(g.gate.rule, g.gate.reason)}</p>
        <p className="mt-0.5 text-sm">Rule {g.gate.rule ?? "-"}{ruleWord(g.gate.rule) && ` (${ruleWord(g.gate.rule)})`}</p>
        {g.confidence != null && (
          <div className="mt-3">
            <div className="h-2.5 overflow-hidden rounded-full bg-white" role="meter" aria-label="AI is sure of the category" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(g.confidence * 100)}>
              <div className="h-full bg-brand-ink" style={{ width: percent(g.confidence) }} />
            </div>
            <p className="mt-1 text-sm">AI is {percent(g.confidence)} sure of the category{g.category ? `: ${g.category}` : ""}</p>
          </div>
        )}
      </div>
      {!!why?.refused_instructions?.length && <p className="rounded-2xl bg-danger-50 px-4 py-3 text-sm font-semibold text-danger-700">The text tried to give the system an order. It was refused; the complaint goes on normally.</p>}
      {why?.evidence.summary && <p className="text-sm"><b>Similar past cases:</b> {why.evidence.summary.replace(/^Similar past cases:\s*/, "")}</p>}
      {sla && isOpen(g) && <p className="text-sm"><b>Deadline:</b> {sla.explanation}</p>}

      {isOpen(g) && (
        <div className="space-y-2">
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className={btnPrimary} aria-expanded={form === "assign"} onClick={() => setForm(form === "assign" ? null : "assign")}>Assign to department</button>
            <button type="button" className={btnDanger} aria-expanded={form === "escalate"} onClick={() => setForm(form === "escalate" ? null : "escalate")}>Escalate</button>
          </div>
          {form === "assign" && (
            <div className="flex gap-2">
              <select aria-label="Department for this complaint" className={field} value={dept} onChange={(e) => setDept(e.target.value)}>
                <option value="">Choose…</option>
                {deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}
              </select>
              <button type="button" className={btnPrimary} disabled={!dept || busy} onClick={() => run(async () => { await officerApi.assign(g.id, dept); return `Assigned to ${dept}`; })}>Assign</button>
            </div>
          )}
          {form === "escalate" && (
            <div className="flex gap-2">
              <input aria-label="Reason to escalate" className={field} placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
              <button type="button" className={btnDanger} disabled={reason.trim().length < 2 || busy} onClick={() => run(async () => { await officerApi.escalate(g.id, reason.trim()); return "Escalated to the coordination cell"; })}>Send</button>
            </div>
          )}
        </div>
      )}

      <div>
        <div className="mb-1.5 flex items-center justify-between gap-2">
          <label htmlFor="panel-reply" className="text-sm font-bold">Reply to the citizen</label>
          <button type="button" className={btnGhost} disabled={busy} onClick={() => run(async () => { setReply((await officerApi.draftReply(g.id, "")).reply); return "AI draft ready. Check it before you send it."; })}>Draft with AI</button>
        </div>
        <textarea id="panel-reply" className={field} rows={4} lang={g.language} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Write here, or let the AI draft it. Nothing is sent until you approve." />
        <button type="button" className={`${btnGhost} mt-2`} disabled={reply.trim().length < 2 || busy}
          onClick={() => run(async () => {
            const { sent } = await officerApi.reply(g.id, reply.trim());
            setReply("");
            return sent.map((x) => `${x.channel.replace("_", "-")}: ${x.status === "SIMULATED" ? "not sent (no provider)" : x.status.toLowerCase()}`).join(" · ");
          })}>Approve and send</button>
        {isProtected(g) && <p className="mt-1 text-xs">Protected case: the reply goes only to the citizen&apos;s app.</p>}
      </div>
      {msg && <p role="status" className="rounded-2xl bg-white px-4 py-2 text-sm font-semibold text-brand-ink">{msg}</p>}
      <ErrorNote error={error ?? loadError} />
      <Link href={`/officer/grievances/${g.id}`} className={`${btnPrimary} flex items-center justify-center gap-2`}>Open full case <Icon name="arrow" className="h-4 w-4" /></Link>
    </article>
  );
}
