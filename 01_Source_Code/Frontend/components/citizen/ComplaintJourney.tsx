"use client";

import { useState } from "react";
import type { Lang, MyComplaint, TrackResponse } from "@/lib/api";
import { categoryName } from "@/lib/category";
import { fmtDate, plain, t } from "@/lib/i18n";
import { journeyOf, STOPS } from "@/lib/journey";
import { LiveStatus } from "../common/LiveStatus";
import { field, ListenButton, pill } from "../common/ui";
import { Hills } from "../illustrations/Landscape";
import { JourneyRoad } from "../journey/JourneyRoad";
import { Icon } from "../site/Icon";
import { PhotoBox } from "./PhotoBox";
import { p, type PrivacyKey } from "@/lib/privacy-i18n";
import { Departments } from "./Departments";
import { Mailbox } from "./Mailbox";
import { QuestionsCard } from "./QuestionsCard";

const past = (iso: string | null) => Boolean(iso) && new Date(iso!.endsWith("Z") ? iso! : `${iso}Z`).getTime() < new Date().getTime();

/** Tracking and confirmation. The road only shows what the server has recorded; the same facts follow as a text list. */
export function ComplaintJourney({ data, anonymous, info, notice, lang, onBack, onConfirm, onDispute }: {
  data: TrackResponse;
  anonymous?: boolean;
  info?: MyComplaint;
  notice: string | null;
  lang: Lang;
  onBack: () => void;
  onConfirm: () => Promise<void>;
  onDispute: (reason: string) => Promise<void>;
}) {
  const [mode, setMode] = useState<"idle" | "dispute" | "busy">("idle");
  const [reason, setReason] = useState("");
  const [failed, setFailed] = useState(false);
  const journey = journeyOf(data.status, data.timeline);
  const closed = data.status === "CLOSED", resolved = data.status === "RESOLVED", open = !closed && !resolved;
  const reopened = open && data.dispute_count > 0;
  const deadline = data.current_deadline ?? data.due_at;
  const late = open && past(deadline);
  const title = t(closed ? "arrived" : resolved ? "deptSays" : reopened ? "reopenedT" : "onTheWay", lang);
  const next = journey.next === null ? null : t(STOPS[journey.next], lang);
  const spoken = [title, `${t("status", lang)}: ${data.status_label}`, open && deadline ? `${t("byWhen", lang)}: ${fmtDate(deadline, lang)}` : "", plain(data.latest_message ?? "")].filter(Boolean).join(". ");

  const act = async (fn: () => Promise<void>, back: "idle" | "dispute") => {
    setMode("busy");
    setFailed(false);
    try {
      await fn();
      setMode("idle");
      setReason("");
    } catch {
      setFailed(true);
      setMode(back);
    }
  };
  const dispute = (
    <form className="space-y-3 text-left" onSubmit={(e) => { e.preventDefault(); void act(() => onDispute(reason.trim()), "dispute"); }}>
      <label className="block font-bold">{t("disputeAsk", lang)}
        <textarea className={`${field} mt-1 font-normal`} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      {!closed && <><p className="text-sm text-muted">{t("disputePhoto", lang)}</p><PhotoBox id={data.id} lang={lang} /></>}
      <div className="flex gap-2.5">
        <button type="button" className={pill.outline} onClick={() => setMode("idle")}>{t("cancel", lang)}</button>
        <button type="submit" className={`${pill.red} flex-1`} disabled={reason.trim().length < 2 || mode === "busy"}>{t("disputeSend", lang)}</button>
      </div>
    </form>
  );

  return (
    <main className="flex flex-1 flex-col overflow-y-auto bg-white lg:flex-row lg:overflow-hidden">
      {/* the road */}
      <section className="relative shrink-0 lg:w-[54%] lg:overflow-y-auto">
        <Hills />
        <div className="relative px-4 pt-[max(0.75rem,env(safe-area-inset-top))] lg:px-10 lg:pt-6">
          <div className="flex items-center justify-between">
            <button type="button" onClick={onBack} aria-label={t("back", lang)} className="-ml-2 grid h-12 w-12 place-items-center rounded-full hover:bg-white/30"><Icon name="back" className="h-7 w-7" strokeWidth={2.4} /></button>
            <ListenButton text={spoken} lang={lang} floating />
          </div>
          <h1 className="mt-1 text-2xl font-extrabold leading-snug lg:text-4xl">{title}</h1>
          <p className="font-medium">{info?.category ? `${categoryName(info.category, lang)} · ` : ""}<span className="whitespace-nowrap">{data.id}</span></p>
          <LiveStatus kind={anonymous ? "private" : "citizen"} words={{ live: t("liveOn", lang), reconnecting: t("liveRetry", lang), disconnected: t("liveOff", lang) }} updated={t("updatedAt", lang)} refresh={t("refresh", lang)} locale={`${lang}-IN-u-nu-latn`} />
        </div>
        <div className="relative px-3 pt-4"><JourneyRoad journey={journey} label={data.status_label} alert={data.status === "REOPENED"} lang={lang} /></div>
      </section>

      {/* what it means */}
      <section className="space-y-5 px-4 pb-[max(2rem,env(safe-area-inset-bottom))] pt-5 lg:flex-1 lg:overflow-y-auto lg:px-8 lg:pt-8">
        {notice && <p role="status" className="rounded-2xl bg-brand-100 px-4 py-3 font-bold">{notice}</p>}
        {data.can_confirm && (
          <div className="text-center">
            <h2 className="text-xl font-extrabold">{t("fixedQuestion", lang)}</h2>
            {mode === "dispute" || (mode === "busy" && reason) ? <div className="mt-3">{dispute}</div> : (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <button type="button" disabled={mode === "busy"} className={`${pill.forest} min-h-16 rounded-2xl text-xl`} onClick={() => void act(onConfirm, "idle")}>
                  <Icon name="check" className="h-7 w-7" strokeWidth={3} /> {t("yesConfirm", lang)}
                </button>
                <button type="button" disabled={mode === "busy"} className={`${pill.redOutline} min-h-16 rounded-2xl text-xl`} onClick={() => setMode("dispute")}>
                  <Icon name="close" className="h-7 w-7" strokeWidth={3} /> {t("noDispute", lang)}
                </button>
              </div>
            )}
          </div>
        )}
        {failed && <p role="alert" className="rounded-2xl bg-danger-50 px-4 py-3 font-semibold text-danger-700">{t("networkError", lang)}</p>}

        {open && (
          <div>
            <dl className="space-y-1 text-lg">
              <div className="flex justify-between gap-4"><dt>{t("nowAt", lang)}</dt><dd className="text-right font-bold">{data.status_label}</dd></div>
              <div className="flex justify-between gap-4"><dt>{t("byWhen", lang)}</dt><dd className="text-right font-bold">{fmtDate(deadline, lang)}</dd></div>
            </dl>
            {late && <p className="mt-2 flex items-center gap-2 font-bold text-danger-700"><Icon name="alert" /> {t("lateNow", lang)}</p>}
            {next && <p className="mt-3 rounded-full bg-ink px-5 py-3.5 text-center font-bold text-white">{t("nextStop", lang)}: {next}</p>}
          </div>
        )}
        {data.level > 0 && open && <p className="rounded-2xl bg-saffron-100 px-4 py-3">{t("seniorNow", lang)}: <b>{fmtDate(data.current_deadline, lang)}</b></p>}
        {data.questions.length > 0 && (
          <div>
            <h2 className="flex items-center gap-2 font-extrabold"><Icon name="message" /> {t("yourReply", lang)}</h2>
            <QuestionsCard key={data.questions.map((q) => q.field_id).join()} id={data.id} questions={data.questions} lang={lang} />
          </div>
        )}
        {(data.departments ?? []).length > 0 && <Departments parts={data.departments!} lang={lang} open={open} />}
        <Mailbox id={data.id} lang={lang} anonymous={anonymous} />
        {data.privacy && data.privacy.opened.length > 0 && (
          <ul className="space-y-1 rounded-2xl bg-saffron-100 px-4 py-3">
            {data.privacy.opened.map((o) => <li key={o.at} className="flex gap-2"><Icon name="lock" className="mt-1 h-4 w-4 shrink-0" /> {p("opened", lang)} {p(o.purpose as PrivacyKey, lang)}: {fmtDate(o.at, lang, true)}</li>)}
          </ul>
        )}
        {data.messages.length > 0 && (
          <div>
            <h2 className="font-extrabold">{t("updates", lang)}</h2>
            <ul className="mt-1.5 space-y-2">
              {data.messages.slice(-3).reverse().map((m, i) => (
                <li key={i} className="rounded-2xl bg-mist px-4 py-3"><span className="block text-sm text-muted">{fmtDate(m.at, lang, true)}</span>{plain(m.message)}</li>
              ))}
            </ul>
          </div>
        )}
        <div>
          <h2 className="font-extrabold">{t("photos", lang)}</h2>
          <PhotoBox id={data.id} lang={lang} canAdd={!closed} />
        </div>
        <div>
          <h2 className="font-extrabold">{t("allSteps", lang)}</h2>
          <ol className="mt-2 border-l-4 border-road pl-4">
            {data.timeline.map((s, i) => (
              <li key={i} className="relative pb-3">
                <span aria-hidden className="absolute -left-[1.55rem] top-1.5 h-4 w-4 rounded-full border-[3px] border-white bg-brand-ink" />
                <span className="font-bold">{s.label}</span> <span className="text-sm text-muted">{fmtDate(s.at, lang, true)}</span>
              </li>
            ))}
          </ol>
        </div>
        {!data.can_confirm && data.can_dispute && (mode === "idle"
          ? <button type="button" className={`${pill.redOutline} w-full`} onClick={() => setMode("dispute")}>{t("stillBroken", lang)}</button>
          : dispute)}
      </section>
    </main>
  );
}
