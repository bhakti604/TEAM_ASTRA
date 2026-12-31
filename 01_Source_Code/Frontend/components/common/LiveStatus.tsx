"use client";

import { useLiveState, channel, type LiveStatus as Status } from "@/lib/live";
import type { Line } from "@/lib/net";

const DOT: Record<Status, string> = { live: "bg-[#4c7a2f]", reconnecting: "bg-sun", disconnected: "bg-bus" };

/** Dot and word, time of the last load, and a refresh button. Never colour alone. */
export function LiveStatus({ kind, words, updated, refresh, locale = "en-IN" }: { kind: Line; words: Record<Status, string>; updated: string; refresh: string; locale?: string }) {
  const s = useLiveState(kind);
  return (
    <span className="inline-flex flex-wrap items-center gap-x-3 text-sm" data-testid="live-status" data-status={s.status}>
      <span role="status" className="inline-flex items-center gap-1.5 font-bold"><span aria-hidden className={`h-3 w-3 rounded-full border border-ink ${DOT[s.status]}`} />{words[s.status]}</span>
      {s.updatedAt && <span>{updated} <time dateTime={new Date(s.updatedAt).toISOString()} className="tabular-nums">{new Date(s.updatedAt).toLocaleTimeString(locale)}</time></span>}
      <button type="button" onClick={channel(kind).refresh} className="min-h-11 px-1 font-bold underline underline-offset-4">{refresh}</button>
    </span>
  );
}
