"use client";

import { useState } from "react";
import { GRV_PATTERN, type FollowedProblem, type Lang, type MyComplaint } from "@/lib/api";
import { categoryName, familyOf, FAMILY } from "@/lib/category";
import { fmtDate, t, type StringKey } from "@/lib/i18n";
import { placeOf } from "@/lib/journey";
import { LiveStatus } from "../common/LiveStatus";
import { field, pill } from "../common/ui";
import { CategoryIcon } from "../illustrations/CategoryIcon";
import { MiniRoad } from "../journey/JourneyRoad";
import { Icon } from "../site/Icon";

const FILTERS: [StringKey, (s: string) => boolean][] = [
  ["fAll", () => true],
  ["fProgress", (s) => !["RESOLVED", "CLOSED"].includes(s)],
  ["fMine", (s) => s === "RESOLVED"],
  ["fDone", (s) => s === "CLOSED"],
  ["fDisputed", (s) => s === "REOPENED"],
];

/** The signed-in citizen's own complaints, from their account (any device). */
export function MyComplaints({ lang, rows, followed, failed, onPick, onRetry }: {
  followed: FollowedProblem[];
  lang: Lang;
  rows: MyComplaint[] | null;
  failed: boolean;
  onPick: (id: string) => void;
  onRetry: () => void;
}) {
  const [filter, setFilter] = useState(0);
  const [id, setId] = useState("");
  const shown = rows?.filter((r) => FILTERS[filter][1](r.status));
  return (
    <main className="flex-1 overflow-y-auto bg-mist" aria-label={t("myComplaints", lang)}>
      <div className="mx-auto w-full max-w-5xl px-4 pb-10 pt-5 lg:px-8">
        <h1 className="text-2xl font-extrabold lg:text-3xl">{t("myComplaints", lang)}</h1>
        <LiveStatus kind="citizen" words={{ live: t("liveOn", lang), reconnecting: t("liveRetry", lang), disconnected: t("liveOff", lang) }} updated={t("updatedAt", lang)} refresh={t("refresh", lang)} locale={`${lang}-IN-u-nu-latn`} />
        <form className="mt-4 flex max-w-md gap-2" onSubmit={(e) => {
          e.preventDefault();
          const m = id.match(GRV_PATTERN);
          if (m) onPick(m[0].toUpperCase());
        }}>
          <label className="sr-only" htmlFor="find">{t("findById", lang)}</label>
          <input id="find" className={field} placeholder="GRV-2026-00001" value={id} onChange={(e) => setId(e.target.value)} />
          <button type="submit" aria-label={t("checkStatus", lang)} disabled={!GRV_PATTERN.test(id)} className={`${pill.forest} shrink-0`}><Icon name="search" /></button>
        </form>
        {!!rows?.length && (
          <div className="-mx-4 mt-4 flex gap-2 overflow-x-auto px-4 pb-1" role="group" aria-label={t("status", lang)}>
            {FILTERS.map(([k, test], i) => {
              const n = rows.filter((r) => test(r.status)).length;
              return (
                <button key={k} type="button" aria-pressed={filter === i} onClick={() => setFilter(i)}
                  className={`min-h-12 shrink-0 rounded-full border-2 border-ink px-4 font-bold ${filter === i ? "bg-ink text-white" : "bg-white"}`}>{t(k, lang)} {n}</button>
              );
            })}
          </div>
        )}
        {failed ? (
          <div className="mt-6 rounded-2xl bg-white p-6 text-center">
            <p role="alert" className="font-semibold text-danger-700">{t("networkError", lang)}</p>
            <button type="button" className={`${pill.outline} mt-4`} onClick={onRetry}>{t("tryAgain", lang)}</button>
          </div>
        ) : !shown ? (
          <div className="mt-6 grid gap-4 md:grid-cols-2" role="status" aria-label={t("opening", lang)}>{[0, 1].map((i) => <div key={i} className="h-52 animate-pulse rounded-2xl bg-white" />)}</div>
        ) : shown.length === 0 ? (
          <p className="mt-6 rounded-2xl bg-white p-6 text-center">{t(rows?.length ? "noneHere" : "noComplaints", lang)}</p>
        ) : (
          <ul className="mt-5 grid gap-4 md:grid-cols-2">
            {shown.map((r) => {
              const f = familyOf(r.category), at = placeOf(r.status);
              return (
                <li key={r.id}>
                  <button type="button" onClick={() => onPick(r.id)} className="w-full overflow-hidden rounded-2xl bg-white p-4 text-left ring-ink transition hover:ring-2 [--pad:1rem]">
                    <span className="flex items-start gap-3">
                      <span className={`rounded-2xl p-1.5 ${FAMILY[f].tile}`}><CategoryIcon family={f} className="h-10 w-10" /></span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-lg font-extrabold leading-snug">{categoryName(r.category, lang)}</span>
                        <span className="block text-sm text-muted"><span className="font-mono font-semibold">{r.id}</span> · {t("filedOn", lang)}: {fmtDate(r.created_at, lang)}</span>
                      </span>
                    </span>
                    <span className="my-2 block"><MiniRoad at={at} /></span>
                    <span className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                      <span className={`rounded-xl px-2.5 py-1 text-sm font-bold ${r.status === "RESOLVED" ? "bg-sun" : r.status === "REOPENED" ? "bg-danger-50 text-danger-700" : "bg-mist"}`}>{r.status_label}</span>
                      {r.status !== "CLOSED" && r.current_deadline && <span className="text-sm">{t("byWhen", lang)}: <b>{fmtDate(r.current_deadline, lang)}</b></span>}
                    </span>
                    <span className="tear mt-3 block" />
                    <span className="flex items-center justify-between pt-2.5 font-bold text-brand-ink">{t("viewJourney", lang)} <Icon name="arrow" /></span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        {followed.length > 0 && (
          <section className="mt-8" aria-label={t("followingTitle", lang)}>
            <h2 className="text-xl font-extrabold">{t("followingTitle", lang)}</h2>
            <ul className="mt-3 grid gap-3 md:grid-cols-2">
              {followed.map((x) => (
                <li key={x.id} className="rounded-2xl bg-white p-4">
                  <span className="block text-lg font-extrabold">{categoryName(x.category, lang)}</span>
                  <span className="block break-words text-muted">{x.text}</span>
                  <span className="mt-2 block"><MiniRoad at={placeOf(x.status)} /></span>
                  <span className="mt-2 flex flex-wrap justify-between gap-2"><span className="rounded-xl bg-mist px-2.5 py-1 text-sm font-bold">{x.status_label}</span><span className="text-sm">{x.department}</span></span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  );
}
