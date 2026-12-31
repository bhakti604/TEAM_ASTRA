"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type Department, type Evidence, type GroupingSuggestion, type GroupResult, type Incident, type IncidentDetail } from "@/lib/officer-api";
import { btnGhost, btnPrimary, Card, Empty, ErrorNote, field, parseUtc, Pill } from "./ui";

const DONE = new Set(["RESOLVED", "CLOSED"]);
const openCount = (d?: IncidentDetail) => d?.member_details.filter((m) => !DONE.has(m.status)).length ?? 0;

export function Incidents() {
  const [list, setList] = useState<Incident[] | null>(null);
  const [details, setDetails] = useState<Record<string, IncidentDetail>>({});
  const [results, setResults] = useState<Record<string, GroupResult>>({}); // kept here: a resolved group has no action box any more
  const [maybe, setMaybe] = useState<GroupingSuggestion[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null); // apart from `error`: a reload must not wipe the answer to an action

  const load = useCallback(async () => {
    try {
      const [l, m] = await Promise.all([officerApi.incidents(), officerApi.groupingSuggestions()]);
      setList(l);
      setMaybe(m);
      const d = await Promise.all(l.map((i) => officerApi.incident(i.id)));
      setDetails(Object.fromEntries(d.map((x) => [x.id, x])));
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : "Failed to load");
    }
  }, []);
  useLive("officer", load, ["incidents", "grievances", "photos"]);

  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">
        The Duplicate agent groups complaints about the same real-world incident: place, cause, meaning, time and photos. Every complaint keeps its own ID
        and updates. Confirm a group if it is right; split out any complaint that does not belong. After confirming, you can assign or
        resolve all of them together: every citizen gets their own message and still confirms or disputes for themselves.
      </p>
      <ErrorNote error={error ?? loadError} />
      {maybe.length > 0 && (
        <section aria-label="Possible groups" className="space-y-3">
          <h2 className="text-lg font-bold">Possible groups: your decision ({maybe.length})</h2>
          {maybe.map((s) => <Possible key={`${s.a.id}-${s.b.id}`} s={s} act={act} />)}
        </section>
      )}
      {list?.length === 0 && <Empty>No groups yet. They appear when several citizens report the same problem.</Empty>}
      {list?.map((i) => {
        const d = details[i.id];
        return (
          <Card key={i.id} title={`${i.id} · ${d?.subcategory ?? i.category_id}`}
            right={
              <div className="flex items-center gap-2">
                <Pill tone={i.confirmed_by_officer ? "brand" : "neutral"}>{i.status}</Pill>
                {!i.confirmed_by_officer && i.status !== "SPLIT" && (
                  <button type="button" className={btnPrimary} onClick={() => act(() => officerApi.confirmIncident(i.id))}>
                    Confirm group
                  </button>
                )}
              </div>
            }>
            <p className="text-sm text-ink">
              {d?.locality ? `${d.locality}, ` : ""}{i.taluka} · {i.member_count} complaints{i.priority != null ? ` · priority ${Math.round(i.priority)}` : ""} · since {parseUtc(i.created_at).toLocaleString("en-IN")}
            </p>
            {i.description && <p className="mt-2 font-semibold text-ink">{i.description}</p>}
            <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
              <Row k="Department">{i.department ?? "not assigned"}</Row>
              <Row k="Review">{{ WAITING: "waiting for an officer", CONFIRMED: "confirmed by an officer", SPLIT: "split" }[i.review]}</Row>
              {i.first_reported && <Row k="First report">{parseUtc(i.first_reported).toLocaleString("en-IN")}</Row>}
              {i.latest_reported && <Row k="Latest report">{parseUtc(i.latest_reported).toLocaleString("en-IN")}</Row>}
              {i.distinct_reports != null && <Row k="Different citizens">{i.distinct_reports}</Row>}
              {i.root_cause && <Row k="Common cause">{i.root_cause}</Row>}
              {i.recurs_from && <Row k="Happened before"><Link href={`/officer/grievances/${i.recurs_from}`} className="font-mono underline">{i.recurs_from}</Link></Row>}
            </dl>
            {i.explanation && <p className="mt-2 text-sm text-muted"><b>Why grouped:</b> {i.explanation}</p>}
            {i.status !== "SPLIT" && <Work i={i} act={act} />}
            {d && <PhotoCompare e={d.evidence} />}
            <ul className="mt-3 divide-y divide-line">
              {d?.member_details.map((m) => (
                <li key={m.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                  <Link href={`/officer/grievances/${m.id}`} className="font-mono text-xs font-semibold text-brand-ink hover:underline">{m.id}</Link>
                  <Pill>{m.status}</Pill>
                  <span className="text-xs text-muted">{m.citizen_ref}</span>
                  <span className="min-w-0 flex-1 truncate text-ink">{m.summary ?? "(details hidden: sensitive category)"}</span>
                  {i.status !== "SPLIT" && (d?.member_details.length ?? 0) > 1 && (
                    <button type="button" className={btnGhost} onClick={() => act(() => officerApi.splitIncident(i.id, m.id))}>
                      Not the same problem
                    </button>
                  )}
                </li>
              ))}
            </ul>
            {i.confirmed_by_officer && ["OPEN", "CONFIRMED"].includes(i.status) && <GroupActions id={i.id} actions={i.actions} open={openCount(d)}
              onResult={async (r) => {
                setResults((all) => ({ ...all, [i.id]: r }));
                await load();
              }} />}
            {results[i.id] && <GroupOutcome r={results[i.id]} />}
          </Card>
        );
      })}
    </div>
  );
}

