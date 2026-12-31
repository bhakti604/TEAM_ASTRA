"use client";

import type { Grievance } from "@/lib/officer-api";
import { isProtected, shortName, timeLeft } from "@/lib/officer-words";
import { useMedia } from "@/lib/use-media";
import { MiniBus } from "../illustrations/Bus";

interface Spot { x: number; late: boolean; items: { g: Grievance; hours: number }[] }
const SPAN = 48; // hours shown on the road; later cases wait at its start

/** Open cases as buses driving to their deadline. Cases close in time share one bus with a number. */
export function DeadlineHighway({ rows, now, headline, selected, onSelect }: {
  rows: Grievance[];
  now: number;
  headline: string;
  selected: string | null;
  onSelect: (ids: string[]) => void;
}) {
  const narrow = useMedia("(max-width: 767px)");
  const tablet = useMedia("(max-width: 1279px)");
  const gap = narrow ? 24 : tablet ? 13 : 8.5; // wide enough for the longest label
  const items = rows.flatMap((g) => {
    const l = timeLeft(g.due_at, now);
    return l ? [{ g, hours: l.hours }] : [];
  }).sort((a, b) => b.hours - a.hours);
  const spots: Spot[] = [];
  for (const it of items.filter((i) => i.hours >= 0)) {
    const x = 4 + (1 - Math.min(it.hours, SPAN) / SPAN) * 91;
    const prev = spots.at(-1);
    if (prev && x - prev.x < gap) prev.items.push(it);
    else spots.push({ x, late: false, items: [it] });
  }
  const late = items.filter((i) => i.hours < 0);
  const marks = narrow ? [48, 24, 0] : [48, 36, 24, 12, 0];

  const bus = (s: Spot) => {
    const { items: list } = s, first = list[0].g, n = list.length;
    const allProtected = list.every((i) => isProtected(i.g));
    const tone = allProtected ? "protected" : s.late || list.some((i) => i.hours < 12) ? "yellow" : "red";
    const name = n === 1 ? shortName(first) : `${n} cases`;
    const when = timeLeft(list[n - 1].g.due_at, now)!.text;
    const on = list.some((i) => i.g.id === selected);
    return (
      <button key={first.id} type="button" onClick={() => onSelect(list.map((i) => i.g.id))} aria-pressed={on}
        aria-label={n === 1 ? `${name}, ${first.id}, ${s.late ? when : `${when} left`}` : `${n} cases, the first ${s.late ? when : `with ${when} left`}: show them in the queue`}
        style={s.late ? undefined : { left: `${s.x}%` }}
        className={`flex flex-col items-center rounded-2xl p-1 transition-[left] duration-700 hover:-translate-y-0.5 ${s.late ? "relative" : "absolute top-0 -translate-x-1/2"}`}>
        <span className={`whitespace-nowrap rounded-lg px-1.5 text-xs font-bold leading-5 ${on ? "bg-ink text-white" : s.late ? "bg-sun text-ink" : "bg-white text-ink"}`}>{name}</span>
        <span className="relative mt-1"><MiniBus tone={tone} className="h-12 w-11" />
          {n > 1 && <span aria-hidden className="absolute -right-2 -top-1 min-w-5 rounded-full bg-ink px-1 text-center text-xs font-bold leading-5 text-white">{n}</span>}</span>
      </button>
    );
  };

  return (
    <section aria-label="Deadline road" className="relative overflow-hidden bg-brand-700">
      <div className="mx-auto max-w-[110rem] px-4 pt-4 lg:px-6">
        <h1 className="text-2xl font-extrabold leading-tight lg:text-[2rem]">{headline}</h1>
        <p className="text-sm">{items.length ? "Every bus is a complaint driving towards its deadline. Press one to open it." : "There are no open complaints with a deadline. New ones appear here as they arrive."}</p>
      </div>
      <div className="relative mt-3 flex">
        <div className="relative min-w-0 flex-1">
          <div className="absolute inset-x-0 top-[2.55rem] h-11 bg-road" aria-hidden><span className="absolute inset-x-0 top-1/2 border-t-[3px] border-dashed border-ticket" /></div>
          <div className="relative mx-6 h-[5.6rem] lg:mx-10">{spots.map(bus)}</div>
          <div className="relative mx-6 h-6 text-xs font-semibold lg:mx-10" aria-hidden>
            {marks.map((h) => <span key={h} className={`absolute whitespace-nowrap ${h === 48 ? "-translate-x-5" : "-translate-x-1/2"}`} style={{ left: `${4 + (1 - h / SPAN) * 91}%` }}>{h === 48 ? "48 h or more" : h ? `${h} h left` : "Due now"}</span>)}
          </div>
        </div>
        {/* the finish line: everything behind it is overdue */}
        <span aria-hidden className="w-3 shrink-0 bg-[repeating-conic-gradient(#fff_0_25%,#1c2321_0_50%)] bg-[length:12px_12px]" />
        <div className="relative flex w-24 shrink-0 flex-col items-center bg-bus text-white sm:w-36 lg:w-48">
          {late.length ? bus({ x: 0, late: true, items: late }) : <span className="grid h-[5.6rem] place-items-center px-1 text-center text-sm font-bold">None late</span>}
          <span className="text-sm font-extrabold" aria-hidden>Late</span>
        </div>
      </div>
    </section>
  );
}
