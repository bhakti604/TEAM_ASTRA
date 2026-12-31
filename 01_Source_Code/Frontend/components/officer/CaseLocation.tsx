"use client";

import { useCallback, useState } from "react";
import { useLive } from "@/lib/live";
import { officerApi, type CasePlace, type Grievance } from "@/lib/officer-api";
import { btnGhost, Card, ErrorNote, parseUtc, StatusChip } from "./ui";

const NAME = { complaint: "Confirmed by the citizen", photo: "Where the photo was taken", officer: "Officer at the site" };
const far = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${m} m`);
const when = (iso: string) => parseUtc(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Positions that were shared on purpose. A missing one says nothing about the complaint. In a protected case no position is shown. */
export function CaseLocation({ g }: { g: Grievance }) {
  const [d, setD] = useState<CasePlace | null>(null);
  const [no, setNo] = useState(false); // a department with only a task does not see this
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => officerApi.place(g.id).then((r) => { setD(r); setNo(false); }).catch(() => setNo(true)), [g.id]);
  useLive("officer", load, ["photos"], g.id);
  if (no || !d) return null;
  const here = () => {
    setError(null);
    if (!("geolocation" in navigator) || !window.isSecureContext) return setError("This browser cannot share a position here. Describe the place in the note instead.");
    setBusy(true);
    navigator.geolocation.getCurrentPosition((p) => {
      officerApi.atSite(g.id, { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: Math.round(p.coords.accuracy) }).then(setD).catch((e) => setError(e instanceof Error ? e.message : "Failed")).finally(() => setBusy(false));
    }, () => { setBusy(false); setError("No position was received. This is not required."); }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  };
  const points = (["complaint", "photo", "officer"] as const).map((k) => [k, d[k]] as const);
  return (
    <Card title="Location check" right={g.status !== "CLOSED" ? <button type="button" className={btnGhost} disabled={busy} onClick={here}>{busy ? "Measuring…" : "Record that I am at the site"}</button> : undefined}>
      <div data-testid="case-location" className="space-y-2 text-sm">
        <p><StatusChip level={d.review.length ? "warning" : "good"}>{d.status}</StatusChip></p>
        <p><span className="font-semibold">Written place:</span> {d.place ?? "not given"}</p>
        {d.review.map((r) => <p key={r} className="font-semibold">{r}. Ask or check on site.</p>)}
        <dl className="grid gap-2 sm:grid-cols-3">
          {points.map(([k, p]) => (
            <div key={k} className="rounded-xl bg-paper px-3 py-2">
              <dt className="text-xs text-muted">{NAME[k]}</dt>
              <dd>{!p ? "Location unavailable" : p.hidden ? "Shared, hidden to protect the citizen" : (
                <><span className="font-mono">{p.lat}, {p.lng}</span>{p.accuracy_m !== null && <span className="block text-xs">accurate to about {far(p.accuracy_m)}</span>}{p.at && <span className="block text-xs">{when(p.at)}</span>}{"by" in p && <span className="block text-xs">{String(p.by)}</span>}</>)}</dd>
            </div>
          ))}
        </dl>
        {d.distances.length > 0 && <ul className="list-disc pl-5">{d.distances.map((x) => <li key={x.between.join()} className={x.far ? "font-semibold" : ""}>{NAME[x.between[0]]} to {NAME[x.between[1]].toLowerCase()}: about {far(x.metres)}</li>)}</ul>}
        <p className="text-xs text-muted">{d.note}</p>
        <ErrorNote error={error} />
      </div>
    </Card>
  );
}
