"use client";

import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type CaseTask, type Department, type NewTask } from "@/lib/officer-api";
import { useSession } from "@/lib/session";
import { TaskMore } from "./TaskMore";
import { btnGhost, btnPrimary, Card, Countdown, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";

const when = (iso: string) => parseUtc(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");
const STATE: Record<string, { text: string; level: "good" | "warning" | "serious" | null }> = {
  BLOCKED: { text: "BLOCKED", level: "warning" }, STOPPED: { text: "stopped: hand-off loop", level: "serious" }, READY: { text: "READY to start", level: null }, IN_PROGRESS: { text: "in progress", level: null },
  DONE: { text: "done", level: "good" }, CANCELLED: { text: "cancelled", level: null },
};

/** One task: status, what it waits for, its hand-offs, and the actions of the department that has it. */
export function TaskRow({ t, deps, onDone, showCase }: { t: CaseTask; deps: Department[]; onDone: () => Promise<void>; showCase?: boolean }) {
  const [note, setNote] = useState("");
  const [to, setTo] = useState("");
  const [moving, setMoving] = useState(false);
  const [safe, setSafe] = useState(false);
  const me = useSession("officer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // the server checks the same: a duty officer changes only their own or an unassigned task
  const duty = me?.role !== "ADMIN" && (me?.level ?? "DUTY") === "DUTY" && me?.department_id !== "D020";
  const others = duty && Boolean(t.assigned_officer) && t.assigned_officer !== me?.username;
  const over = t.status === "DONE" || t.status === "CANCELLED";
  const run = async (fn: () => Promise<unknown>) => {
    const sent = note;
    setBusy(true);
    setError(null);
    try {
      await fn();
      setNote((now) => (now === sent ? "" : now)); // not what was typed in the meantime
      setMoving(false);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
      await onDone(); // also after a refusal: a stopped loop changes the owner
    }
  };
  const s = STATE[t.state] ?? { text: t.state, level: null };
  return (
    <li className="rounded-2xl border border-line p-3 text-sm" data-testid={`task-${t.id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">{t.title}</span>
        {s.level ? <StatusChip level={s.level}>{s.text}</StatusChip> : <Pill tone="brand">{s.text}</Pill>}
        {!t.mandatory && <Pill>optional</Pill>}
        {t.safety && <Pill tone="safe">safety first</Pill>}
        {(t.priority === "CRITICAL" || t.priority === "HIGH") && <StatusChip level="serious">{t.priority.toLowerCase()} priority</StatusChip>}
        {t.verification && <StatusChip level={t.verification === "VERIFIED" ? "good" : "warning"}>{t.verification === "VERIFIED" ? "checked" : t.verification === "PENDING" ? "waiting for a check" : "sent back"}</StatusChip>}
        <span className="ml-auto"><Countdown due={t.due_at} closed={over} /></span>
      </div>
      <p className="mt-1 text-xs text-muted">
        {t.id} · {t.department_id} · {t.owner}{t.assigned_officer ? ` (${t.assigned_officer})` : ""}
        {showCase && <> · <a className="font-semibold text-brand-ink underline" href={`/officer/grievances/${t.grievance_id}`}>{t.grievance_id}</a>{t.category ? ` · ${t.category}` : ""}{t.taluka ? ` · ${t.taluka}` : ""}</>}
      </p>
      <p className="text-xs text-muted">Created {when(t.created_at)} · changed {when(t.updated_at)} · deadline {when(t.due_at)}</p>
      {t.description && <p className="mt-1">{t.description}</p>}
      {t.waiting_for.length > 0 && <p className="mt-1 text-xs">Blocked until {t.waiting.map((w) => `${w.title} (${w.id}, ${w.department})`).join(" and ")} {t.waiting_for.length > 1 ? "are" : "is"} done.</p>}
      {t.escalation_level > 0 && !over && <p className="mt-1 text-xs font-semibold text-danger-700">Late: raised to the {t.escalation_level > 1 ? "senior officer" : "supervisor"}.</p>}
      {t.progress_note && <p className="mt-1 text-xs text-muted">Last note: {t.progress_note}</p>}
      {t.transfers.length > 0 && (
        <ol className="mt-2 space-y-0.5 border-l-2 border-line pl-3 text-xs text-muted" aria-label="Hand-offs">
          {t.transfers.map((m, i) => (
            <li key={i}>{m.from} → {m.to} {m.outcome === "STOPPED" ? "(stopped)" : m.outcome === "DECIDED" ? "(decided by a senior officer)" : ""} · {m.reason} ({m.by}, {when(m.at)})</li>
          ))}
        </ol>
      )}
      {t.loop_stopped && (
        <p className="mt-2 rounded-xl bg-danger-50 px-3 py-2 text-sm text-danger-700">
          Hand-off loop stopped. {t.owner} must decide which department does this work.
        </p>
      )}
      {!over && others && <p className="mt-2 text-xs">Assigned to {t.assigned_officer}. Your supervisor can give it to you.</p>}
      {!over && !others && (
        <div className="mt-2 space-y-2">
          <div className="flex flex-wrap gap-2">
            {t.status === "READY" && <button type="button" className={btnPrimary} disabled={busy || t.loop_stopped} onClick={() => run(() => officerApi.updateTask(t.id, "start", ""))}>Start</button>}
            <button type="button" className={btnGhost} disabled={busy} onClick={() => setMoving(!moving)}>{t.loop_stopped ? "Decide the department" : "Hand to another department"}</button>
          </div>
          {(t.status === "IN_PROGRESS" || moving || t.status === "READY") && (
            <input aria-label={`Note for ${t.id}`} className={field} value={note} onChange={(e) => setNote(e.target.value)} placeholder={moving ? "Reason for the hand-off" : "What was done"} />
          )}
          {moving ? (
            <div className="flex gap-2">
              <select aria-label={`New department for ${t.id}`} className={field} value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">Choose department…</option>
                {deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}
              </select>
              <button type="button" className={btnPrimary} disabled={busy || !to || note.trim().length < 3} onClick={() => run(() => officerApi.transferTask(t.id, to, note.trim()))}>Hand over</button>
            </div>
          ) : t.status === "IN_PROGRESS" || t.status === "READY" ? (
            <div className="flex flex-wrap items-center gap-2">
              {t.safety && <label className="flex min-h-11 basis-full items-center gap-2 font-semibold"><input type="checkbox" className="h-5 w-5" checked={safe} onChange={(e) => setSafe(e.target.checked)} /> I checked it on site: the place is safe for the next team</label>}
              {t.status === "IN_PROGRESS" && <button type="button" className={btnGhost} disabled={busy || note.trim().length < 3} onClick={() => run(() => officerApi.updateTask(t.id, "progress", note.trim()))}>Save progress</button>}
              <button type="button" className={btnPrimary} disabled={busy || t.loop_stopped || note.trim().length < 3 || (t.safety && !safe)} onClick={() => run(() => officerApi.updateTask(t.id, "complete", note.trim(), safe))}>Complete</button>
              <button type="button" className={btnGhost} disabled={busy || note.trim().length < 3} onClick={() => run(() => officerApi.updateTask(t.id, "cancel", note.trim()))}>Not needed</button>
            </div>
          ) : null}
        </div>
      )}
      <TaskMore t={t} deps={deps} duty={duty} run={run} busy={busy} />
      <ErrorNote error={error} />
    </li>
  );
}

const blank = (): NewTask => ({ title: "", department_id: "", depends_on: [], mandatory: true, due_days: null });

/** The linked department tasks of one complaint. It cannot be resolved while a mandatory task is open. */
export function CaseTasks({ id, deps, closed, readOnlyPlan, onDone }: { id: string; deps: Department[]; closed: boolean; readOnlyPlan?: boolean; onDone: () => Promise<void> }) {
  const [rows, setRows] = useState<CaseTask[]>([]);
  const [plan, setPlan] = useState<NewTask[] | null>(null);
  const [suggested, setSuggested] = useState<NewTask[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action
  const load = useCallback(() => officerApi.caseTasks(id).then((r) => {
    setRows(r.tasks);
    setSuggested(r.suggested);
    setLoadError(null);
  }).catch((e) => setLoadError(message(e))), [id]);
  useLive("officer", load, ["tasks", "grievances"], id);
  const done = async () => {
    await load();
    await onDone();
  };
  const set = (i: number, v: Partial<NewTask>) => setPlan((p) => p!.map((x, j) => (j === i ? { ...x, ...v } : x)));

  return (
    <Card title="Department tasks" right={!closed && !plan ? <button type="button" className={btnGhost} onClick={() => setPlan([blank()])}>Add task</button> : undefined}>
      {rows.length === 0 && !plan && !readOnlyPlan && <p className="text-sm text-muted">One department handles this case. Add tasks when several must work together.</p>}
      {suggested.length > 0 && !plan && !closed && (
        <div className="mt-2 rounded-2xl bg-brand-50 p-3 text-sm">
          <p className="font-semibold">Suggested plan: {suggested.map((s) => s.title).join(" · ")}</p>
          <p className="text-xs text-muted">Found from the words of the complaint. You check and approve it.</p>
          <button type="button" className={`${btnPrimary} mt-2`} onClick={() => setPlan(suggested.map((s) => ({ ...s })))}>Review the plan</button>
        </div>
      )}
      <ul className="space-y-2">
        {rows.map((t) => <TaskRow key={t.id} t={t} deps={deps} onDone={done} />)}
      </ul>
      {plan && (
        <form className="mt-3 space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            await officerApi.addTasks(id, plan);
            setPlan(null);
            await done();
          } catch (err) {
            setError(message(err));
          }
        }}>
          {plan.map((p, i) => (
            <fieldset key={i} className="space-y-2 rounded-2xl border border-line p-3">
              <legend className="px-1 text-xs font-semibold text-muted">Task {i + 1}</legend>
              <input aria-label={`Title of task ${i + 1}`} required minLength={3} className={field} placeholder="What must be done" value={p.title} onChange={(e) => set(i, { title: e.target.value })} />
              <select aria-label={`Department of task ${i + 1}`} required className={field} value={p.department_id} onChange={(e) => set(i, { department_id: e.target.value })}>
                <option value="">Choose department…</option>
                {deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}
              </select>
              {(i > 0 || rows.length > 0) && (
                <div className="flex flex-wrap gap-3 text-xs">
                  <span className="font-semibold text-muted">Starts after:</span>
                  {[...rows.filter((r) => r.status !== "CANCELLED").map((r) => ({ v: r.id as string | number, text: r.title })), ...plan.slice(0, i).map((x, j) => ({ v: j as string | number, text: x.title || `Task ${j + 1}` }))].map((o) => (
                    <label key={String(o.v)} className="flex items-center gap-1">
                      <input type="checkbox" checked={p.depends_on.includes(o.v)} onChange={(e) => set(i, { depends_on: e.target.checked ? [...p.depends_on, o.v] : p.depends_on.filter((d) => d !== o.v) })} />{o.text}
                    </label>
                  ))}
                </div>
              )}
              <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={p.mandatory} onChange={(e) => set(i, { mandatory: e.target.checked })} />Must be done before the complaint can be resolved</label>
            </fieldset>
          ))}
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={btnPrimary}>Create tasks</button>
            {plan.length < 10 && <button type="button" className={btnGhost} onClick={() => setPlan([...plan, blank()])}>One more</button>}
            <button type="button" className={btnGhost} onClick={() => setPlan(null)}>Cancel</button>
          </div>
        </form>
      )}
      <ErrorNote error={error ?? loadError} />
    </Card>
  );
}
