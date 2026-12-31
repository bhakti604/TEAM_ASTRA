"use client";

import { useState } from "react";
import { useSession } from "@/lib/session";
import { officerApi, type CaseTask, type Department, type OfficerAccount } from "@/lib/officer-api";
import { btnGhost, btnPrimary, field, parseUtc } from "./ui";

const when = (iso: string) => parseUtc(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
type Form = "ask" | "answer" | "assist" | "reassign";

/** Questions, help from another department, photos, reassignment, the supervisor's check and the full history of a task. */
export function TaskMore({ t, deps, duty, run, busy }: { t: CaseTask; deps: Department[]; duty: boolean; run: (fn: () => Promise<unknown>) => Promise<void>; busy: boolean }) {
  const me = useSession("officer");
  const [form, setForm] = useState<Form | null>(null);
  const [text, setText] = useState("");
  const [dept, setDept] = useState("");
  const [title, setTitle] = useState("");
  const [blocking, setBlocking] = useState(true);
  const [people, setPeople] = useState<OfficerAccount[]>([]);
  const [who, setWho] = useState("");
  const [photo, setPhoto] = useState<string | null>(null);
  const over = t.status === "DONE" || t.status === "CANCELLED";
  const asked = t.updates.findLast((u) => u.kind === "CLARIFICATION" || u.kind === "ANSWER")?.kind === "CLARIFICATION";
  const show = (f: Form) => {
    setForm(form === f ? null : f);
    setText("");
    if (f === "reassign" && !people.length) officerApi.officers().then(setPeople).catch(() => {});
  };
  const send = (fn: () => Promise<unknown>) => run(async () => { await fn(); setForm(null); setText(""); setTitle(""); });
  const canCheck = !duty && t.verification === "PENDING" && t.completed_by !== me?.username;
  return (
    <div className="mt-2 space-y-2">
      {canCheck && (
        <div className="space-y-2 rounded-2xl bg-ticket p-3">
          <p className="font-bold">Check the finished work</p>
          <input aria-label={`Check of ${t.id}`} className={field} placeholder="What did you check?" value={text} onChange={(e) => setText(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <button type="button" className={btnPrimary} disabled={busy || text.trim().length < 3} onClick={() => send(() => officerApi.verifyTask(t.id, true, text.trim()))}>Work is right</button>
            <button type="button" className={btnGhost} disabled={busy || text.trim().length < 3} onClick={() => send(() => officerApi.verifyTask(t.id, false, text.trim()))}>Send back</button>
          </div>
        </div>
      )}
      {!over && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={btnGhost} onClick={() => show("ask")}>Ask a question</button>
          {asked && <button type="button" className={btnGhost} onClick={() => show("answer")}>Answer the question</button>}
          <button type="button" className={btnGhost} onClick={() => show("assist")}>Ask another department for help</button>
          {!duty && <button type="button" className={btnGhost} onClick={() => show("reassign")}>Give to an officer</button>}
          <label className={`${btnGhost} inline-flex cursor-pointer items-center`}>Add photo
            <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy} onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void run(async () => { const r = await officerApi.addTaskPhoto(t.id, f); setPhoto(r.problem ? `Photo saved, but check it: ${r.problem}` : "Photo saved."); });
            }} /></label>
        </div>
      )}
      {photo && <p role="status" className="text-xs font-semibold">{photo}</p>}
      {(form === "ask" || form === "answer") && (
        <div className="flex gap-2"><input aria-label={form === "ask" ? `Question about ${t.id}` : `Answer for ${t.id}`} className={field} value={text} onChange={(e) => setText(e.target.value)} />
          <button type="button" className={btnPrimary} disabled={busy || text.trim().length < 3} onClick={() => send(() => (form === "ask" ? officerApi.clarifyTask : officerApi.answerTask)(t.id, text.trim()))}>Send</button></div>
      )}
      {form === "assist" && (
        <div className="space-y-2 rounded-2xl bg-mist p-3">
          <select aria-label={`Department to help with ${t.id}`} className={field} value={dept} onChange={(e) => setDept(e.target.value)}><option value="">Choose department…</option>
            {deps.filter((d) => d.department_id !== t.department_id).map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}</select>
          <input aria-label={`Work needed for ${t.id}`} className={field} placeholder="What must they do" value={title} onChange={(e) => setTitle(e.target.value)} />
          <input aria-label={`Details for ${t.id}`} className={field} placeholder="What they need to know, without personal details" value={text} onChange={(e) => setText(e.target.value)} />
          <label className="flex items-center gap-2"><input type="checkbox" checked={blocking} onChange={(e) => setBlocking(e.target.checked)} /> Our task waits until they are done</label>
          <button type="button" className={btnPrimary} disabled={busy || !dept || title.trim().length < 3 || text.trim().length < 3} onClick={() => send(() => officerApi.assistTask(t.id, { department_id: dept, title: title.trim(), description: text.trim(), blocking }))}>Ask for help</button>
        </div>
      )}
      {form === "reassign" && (
        <div className="space-y-2 rounded-2xl bg-mist p-3">
          <select aria-label={`Officer for ${t.id}`} className={field} value={who} onChange={(e) => setWho(e.target.value)}><option value="">Choose officer…</option>
            {people.filter((p) => p.active && p.role === "OFFICER" && p.department_id === t.department_id).map((p) => <option key={p.username} value={p.username}>{p.name}</option>)}</select>
          <input aria-label={`Reason to reassign ${t.id}`} className={field} placeholder="Reason" value={text} onChange={(e) => setText(e.target.value)} />
          <button type="button" className={btnPrimary} disabled={busy || !who || text.trim().length < 3} onClick={() => send(() => officerApi.reassignTask(t.id, who, text.trim()))}>Give the task</button>
        </div>
      )}
      {t.updates.length > 0 && (
        <details><summary className="min-h-8 cursor-pointer text-xs font-bold">History ({t.updates.length})</summary>
          <ol className="space-y-1 border-l-2 border-line pl-3 text-xs">{t.updates.map((u, i) => <li key={i}><b>{u.kind.toLowerCase().replace(/_/g, " ")}</b>{u.note ? `: ${u.note}` : ""} <span className="text-muted">({u.by}, {when(u.at)})</span></li>)}</ol></details>
      )}
    </div>
  );
}
