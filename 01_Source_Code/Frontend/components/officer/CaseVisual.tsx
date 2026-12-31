"use client";

import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type CaseVisual, type Category, type Grievance } from "@/lib/officer-api";
import { CasePhoto } from "./Incidents";
import { btnGhost, btnPrimary, Card, ErrorNote, field, parseUtc, StatusChip } from "./ui";

const SAID = {
  CONFIRMED: ["good", "Confirmed by the citizen"], PARTLY_CONFIRMED: ["good", "Partly confirmed: the citizen reported only this"],
  DESCRIBED_BY_CITIZEN: ["warning", "Not confirmed: the citizen described the problem in their own words"],
} as const;

function List({ title, items }: { title: string; items: string[] }) {
  return items.length ? <div><dt className="text-xs text-muted">{title}</dt><dd><ul className="list-disc pl-5">{items.map((x) => <li key={x}>{x}</li>)}</ul></dd></div> : null;
}

/** What an image model read from the citizen's photo. A suggestion for the officer, who can correct it; every correction is kept. */
export function CaseVisualCard({ g, cats, onDone }: { g: Grievance; cats: Category[]; onDone: () => Promise<void> }) {
  const [d, setD] = useState<CaseVisual | null>(null);
  const [form, setForm] = useState<{ code: string; category: string; note: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => officerApi.visual(g.id).then(setD).catch(() => setD(null)), [g.id]); // a department with only a task does not see this
  useLive("officer", load, ["photos", "grievances"], g.id);
  if (!d?.available) return null;
  const nameOf = (code: string) => (code === "none" ? "no civic problem in the photo" : d.choices.find((x) => x.code === code)?.name ?? code);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setBusy(true);
    setError(null);
    try {
      setD(await officerApi.correctVisual(g.id, { code: form.code, category_id: form.category || null, note: form.note }));
      setForm(null);
      await onDone();
    } catch (x) {
      setError(x instanceof Error ? x.message : "Failed");
    } finally {
      setBusy(false);
    }
  };
  const said = d.citizen ? SAID[d.citizen] : null;
  return (
    <Card title="AI Visual Analysis" right={g.status !== "CLOSED" && !form ? <button type="button" className={btnGhost} onClick={() => setForm({ code: "", category: "", note: "" })}>Correct this reading</button> : undefined}>
      <div data-testid="case-visual" className="space-y-3 text-sm">
        {said && <p><StatusChip level={said[0]}>{said[1]}</StatusChip></p>}
        {d.photos.length > 0
          ? <ul className="flex flex-wrap gap-3">{d.photos.map((x) => <li key={x.id} className="w-40"><CasePhoto id={g.id} pid={x.id} />{!!x.observations?.length && <p className="text-xs text-muted">Shows: {x.observations.join(", ")}</p>}</li>)}</ul>
          : d.started_with_photo && <p className="text-muted">The photo has not arrived from the citizen&apos;s phone yet.</p>}
        {d.correction && (
          <p className="rounded-xl bg-saffron-100 px-3 py-2"><b>Corrected to: {nameOf(d.correction.code)}</b> by {d.correction.by}. {d.correction.note}</p>
        )}
        {d.problems.map((x) => (
          <dl key={x.code} className="grid gap-2 rounded-xl bg-paper px-3 py-2 sm:grid-cols-2">
            <div className="sm:col-span-2"><dt className="text-xs text-muted">Detected problem</dt><dd className="font-semibold">{x.name}</dd><dd>{x.description}</dd></div>
            <List title="Directly visible" items={x.visible} />
            <List title="Assumed, not proven" items={x.inferred} />
            <div><dt className="text-xs text-muted">Suggested category</dt><dd>{x.category ? `${x.category_id} · ${x.category}` : "none"}</dd></div>
            <div><dt className="text-xs text-muted">Suggested department</dt><dd>{x.department_id ?? "none"}</dd></div>
          </dl>
        ))}
        <dl className="grid gap-2 sm:grid-cols-2">
          <List title="Objects in the photo" items={d.objects} />
          <List title="Cannot be seen in the photo" items={d.cannot_be_seen} />
        </dl>
        {d.incident && <p><b>Grouped in {d.incident.id}</b> ({d.incident.members} complaints). {d.incident.explanation}</p>}
        {d.related.length > 0 && <div><p className="font-semibold">Possibly the same incident</p><ul className="list-disc pl-5">{d.related.map((x) => <li key={x.grievance_id}><span className="font-mono">{x.grievance_id}</span>: {x.explanation}</li>)}</ul></div>}
        {form && (
          <form onSubmit={save} className="space-y-2 rounded-xl border-2 border-line p-3">
            <label className="block font-semibold">What does the photo really show?
              <select required className={`${field} mt-1 font-normal`} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })}>
                <option value="">Choose</option>
                {d.choices.map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}
                <option value="none">no civic problem in the photo</option>
              </select>
            </label>
            <label className="block font-semibold">Category of the complaint
              <select className={`${field} mt-1 font-normal`} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                <option value="">Leave as it is ({d.category_now ?? "none"})</option>
                {cats.filter((x) => x.category_id !== d.category_id_now).map((x) => <option key={x.category_id} value={x.category_id}>{x.category_id} · {x.category} / {x.subcategory}</option>)}
              </select>
            </label>
            <label className="block font-semibold">Reason
              <input required minLength={5} maxLength={500} className={`${field} mt-1 font-normal`} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
            </label>
            <div className="flex gap-2"><button type="submit" disabled={busy} className={btnPrimary}>Save correction</button><button type="button" className={btnGhost} onClick={() => setForm(null)}>Cancel</button></div>
          </form>
        )}
        {d.history.length > 0 && <details><summary className="min-h-8 cursor-pointer font-semibold">Corrections ({d.history.length})</summary><ul className="list-disc pl-5">{d.history.map((x) => <li key={x.at}>{parseUtc(x.at).toLocaleString("en-IN")}: {x.text}. {x.note}</li>)}</ul></details>}
        <p className="text-xs text-muted">{d.note}{d.model && ` Model: ${d.model}.`}</p>
        <ErrorNote error={error} />
      </div>
    </Card>
  );
}
