"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { officerApi, type Department, type Grievance, type Sort, type Summary } from "@/lib/officer-api";
import { useLive, useLiveState } from "@/lib/live";
import { isNew, isOpen, isProtected, percent, placeText, registered, ruleWord, timeLeft } from "@/lib/officer-words";
import { TALUKAS } from "@/lib/places";
import { useSession } from "@/lib/session";
import { useMedia } from "@/lib/use-media";
import { DeadlineHighway } from "../journey/DeadlineHighway";
import { Icon } from "../site/Icon";
import { DetailPanel } from "./DetailPanel";
import { AlertsPanel, GroupsPanel } from "./DeskPanels";
import { Overview, type Pick } from "./Overview";
import { btnGhost, Empty, ErrorNote, field, useNow } from "./ui";

const SORTS: [Sort, string][] = [["priority", "Highest priority"], ["newest", "Newest first"], ["oldest", "Oldest first"], ["deadline", "Nearest deadline"], ["updated", "Recently updated"]];
const STATUS_WORD: Record<string, string> = { SUBMITTED: "Registered", IN_REVIEW: "In review", ASSIGNED: "Assigned", IN_PROGRESS: "Work started", RESOLVED: "Resolved", REOPENED: "Reopened", CLOSED: "Closed" };
const late = (g: Grievance, now: number) => isOpen(g) && (timeLeft(g.due_at, now)?.hours ?? 1) < 0;
const VIEWS: [string, (g: Grievance, now: number) => boolean][] = [
  ["All", () => true],
  ["New complaints", isNew],
  ["Needs a person", (g) => g.gate.decision === "HUMAN_REVIEW"],
  ["Protected", isProtected],
  ["Sent by AI", (g) => g.gate.decision === "AUTO_ROUTE"],
  ["Overdue", late],
  ["High priority", (g) => (g.priority_score ?? 0) >= 70],
];

