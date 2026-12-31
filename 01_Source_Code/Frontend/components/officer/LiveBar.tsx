"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { channel, useLive, useLiveState } from "@/lib/live";
import { officerApi, type Summary } from "@/lib/officer-api";
import { LiveStatus } from "../common/LiveStatus";
import { Icon } from "../site/Icon";

const WORDS = { live: "Live", reconnecting: "Reconnecting, checking every 4 seconds", disconnected: "Disconnected" };
const LEVEL: Record<string, string> = { SUPERVISOR: "supervisor", SENIOR: "senior officer" };

/** Which complaints this dashboard covers. The server applies the same limits; this only says so. */
function covers(s: Summary["scope"]): string {
  if (s.role === "ADMIN") return "All departments in Nanded district, with unassigned complaints";
  if (s.district) return `${s.department ?? "Coordination cell"}: all departments in Nanded district`;
  return `${s.department ?? s.department_id} (${s.department_id}), ${s.talukas.length ? s.talukas.join(", ") : "all talukas"}${s.level && LEVEL[s.level] ? `, ${LEVEL[s.level]}` : ""}`;
}

/** Scope and live status under the header of every officer page, and the notice about new complaints. */
export function LiveBar({ onSummary }: { onSummary: (s: Summary) => void }) {
  const [scope, setScope] = useState<Summary["scope"] | null>(null);
  const top = useRef<string | null>(null); // the highest number seen: numbers only grow
  const load = useCallback(async () => {
    const [s, newest] = await Promise.all([officerApi.summary(), officerApi.queue({ sort: "newest", limit: "50" })]);
    setScope(s.scope);
    onSummary(s);
    // also notices what came in while the connection was down
    const ids = newest.map((g) => g.id).sort();
    const before = top.current;
    if (before !== null) channel("officer").arrive(ids.filter((i) => i > before));
    top.current = ids.at(-1) ?? before ?? "";
  }, [onSummary]);
  useLive("officer", load, ["grievances", "alerts", "incidents"]);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-x-6 border-b border-line bg-white px-4 py-0.5 text-sm lg:px-6">
        <p data-testid="scope">{scope ? <>Showing: <b>{covers(scope)}</b>{!scope.district && ". Complaints of other departments are not listed here."}</> : "Loading…"}</p>
        <LiveStatus kind="officer" words={WORDS} updated="Updated" refresh="Refresh" />
      </div>
      <NewComplaints />
    </>
  );
}

/** Quiet notice in the corner. It takes no focus and covers no form. Numbers only: a protected case stays protected. */
function NewComplaints() {
  const { fresh } = useLiveState("officer");
  const [closed, setClosed] = useState<string[]>([]);
  const show = fresh.filter((i) => !closed.includes(i));
  const newest = show[0];
  useEffect(() => {
    if (!newest) return;
    const timer = setTimeout(() => setClosed(channel("officer").state.fresh), 12_000);
    return () => clearTimeout(timer);
  }, [newest]);
  return (
    <div role="status" className="pointer-events-none fixed bottom-4 left-4 z-30">
      {newest && (
        <div data-testid="new-complaint" className="animate-rise pointer-events-auto flex items-center gap-3 rounded-2xl border-2 border-ink bg-ticket py-1 pl-4 pr-1 text-sm shadow-lg">
          <Icon name="bell" className="h-5 w-5" />
          {show.length === 1 ? <span>New complaint <Link href={`/officer/grievances/${newest}`} className="font-bold underline underline-offset-4">{newest}</Link></span>
            : <span><b>{show.length} new complaints</b>, the latest is <Link href={`/officer/grievances/${newest}`} className="font-bold underline underline-offset-4">{newest}</Link></span>}
          <button type="button" aria-label="Close this notice" onClick={() => setClosed(fresh)} className="grid h-11 w-11 place-items-center rounded-full hover:bg-white"><Icon name="close" className="h-4 w-4" /></button>
        </div>
      )}
    </div>
  );
}
