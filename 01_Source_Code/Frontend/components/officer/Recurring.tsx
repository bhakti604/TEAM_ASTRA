"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { officerApi, type Pattern, type Recurring as Data } from "@/lib/officer-api";
import { btnGhost, btnPrimary, Card, ErrorNote, field, parseUtc, Pill, StatusChip } from "./ui";

const day = (iso: string) => parseUtc(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
// GRV-2026-00012 is a case with a page; GRV-00576 is a record of the supplied history, which has none
const Id = ({ id }: { id: string }) => (/^GRV-\d{4}-/.test(id) ? <Link href={`/officer/grievances/${id}`} className="font-mono text-xs font-semibold text-brand-ink underline">{id}</Link> : <span className="font-mono text-xs">{id}</span>);

function Episodes({ p }: { p: Pattern }) {
  return (
    <ol className="mt-3 space-y-2 border-l-2 border-line pl-3 text-sm">
      {p.episodes.map((e, i) => (
        <li key={i}>
          <span className="font-semibold">Problem {i + 1}: {day(e.from)}{day(e.to) !== day(e.from) ? ` to ${day(e.to)}` : ""}</span> · {e.reports} report{e.reports > 1 ? "s" : ""} · {e.repaired_at ? `repaired ${day(e.repaired_at)}` : "not repaired yet"}
          <span className="flex flex-wrap gap-2">{e.ids.map((x) => <Id key={x} id={x} />)}</span>
          {p.gaps_days?.[i] !== undefined && <span className="text-xs text-muted">{p.gaps_days[i]} days later:</span>}
        </li>
      ))}
    </ol>
  );
}

function PatternCard({ p, onDone }: { p: Pattern; onDone: () => Promise<unknown> }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
      setNote("");
      await onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  };
  const i = p.inspection;
  return (
    <Card title={`${p.category} · ${p.locality}, ${p.taluka}`} right={<Pill tone="brand">{p.separate_problems} separate problems</Pill>}>
      <Episodes p={p} />
      <div className="mt-3 rounded-2xl bg-saffron-100 p-3 text-sm">
        <p><span className="font-semibold">Possible cause (not confirmed):</span> {p.possible_cause}.</p>
        <p className="mt-1">Other explanations: {p.other_explanations?.join("; ")}.</p>
        {p.related?.map((r) => <p key={r.category_id} className="mt-1">Also here: {r.category} ({r.ids.map((x, n) => `${x}, ${day(r.dates[n])}`).join("; ")}). {r.possible_link}.</p>)}
        {!!p.evidence?.length && <><p className="mt-2 font-semibold">What this is based on</p><ol className="list-decimal pl-5">{p.evidence.map((e) => <li key={e}>{e}</li>)}</ol></>}
        {p.confidence && (
          <div className="mt-2" data-testid="confidence">
            <p><span className="font-semibold">How sure:</span> that it keeps coming back: <b>{p.confidence.pattern}</b> · about the cause: <b>{p.confidence.cause}</b></p>
            <ul className="list-disc pl-5 text-xs">{p.confidence.why.map((w) => <li key={w}>{w}</li>)}</ul>
          </div>
        )}
        <p className="mt-2 text-xs">{p.uncertainty}</p>
      </div>
      {!i ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <input aria-label={`Note about ${p.locality}`} className={`${field} flex-1 basis-60`} placeholder={`${p.suggestion}? Add a note`} value={note} onChange={(e) => setNote(e.target.value)} />
          <button type="button" className={btnPrimary} onClick={() => run(() => officerApi.decideInspection(p.key!, true, note))}>Approve inspection</button>
          <button type="button" className={btnGhost} disabled={note.trim().length < 3} onClick={() => run(() => officerApi.decideInspection(p.key!, false, note))}>Not needed</button>
        </div>
      ) : (
        <div className="mt-3 space-y-2 text-sm">
          <p><StatusChip level={i.status === "DONE" ? "good" : "warning"}>inspection {i.status.toLowerCase()}</StatusChip> by {i.decided_by}{i.due_at ? `, due ${day(i.due_at)}` : ""}{i.note ? `: ${i.note}` : ""}</p>
          {i.finding && <p><span className="font-semibold">Found on site:</span> {i.finding}</p>}
          {i.status === "APPROVED" && (
            <div className="flex gap-2">
              <input aria-label={`Finding for ${p.locality}`} className={field} placeholder="What did the inspection find?" value={note} onChange={(e) => setNote(e.target.value)} />
              <button type="button" className={btnPrimary} disabled={note.trim().length < 5} onClick={() => run(() => officerApi.inspectionFinding(i.id, note.trim()))}>Save finding</button>
            </div>
          )}
        </div>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}

/** Problems that came back after a repair, kept apart from many reports of one problem. */
export function Recurring() {
  const [d, setD] = useState<Data | null>(null);
  const [days, setDays] = useState("365");
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.recurring(days).then(setD).catch((e) => setError(e.message)), [days]);
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="flex-1 basis-80 text-sm text-muted">{d?.rule}</p>
        <select aria-label="Period" className={`${field} sm:w-44`} value={days} onChange={(e) => setDays(e.target.value)}>
          <option value="180">Last 6 months</option><option value="365">Last 12 months</option><option value="730">Last 2 years</option>
        </select>
      </div>
      <ErrorNote error={error} />
      {!d && !error && <p className="text-muted">Loading…</p>}
      {!!d?.areas?.length && (
        <Card title="Places where problems keep coming back">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm" aria-label="Recurring places">
              <thead className="text-xs text-muted"><tr>{["Place", "Separate problems", "Reports", "Kinds of problem", "Last report"].map((h) => <th key={h} className="border-b border-line px-2 py-1.5">{h}</th>)}</tr></thead>
              <tbody>
                {d.areas.slice(0, 10).map((a) => (
                  <tr key={`${a.taluka}|${a.locality}`} className="border-b border-line last:border-0">
                    <td className="px-2 py-1.5 font-semibold">{a.locality}, {a.taluka}</td><td className="px-2 py-1.5 tabular-nums">{a.separate_problems}</td>
                    <td className="px-2 py-1.5 tabular-nums">{a.reports}</td><td className="px-2 py-1.5">{a.categories.join(", ")}</td><td className="whitespace-nowrap px-2 py-1.5">{day(a.last)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-muted">Counted by area name. <Link href="/officer/map" className="font-semibold text-brand-ink underline">See all complaints on the map</Link></p>
        </Card>
      )}
      {d && <h2 className="text-lg font-bold">Came back after a repair ({d.total}{d.total > d.recurring.length ? `, showing ${d.recurring.length}` : ""})</h2>}
      {d?.recurring.length === 0 && <p className="text-muted">No recurring problem in this period.</p>}
      <div className="grid gap-4 xl:grid-cols-2">{d?.recurring.map((p) => <PatternCard key={p.key} p={p} onDone={load} />)}</div>
      {!!d?.one_problem_many_reports.length && (
        <>
          <h2 className="pt-4 text-lg font-bold">One problem, many reports (not recurring)</h2>
          <div className="grid gap-4 xl:grid-cols-2">
            {d.one_problem_many_reports.map((p) => (
              <Card key={`${p.category_id}${p.taluka}${p.locality}`} title={`${p.category} · ${p.locality}, ${p.taluka}`} right={<Pill>{p.reports} reports</Pill>}>
                <p className="text-sm text-muted">{p.why}</p>
                <Episodes p={p} />
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