export function Queue() {
  const router = useRouter();
  const session = useSession("officer");
  const wide = useMedia("(min-width: 1280px)");
  const now = useNow();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [rows, setRows] = useState<Grievance[] | null>(null);
  const [deps, setDeps] = useState<Department[]>([]);
  const [filters, setFilters] = useState({ status: "", department_id: "", taluka: "", mine: "" });
  const [sort, setSort] = useState<Sort>("priority");
  const [cut, setCut] = useState(false);
  const { fresh } = useLiveState("officer");
  const [more, setMore] = useState(false);
  const [view, setView] = useState(0);
  const [only, setOnly] = useState<string[] | null>(null); // the cases of one shared bus
  const [picked, setPicked] = useState<string | null | undefined>(undefined); // undefined: take the first in the list, once
  const [held, setHeld] = useState<Grievance | null>(null); // the picked case as last seen
  const [shownCount, setShownCount] = useState(40);
  const [error, setError] = useState<string | null>(null);

  const listRef = useRef<HTMLDivElement>(null);
  const asked = useRef(0);
  const load = useCallback(async () => {
    const mine = ++asked.current; // an answer for earlier filters must not replace a newer one
    try {
      // finished cases are left out by the server, so they never use up the limit
      const [s, q] = await Promise.all([officerApi.summary(), officerApi.wholeQueue({ ...filters, sort, open_only: filters.status ? "" : "true" })]);
      if (mine !== asked.current) return;
      setSummary(s);
      setRows(q.rows);
      setCut(q.cut);
      setError(null);
    } catch (e) {
      if (mine === asked.current) setError(e instanceof Error ? e.message : "Failed to load");
    }
  }, [filters, sort]);
  useLive("officer", load, ["grievances", "incidents", "alerts"]);
  useEffect(() => {
    officerApi.departments().then(setDeps).catch(() => {});
  }, []);

  const base = (rows ?? []).filter((g) => (filters.status ? true : isOpen(g))); // finished cases only when asked for
  const list = base.filter((g) => (only ? only.includes(g.id) : VIEWS[view][1](g, now)));
  // The panel stays on one case until the officer chooses another: a new complaint at the top must not wipe a half-written reply.
  if (picked === undefined && list[0]) setPicked(list[0].id);
  const current = picked ? base.find((g) => g.id === picked) : undefined;
  if (current && current !== held) setHeld(current);
  const selected = picked ? current ?? (held?.id === picked ? held : undefined) : undefined;
  const showPanel = wide && Boolean(selected);
  const open = (g: Grievance) => (wide ? setPicked(g.id) : router.push(`/officer/grievances/${g.id}`));
  const onBus = (ids: string[]) => {
    const g = base.find((x) => x.id === ids[0]);
    if (ids.length === 1 && g) {
      setOnly(null);
      setView(0);
      open(g);
    } else {
      setOnly(ids);
      setPicked(undefined);
    }
  };
  const set = (k: keyof typeof filters) => (e: React.ChangeEvent<HTMLSelectElement>) => {
    setOnly(null);
    setPicked(undefined);
    setRows(null);
    setFilters({ ...filters, [k]: e.target.value });
  };
  const onTile = (p: Pick) => {
    setOnly(null);
    setPicked(undefined);
    const status = "status" in p ? p.status : "";
    setView("view" in p ? VIEWS.findIndex(([label]) => label === p.view) : 0);
    if (filters.status !== status) {
      setRows(null);
      setFilters({ ...filters, status });
    }
    listRef.current?.scrollIntoView({ block: "start" });
  };
  const count = (n: number, one: string, many: string) => (n === 1 ? `1 complaint ${one}` : `${n} complaints ${many}`);
  const headline = !summary ? "Loading the desk…" : summary.open === 0 ? "No open complaints. The road is clear."
    : `${count(summary.due_24h, "is due", "are due")} within 24 hours, ${summary.overdue ? `${summary.overdue} ${summary.overdue === 1 ? "is" : "are"} late` : "none is late"}.`;
  const active = Object.values(filters).filter(Boolean).length;

  return (
    <>
      <DeadlineHighway rows={(rows ?? []).filter(isOpen)} now={now} headline={headline} selected={selected?.id ?? null} onSelect={onBus} />
      <Overview onPick={onTile} />
      <div ref={listRef} className={`flex-1 scroll-mt-16 bg-white xl:grid ${showPanel ? "xl:grid-cols-[minmax(0,1fr)_minmax(24rem,31%)]" : ""}`}>
        <section aria-label="Complaint queue" className="min-w-0 px-4 py-4 lg:px-6">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Show">
            {VIEWS.map(([label, test], i) => {
              const on = !only && view === i;
              return (
                <button key={label} type="button" aria-pressed={on} onClick={() => { setOnly(null); setView(i); setPicked(undefined); setShownCount(40); }}
                  className={`min-h-11 rounded-full border-2 border-ink px-3.5 text-sm font-bold ${on ? "bg-ink text-white" : "bg-white hover:bg-mist"}`}>{label} {base.filter((g) => test(g, now)).length}</button>
              );
            })}
            <label className="ml-auto flex items-center gap-2 text-sm font-bold">Sort
              <select className={`${field} !w-auto`} value={sort} onChange={(e) => { setSort(e.target.value as Sort); setShownCount(40); }}>{SORTS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <button type="button" aria-expanded={more} onClick={() => setMore(!more)} className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 text-sm font-bold hover:bg-mist">Filters{active ? ` (${active})` : ""} <Icon name="down" className={`h-4 w-4 ${more ? "rotate-180" : ""}`} /></button>
          </div>
          {only && <p role="status" className="mt-3 flex flex-wrap items-center gap-3 rounded-2xl bg-ticket px-4 py-2 font-semibold">Showing the {only.length} complaints on this bus. <button type="button" className="min-h-11 underline underline-offset-4" onClick={() => setOnly(null)}>Show all</button></p>}
          {more && (
            <div className="mt-3 grid gap-3 rounded-2xl bg-mist p-3 sm:grid-cols-2 lg:grid-cols-4">
              {session?.role === "OFFICER" && (
                <Filter label="Show"><select className={field} value={filters.mine} onChange={set("mine")}><option value="">My department</option><option value="true">Assigned to me</option></select></Filter>
              )}
              <Filter label="Status"><select className={field} value={filters.status} onChange={set("status")}><option value="">Open cases</option>{Object.entries(STATUS_WORD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Filter>
              {(session?.role === "ADMIN" || session?.department_id === "D020") && <Filter label="Department"><select className={field} value={filters.department_id} onChange={set("department_id")}><option value="">All</option><option value="none">Not assigned yet</option>{deps.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}</select></Filter>}
              <Filter label="Taluka"><select className={field} value={filters.taluka} onChange={set("taluka")}><option value="">All</option>{TALUKAS.map((t) => <option key={t.value}>{t.value}</option>)}</select></Filter>
            </div>
          )}
          <ErrorNote error={error} />

          {rows && !list.length ? <div className="mt-4 rounded-3xl bg-mist"><Empty>{base.length ? "No complaint matches this choice." : "No complaints here yet. They arrive as soon as a citizen files one."}</Empty></div> : !rows ? (
            !error && <p role="status" className="py-10 text-center">Loading the queue…</p>
          ) : (
            <>
              {/* large screens: a table */}
              <div className="relative mt-3 hidden overflow-x-auto lg:block">
                <table className="w-full min-w-[46rem] text-left text-sm">
                  <thead><tr className="border-b-2 border-ink [&>th]:py-2 [&>th]:pr-3 [&>th]:font-bold"><th className="pl-2">Complaint</th><th>Mood</th><th>AI is sure</th><th>Decision</th><th>Time left</th><th>Priority</th><th>Status</th></tr></thead>
                  <tbody>
                    {list.slice(0, shownCount).map((g) => {
                      const on = showPanel && g.id === selected?.id;
                      return (
                        <tr key={g.id} onClick={() => open(g)} className={`cursor-pointer border-b border-line align-top [&>td]:py-2.5 [&>td]:pr-3 ${on ? "bg-brand-50" : fresh.includes(g.id) ? "bg-ticket" : "hover:bg-paper"}`}>
                          <td className={`max-w-sm border-l-4 pl-2 ${on ? "border-bus" : "border-transparent"}`}>
                            <button type="button" data-tight aria-pressed={on} onClick={(e) => { e.stopPropagation(); open(g); }} className="line-clamp-2 text-left text-[0.95rem] font-bold leading-snug hover:underline">{g.description || g.raw_text}</button>
                            <span className="mt-0.5 block text-xs">{fresh.includes(g.id) && <NewTag />}<Link href={`/officer/grievances/${g.id}`} onClick={(e) => e.stopPropagation()} className="font-semibold underline underline-offset-2">{g.id}</Link> · {placeText(g)}</span>
                            <span className="block text-xs text-muted">{g.category ?? "Unclassified"}{g.incident_id && <b className="text-ink"> · Group {g.incident_id}</b>}</span>
                            <span className="block text-xs">Registered <time dateTime={g.created_at}>{registered(g)}</time></span>
                          </td>
                          <td><Mood value={g.sentiment} /></td>
                          <td className="font-semibold tabular-nums">{percent(g.confidence)}</td>
                          <td><Decision g={g} /></td>
                          <td><TimeLeft g={g} now={now} /></td>
                          <td className="tabular-nums">{g.priority_score == null ? "-" : Math.round(g.priority_score)}</td>
                          <td className="whitespace-nowrap font-semibold">{STATUS_WORD[g.status] ?? g.status}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {/* phones: cards */}
              <ul className="mt-3 divide-y divide-line lg:hidden">
                {list.slice(0, shownCount).map((g) => (
                  <li key={g.id} className={fresh.includes(g.id) ? "bg-ticket" : ""}>
                    <Link href={`/officer/grievances/${g.id}`} className="block py-3">
                      <span className="line-clamp-2 font-bold leading-snug">{g.description || g.raw_text}</span>
                      <span className="block text-sm">{fresh.includes(g.id) && <NewTag />}{g.id} · {placeText(g)}</span>
                      <span className="block text-xs">Registered <time dateTime={g.created_at}>{registered(g)}</time></span>
                      <span className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm"><Decision g={g} /><TimeLeft g={g} now={now} /><span>{percent(g.confidence)} sure</span><Mood value={g.sentiment} /></span>
                    </Link>
                  </li>
                ))}
              </ul>
              {list.length > shownCount && <button type="button" className={`${btnGhost} mt-4`} onClick={() => setShownCount(shownCount + 40)}>Show more ({list.length - shownCount})</button>}
              {cut && <p className="mt-3 text-sm">There are more than {rows.length} complaints. The newest ones are always included; use the filters to see others.</p>}
            </>
          )}
        </section>
        {showPanel && selected && (
          <aside className="bg-mist"><DetailPanel key={selected.id} g={selected} away={!current} deps={deps} onChange={load} onClose={() => setPicked(null)} /></aside>
        )}
      </div>
      <div className="grid lg:grid-cols-2"><GroupsPanel /><AlertsPanel /></div>
    </>
  );
}

const NewTag = () => <b className="mr-1.5 rounded-md bg-ink px-1.5 text-white">New</b>;

function Filter({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-sm font-bold">{label}<span className="mt-1 block">{children}</span></label>;
}

function Decision({ g }: { g: Grievance }) {
  if (!g.gate.decision) return <span>-</span>;
  return <span><span className="block whitespace-nowrap font-bold">{g.gate.decision === "AUTO_ROUTE" ? "Sent by AI" : "Needs a person"}</span><span className="block text-xs text-muted">{ruleWord(g.gate.rule)}</span></span>;
}

function TimeLeft({ g, now }: { g: Grievance; now: number }) {
  const l = isOpen(g) ? timeLeft(g.due_at, now) : null;
  if (!l) return <span>-</span>;
  return <span className={`whitespace-nowrap font-bold ${l.hours < 12 ? "text-danger-700" : ""}`}>{l.text}</span>;
}

const FACE: Record<string, [string, string]> = {
  calm: ["#dce5d3", "M8 14.5c1.2 1.2 2.5 1.8 4 1.8s2.8-.6 4-1.8"], concerned: ["#ffe58a", "M8.5 15.5h7"],
  frustrated: ["#fadcb2", "M8 16.5c1.2-1.3 2.5-1.9 4-1.9s2.8.6 4 1.9"], distressed: ["#f0a596", "M8 17c1-2 2.5-3 4-3s3 1 4 3"],
};
function Mood({ value }: { value: string | null }) {
  const f = value ? FACE[value] : undefined;
  if (!f) return <span>-</span>;
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap capitalize">
      <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden><circle cx="12" cy="12" r="10" fill={f[0]} stroke="#1c2321" strokeWidth="1.6" /><circle cx="8.7" cy="10" r="1.2" /><circle cx="15.3" cy="10" r="1.2" /><path d={f[1]} fill="none" stroke="#1c2321" strokeWidth="1.6" strokeLinecap="round" /></svg>
      {value}
    </span>
  );
}