/** Says exactly what happened: nothing, a part, or everything. */
function GroupOutcome({ r }: { r: GroupResult }) {
  const word = r.action === "resolve" ? "resolved" : "assigned";
  const total = r.done.length + r.skipped.length + r.failed.length;
  const all = r.done.length === total && total > 0;
  const told = r.notified.length;
  return (
    <div role="status" data-testid="group-outcome" className="mt-3 rounded-2xl bg-paper p-3 text-sm">
      <p className={`font-semibold ${all ? "text-brand-ink" : "text-ink"}`}>
        {all ? `✓ All ${total} complaints were ${word}.` : r.done.length ? `Only ${r.done.length} of ${total} complaints were ${word}.` : `No complaint was ${word}.`}
      </p>
      <p className="mt-1 text-ink">
        {word === "resolved" ? "Resolved" : "Assigned"}: {r.done.length} · Skipped: {r.skipped.length} · Failed: {r.failed.length} · Still open: {r.pending.length}
      </p>
      <p className="text-muted">
        {told === 0 ? "No citizen was told." : `${told} citizen${told === 1 ? " was" : "s were"} told about their own complaint.`}
        {told < r.done.length && ` ${r.done.length - told} could not be told: open those complaints and send a reply.`}
      </p>
      {r.skipped.map((s) => <p key={s.id} className="text-muted">{s.id} skipped: {s.reason}</p>)}
      {r.failed.map((s) => <p key={s.id} className="text-danger-700">{s.id} failed: {s.reason}</p>)}
    </div>
  );
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="flex gap-2"><dt className="shrink-0 text-muted">{k}:</dt><dd className="min-w-0 break-words text-ink">{children}</dd></div>;
}

/** Everything that has to be done, from every report. Officers can add work that nobody mentioned. */
function Work({ i, act }: { i: Incident; act: Act }) {
  const [text, setText] = useState("");
  return (
    <div className="mt-3 text-sm">
      {i.actions.length > 0 && <><p className="font-semibold">To do</p><ul className="list-disc pl-5" aria-label={`Work for ${i.id}`}>{i.actions.map((a) => <li key={a}>{a}</li>)}</ul></>}
      {["OPEN", "CONFIRMED"].includes(i.status) && (
        <form className="mt-2 flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); void act(() => officerApi.addGroupAction(i.id, text.trim())).then(() => setText("")); }}>
          <input aria-label={`Add work to ${i.id}`} className={field} placeholder="Add other work" value={text} onChange={(e) => setText(e.target.value)} />
          <button type="submit" className={btnGhost} disabled={text.trim().length < 4}>Add</button>
        </form>
      )}
    </div>
  );
}

function PhotoCompare({ e }: { e: Evidence }) {
  if (!e.photos.length) return null;
  const nth = Object.fromEntries(e.photos.map((x, n) => [x.id, n + 1]));
  const said: Record<string, string> = { identical: "the same picture", "modified copy": "one is an edited copy of the other", different: "different pictures" };
  return (
    <section className="mt-3 rounded-2xl bg-paper p-3 text-sm" aria-label="Photos of the citizens">
      <p className="font-semibold">Photos side by side</p>
      <ul className="mt-2 flex flex-wrap gap-3">
        {e.photos.map((x) => <li key={x.id} className="w-40"><CasePhoto id={x.grievance_id} pid={x.id} /><p className="mt-1 text-xs">Photo {nth[x.id]} · <span className="font-mono">{x.grievance_id}</span></p>{!!x.shows?.length && <p className="text-xs text-muted">Shows: {x.shows.join(", ")}</p>}</li>)}
      </ul>
      {e.pairs.map((x) => <p key={x.a + x.b} className="mt-1">Photos {nth[x.a]} and {nth[x.b]}: {said[x.relation]}</p>)}
      <p className="mt-1 text-muted">Different pictures are normal: people stand in different places. {!e.image_understanding && "No image model is set up, so the content of the photos was not read. Please look at them yourself."}</p>
    </section>
  );
}

