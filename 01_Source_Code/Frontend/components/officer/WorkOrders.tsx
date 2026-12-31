"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type WorkOrder } from "@/lib/officer-api";
import { btnGhost, btnPrimary, Countdown, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";

const LABEL: Record<string, { text: string; level: "good" | "warning" | "serious" | "critical" }> = {
  CREATED: { text: "Created", level: "warning" }, SENT: { text: "Waiting for the team", level: "warning" },
  SEND_FAILED: { text: "Department not reached", level: "serious" }, ACCEPTED: { text: "Work started", level: "warning" },
  COMPLETED: { text: "Completed", level: "good" }, FAILED: { text: "Could not be done", level: "critical" },
};

export function WorkOrderRow({ w, compact, onDone }: { w: WorkOrder; compact?: boolean; onDone: () => Promise<void> }) {
  const [mode, setMode] = useState<"" | "COMPLETED" | "FAILED">("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const st = LABEL[w.status] ?? { text: w.status, level: "warning" as const };
  const act = async (status: "ACCEPTED" | "COMPLETED" | "FAILED") => {
    setBusy(true);
    setError(null);
    try {
      await officerApi.updateWorkOrder(w.id, status, note.trim());
      setMode("");
      setNote("");
      await onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="rounded-2xl border border-line bg-white p-4" data-testid={`wo-${w.id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm font-bold">{w.id}</span>
        <StatusChip level={st.level}>{st.text}</StatusChip>
        {w.response?.delivery === "SIMULATED" && <Pill>webhook simulated</Pill>}
        {!compact && (
          <>
            <Link href={`/officer/grievances/${w.grievance_id}`} className="font-mono text-xs font-semibold text-brand-ink hover:underline">{w.grievance_id}</Link>
            {w.incident_id && <Pill tone="brand">group {w.incident_id}</Pill>}
            <span className="ml-auto text-sm"><Countdown due={w.due_at} closed={!w.open} /></span>
          </>
        )}
      </div>
      <p className="mt-2 font-semibold text-ink">{w.title ?? "Work order"}</p>
      {!compact && <p className="text-xs text-muted">{w.category} · {[w.locality, w.taluka].filter(Boolean).join(", ") || "place hidden"} · {w.department_id}</p>}
      {w.instructions && <p className="mt-1 whitespace-pre-line text-sm text-ink">{w.instructions}</p>}
      {w.checklist.length > 0 && <ul className="mt-2 list-inside list-disc text-sm text-muted">{w.checklist.map((c) => <li key={c}>{c}</li>)}</ul>}
      <p className="mt-2 text-xs text-muted">
        Written by {w.drafted_by ?? "—"} · {parseUtc(w.created_at).toLocaleString("en-IN")}
        {w.estimated_days ? ` · about ${w.estimated_days} day(s)` : ""}
      </p>
      {w.completion_note && <p className="mt-2 rounded-xl bg-paper px-3 py-2 text-sm">{w.completed_by}: {w.completion_note}</p>}
      {w.open && !mode && (
        <div className="mt-3 flex flex-wrap gap-2">
          {w.status !== "ACCEPTED" && <button type="button" className={btnGhost} disabled={busy} onClick={() => act("ACCEPTED")}>Start work</button>}
          <button type="button" className={btnPrimary} disabled={busy} onClick={() => setMode("COMPLETED")}>Mark completed</button>
          <button type="button" className={btnGhost} disabled={busy} onClick={() => setMode("FAILED")}>Cannot be done</button>
        </div>
      )}
      {mode && (
        <div className="mt-3 flex flex-wrap gap-2">
          <input aria-label={mode === "COMPLETED" ? "What was done" : "Why it cannot be done"} className={`${field} flex-1`} value={note}
            placeholder={mode === "COMPLETED" ? "What was done (the citizen will see this)" : "Why it cannot be done"} onChange={(e) => setNote(e.target.value)} />
          <button type="button" className={btnPrimary} disabled={busy || note.trim().length < 2} onClick={() => act(mode)}>Save</button>
          <button type="button" className={btnGhost} onClick={() => setMode("")}>Cancel</button>
        </div>
      )}
      <ErrorNote error={error} />
    </li>
  );
}

export function WorkOrders() {
  const [open, setOpen] = useState(true);
  const [rows, setRows] = useState<WorkOrder[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      setRows(await officerApi.workOrders({ open_only: open }));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load");
    }
  }, [open]);
  useLive("officer", load, ["work_orders", "grievances"]);
  return (
    <div className="space-y-4">
      <div className="flex gap-2">
        {[true, false].map((v) => (
          <button key={String(v)} type="button" aria-pressed={open === v} onClick={() => setOpen(v)} className={open === v ? btnPrimary : btnGhost}>
            {v ? "Open" : "All"}
          </button>
        ))}
      </div>
      <p className="text-sm text-muted">Completing a work order marks the complaint resolved and asks the citizen to confirm or dispute. It never closes a case.</p>
      <ErrorNote error={error} />
      {rows?.length === 0 && <p className="text-muted">No {open ? "open " : ""}work orders.</p>}
      <ul className="grid gap-4 xl:grid-cols-2">{rows?.map((w) => <WorkOrderRow key={w.id} w={w} onDone={load} />)}</ul>
    </div>
  );
}