export function CasePhoto({ id, pid }: { id: string; pid: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let gone = false;
    officerApi.photoUrl(id, pid).then((u) => {
      if (gone) return u ? URL.revokeObjectURL(u) : undefined;
      url = u;
      setSrc(u);
    }).catch(() => {});
    return () => {
      gone = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, pid]);
  // eslint-disable-next-line @next/next/no-img-element -- a private photo from memory
  return src ? <img src={src} alt={`Photo sent with ${id}`} className="h-28 w-40 rounded-xl object-cover" /> : <span className="block h-28 w-40 animate-pulse rounded-xl bg-white" />;
}

type Act = (fn: () => Promise<unknown>) => Promise<void>;
/** Not certain enough to group. An officer groups, keeps apart, marks as related or asks the citizen. */
function Possible({ s, act }: { s: GroupingSuggestion; act: Act }) {
  const [note, setNote] = useState("");
  const decide = (d: "GROUP" | "SEPARATE" | "RELATED" | "ASK") => act(() => officerApi.decideGrouping(s.a.id, s.b.id, d, note.trim()));
  return (
    <Card title={`${s.a.id} and ${s.b.id}`} right={s.asked ? <Pill>citizen was asked</Pill> : undefined}>
      <div className="grid gap-3 md:grid-cols-2">
        {[s.a, s.b].map((x) => (
          <div key={x.id} className="rounded-2xl bg-paper p-3 text-sm">
            <Link href={`/officer/grievances/${x.id}`} className="font-mono text-xs font-semibold text-brand-ink underline">{x.id}</Link>
            <p className="mt-1 text-ink">{x.summary}</p>
            <p className="text-muted">{[x.locality, x.taluka].filter(Boolean).join(", ")} · {parseUtc(x.created_at).toLocaleString("en-IN")}{x.incident_id ? ` · in ${x.incident_id}` : ""}</p>
          </div>
        ))}
      </div>
      {s.explanation && <p className="mt-2 text-sm">{s.explanation}</p>}
      <PhotoCompare e={s.evidence} />
      <input aria-label={`Note about ${s.a.id} and ${s.b.id}`} className={`${field} mt-3`} placeholder={`Note, or your question to the citizen of ${s.a.id}`} value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className={btnPrimary} onClick={() => void decide("GROUP")}>Group complaints</button>
        <button type="button" className={btnGhost} onClick={() => void decide("SEPARATE")}>Keep separate</button>
        <button type="button" className={btnGhost} onClick={() => void decide("RELATED")}>Mark as related</button>
        <button type="button" className={btnGhost} disabled={note.trim().length < 5} onClick={() => void decide("ASK")}>Request additional information</button>
      </div>
    </Card>
  );
}

function GroupActions({ id, actions, open, onResult }: { id: string; actions: string[]; open: number; onResult: (r: GroupResult) => Promise<void> }) {
  const [deps, setDeps] = useState<Department[]>([]);
  const [dept, setDept] = useState("");
  const [checked, setChecked] = useState<string[]>([]);
  const all = actions.length < 2 || actions.every((a) => checked.includes(a));
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    officerApi.departments().then(setDeps).catch(() => {});
  }, []);
  const run = async (fn: () => Promise<GroupResult>) => {
    setBusy(true);
    setError(null);
    try {
      await onResult(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-3 rounded-2xl bg-paper p-3">
      <p className="text-sm font-semibold">Act on the {open} open complaint{open === 1 ? "" : "s"} together</p>
      <div className="mt-2 grid gap-2 md:grid-cols-2">
        <div className="flex gap-2">
          <select aria-label="Department for the group" className={field} value={dept} onChange={(e) => setDept(e.target.value)}>
            <option value="">Department…</option>
            {deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
          </select>
          <button type="button" className={btnGhost} disabled={busy || !dept} onClick={() => run(() => officerApi.assignIncident(id, dept))}>Assign&nbsp;all</button>
        </div>
        <div className="flex gap-2">
          <input aria-label="What was done for the group" className={field} placeholder="What was done" value={text} onChange={(e) => setText(e.target.value)} />
          <button type="button" className={btnPrimary} disabled={busy || text.trim().length < 2 || !all} onClick={() => run(() => officerApi.resolveIncident(id, text.trim(), checked))}>Resolve&nbsp;all</button>
        </div>
      </div>
      {actions.length > 1 && (
        <fieldset className="mt-2 text-sm">
          <legend className="font-semibold">Before you resolve: what is really finished?</legend>
          {actions.map((a) => <label key={a} className="flex min-h-9 items-center gap-2"><input type="checkbox" className="h-5 w-5" checked={checked.includes(a)} onChange={(e) => setChecked((c) => (e.target.checked ? [...c, a] : c.filter((x) => x !== a)))} /> {a}</label>)}
        </fieldset>
      )}
      <ErrorNote error={error} />
    </div>
  );
}
