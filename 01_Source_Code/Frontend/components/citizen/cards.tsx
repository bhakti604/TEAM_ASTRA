"use client";

import { useRef, useState } from "react";
import type { DraftResponse, IntakeDraft, KnownIssue, Lang, NextDraft, SubmitResponse } from "@/lib/api";
import { categoryName, FAMILY, familyOf } from "@/lib/category";
import { fmtDate, plain, t } from "@/lib/i18n";
import { TALUKAS } from "@/lib/places";
import { field, ListenButton, pill } from "../common/ui";
import { MiniBus } from "../illustrations/Bus";
import { CategoryIcon } from "../illustrations/CategoryIcon";
import { Icon } from "../site/Icon";
import { PhotoBox } from "./PhotoBox";
import { PlaceAndPhoto } from "./PlaceAndPhoto";
import { QuestionsCard } from "./QuestionsCard";

const placeName = (locality: string | null, taluka: string | null, lang: Lang) =>
  [locality, lang === "en" ? taluka : TALUKAS.find((x) => x.value === taluka)?.mr ?? taluka].filter(Boolean).join(", ") || "-";

/** Yellow bus ticket: a headline part, a tear line, the details. */
export function Ticket({ family, title, sub, children }: { family: Parameters<typeof CategoryIcon>[0]["family"]; title: string; sub: string; children: React.ReactNode }) {
  return (
    <div className="overflow-hidden rounded-2xl bg-ticket px-5 py-4 text-ink [--pad:1.25rem]">
      <div className="flex items-center gap-4 pb-3.5">
        <CategoryIcon family={family} className="h-14 w-14 shrink-0" />
        <div className="min-w-0">
          <p className="text-2xl font-extrabold leading-snug">{title}</p>
          <p className="break-words">{sub}</p>
        </div>
      </div>
      <div className="tear" />
      <div className="pt-3.5">{children}</div>
    </div>
  );
}

export function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-sm">{label}</dt>
      <dd className="break-words font-bold">{children}</dd>
    </div>
  );
}

// ---------- Confirmation before anything is registered ----------

export function DraftCard({ data, lang, isPrivate, anonymous, account, startEditing, onSubmit, onEdited }: {
  anonymous?: boolean;
  account: string;
  startEditing?: boolean;
  isPrivate?: boolean;
  data: DraftResponse & { draft_id: string; draft: IntakeDraft };
  lang: Lang;
  onSubmit: (draft: IntakeDraft, contact: string) => Promise<void>;
  onEdited: (draft: IntakeDraft) => void;
}) {
  const [draft, setDraft] = useState<IntakeDraft>(data.draft);
  const [editing, setEditing] = useState(Boolean(startEditing));
  const [contact, setContact] = useState("");
  const talukaRef = useRef<HTMLSelectElement>(null);
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const urgency = { low: t("urgencyLow", lang), medium: t("urgencyMedium", lang), high: t("urgencyHigh", lang) };
  // shown on their own line only when the description does not already say them
  const extra = (x?: string | null) => Boolean(x) && !draft.description_original.toLowerCase().includes(x!.toLowerCase().replace(/^near /, ""));
  const family = data.safe_mode ? "safety" : familyOf(draft.category_guess);

  return (
    <section className="animate-rise space-y-3" aria-label={data.confirmation_card?.title ?? t("understood", lang)}>
      {!editing ? (
        <Ticket family={family} title={family === "other" ? t("problem", lang) : FAMILY[family].name[lang]} sub={placeName(draft.locality, draft.taluka, lang)}>
          <dl className="space-y-2">
            <Fact label={t("problem", lang)}>{draft.description_original}</Fact>
            {extra(draft.landmark) && <Fact label={t("landmark", lang)}>{draft.landmark}</Fact>}
            {extra(draft.duration) && <Fact label={t("since", lang)}>{draft.duration}</Fact>}
            <Fact label={t("urgency", lang)}>{urgency[draft.urgency]}</Fact>
          </dl>
          <p className="mt-3 text-sm">{t("afterFiling", lang)}</p>
        </Ticket>
      ) : (
        <div className="space-y-4 rounded-2xl bg-white p-4">
          <label className="block font-bold">{t("problem", lang)}
            <textarea className={`${field} mt-1 font-normal`} rows={3} value={draft.description_original} onChange={(e) => setDraft({ ...draft, description_original: e.target.value })} />
          </label>
          <label className="block font-bold">{t("taluka", lang)}
            <select ref={talukaRef} className={`${field} mt-1 font-normal`} value={draft.taluka ?? ""} onChange={(e) => setDraft({ ...draft, taluka: e.target.value || null })}>
              <option value="">{t("chooseTaluka", lang)}</option>
              {TALUKAS.map((x) => <option key={x.value} value={x.value}>{lang === "en" ? x.value : `${x.mr} (${x.value})`}</option>)}
            </select>
          </label>
          <label className="block font-bold">{t("locality", lang)}
            <input className={`${field} mt-1 font-normal`} value={draft.locality ?? ""} onChange={(e) => setDraft({ ...draft, locality: e.target.value || null })} />
          </label>
          <label className="block font-bold">{t("landmark", lang)}
            <input className={`${field} mt-1 font-normal`} maxLength={80} value={draft.landmark ?? ""} onChange={(e) => setDraft({ ...draft, landmark: e.target.value || null })} />
          </label>
          <fieldset>
            <legend className="font-bold">{t("urgency", lang)}</legend>
            <div className="mt-1 grid grid-cols-3 gap-2">
              {(["low", "medium", "high"] as const).map((u) => (
                <button type="button" key={u} aria-pressed={draft.urgency === u} onClick={() => setDraft({ ...draft, urgency: u })}
                  className={`min-h-12 rounded-full border-2 font-bold ${draft.urgency === u ? "border-ink bg-ink text-white" : "border-line bg-white"}`}>{urgency[u]}</button>
              ))}
            </div>
          </fieldset>
        </div>
      )}

      {state !== "done" && (
        <>
          <PlaceAndPhoto draftId={data.draft_id} account={account} taluka={draft.taluka} lang={lang} anonymous={anonymous} isPrivate={isPrivate}
            onPlace={(taluka) => setDraft((d) => (d.taluka === taluka ? d : { ...d, taluka, locality: null }))}
            onManual={() => { setEditing(true); setTimeout(() => talukaRef.current?.focus(), 60); }} />
          {!isPrivate && <details className="rounded-2xl bg-white px-4 py-3">
            <summary className="flex min-h-8 cursor-pointer items-center font-semibold">{t("contact", lang)}</summary>
            <label className="mt-2 block">
              <span className="sr-only">{t("contact", lang)}</span>
              <input className={field} autoComplete="tel" value={contact} onChange={(e) => setContact(e.target.value)} />
            </label>
            <p className="mt-1.5 flex items-center gap-1.5 text-sm text-muted"><Icon name="lock" className="h-4 w-4" /> {t("contactNote", lang)}</p>
          </details>}
          <div className="sticky bottom-0 -mx-4 flex gap-2.5 bg-white px-4 pb-[max(0.9rem,env(safe-area-inset-bottom))] pt-3 lg:mx-0 lg:rounded-2xl">
            <button type="button" className={`${pill.outline} min-h-14 px-6 text-lg`} disabled={state === "busy"} onClick={() => {
              if (editing) onEdited(draft); // kept on the server, so it can be continued later
              setEditing(!editing);
            }}>{t(editing ? "done" : "edit", lang)}</button>
            <button type="button" className={`${pill.red} min-h-14 flex-1 text-lg`} disabled={state === "busy"} onClick={async () => {
              setState("busy");
              try {
                await onSubmit(draft, contact.trim());
                setState("done");
              } catch {
                setState("idle");
              }
            }}>{t(state === "busy" ? "submitting" : "submit", lang)}</button>
          </div>
        </>
      )}
    </section>
  );
}

// ---------- Somebody already reported it ----------

export function KnownIssueCard({ known, lang, open, busy, onAdd, onFile }: {
  known: KnownIssue; lang: Lang; open: boolean; busy: boolean;
  onAdd?: () => Promise<boolean>;
  onFile: (how: "same" | "different" | "edit") => void;
}) {
  const [used, setUsed] = useState(false);
  const go = (how: "same" | "different" | "edit") => { setUsed(true); onFile(how); };
  return (
    <section className="animate-rise space-y-3">
      <p className="text-lg font-bold">{t("similarReported", lang)}</p>
      <Ticket family={familyOf(known.category)} title={categoryName(known.category, lang)} sub={t("knownBody", lang)}>
        <dl className="grid grid-cols-2 gap-3">
          <Fact label={t("status", lang)}>{known.status_label}</Fact>
          <Fact label={t("expectedBy", lang)}>{fmtDate(known.expected_by, lang)}</Fact>
          {known.department && <Fact label={t("dept", lang)}>{known.department}</Fact>}
          {known.incident_id && <Fact label={t("group", lang)}>{known.incident_id}</Fact>}
        </dl>
      </Ticket>
      {open && !used && (
        <div className="grid gap-2 sm:grid-cols-2">
          {onAdd && <button type="button" disabled={busy} className={`${pill.forest} min-h-14`} onClick={() => { setUsed(true); void onAdd().then((ok) => setUsed(ok)); }}>{t("addInfo", lang)}</button>}
          <button type="button" disabled={busy} className={`${pill.red} min-h-14`} onClick={() => go("same")}>{t("fileAnyway", lang)}</button>
          <button type="button" disabled={busy} className={`${pill.outline} min-h-14`} onClick={() => go("different")}>{t("otherProblem", lang)}</button>
          <button type="button" disabled={busy} className={`${pill.outline} min-h-14`} onClick={() => go("edit")}>{t("editPlace", lang)}</button>
        </div>
      )}
    </section>
  );
}

/** One message held several complaints: the next one is opened after this one. */
export function NextDraftCard({ next, lang, open, busy, onGo }: { next: NextDraft; lang: Lang; open: boolean; busy: boolean; onGo: () => void }) {
  return (
    <section className="animate-rise space-y-3 rounded-2xl bg-white p-4" data-testid="next-complaint">
      <p className="text-lg font-bold">{t(next.private ? "nextPrivate" : "nextOne", lang)}</p>
      {next.code && open && (
        <>
          <p className="flex gap-2 font-semibold"><Icon name="lock" className="mt-1 h-5 w-5 shrink-0" /> {t("nextCode", lang)}</p>
          <p data-testid="next-code" className="break-words rounded-2xl border-2 border-dashed border-ink bg-ticket px-4 py-4 text-center font-mono text-xl font-bold">{next.code}</p>
        </>
      )}
      {open && <button type="button" disabled={busy} className={`${pill.red} min-h-14 w-full`} onClick={onGo}>{t("nextGo", lang)}</button>}
    </section>
  );
}

// ---------- Registered: the bus sets off ----------

export function RegisteredCard({ res, lang, onTrack, onHome }: { res: SubmitResponse; lang: Lang; onTrack: (id: string) => void; onHome: () => void }) {
  const [copied, setCopied] = useState(false);
  const g = res.grievance;
  return (
    <section className="animate-rise overflow-hidden rounded-2xl bg-white" aria-label={t("registeredTitle", lang)}>
      <div className="relative h-24 overflow-hidden bg-brand-700" aria-hidden>
        <span className="absolute inset-x-0 bottom-0 h-9 bg-brand-800" />
        <span className="absolute inset-x-0 bottom-3 h-9 bg-road" />
        <span className="absolute inset-x-0 bottom-7 border-t-[3px] border-dashed border-ticket" />
        <span className="bus-drive absolute bottom-5 left-1/2 -ml-8"><MiniBus className="h-16 w-14" /></span>
      </div>
      <div className="p-5">
        <p role="status" className="flex items-center gap-2 text-xl font-extrabold text-brand-ink"><Icon name="check" className="h-6 w-6" strokeWidth={3} /> {t("registeredTitle", lang)}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <p className="font-mono text-2xl font-bold tracking-wide">{g.id}</p>
          <button type="button" className="inline-flex min-h-12 items-center gap-1.5 rounded-full px-2 text-sm font-bold text-brand-ink underline-offset-4 hover:underline" onClick={() => {
            void navigator.clipboard?.writeText(g.id).then(() => setCopied(true)).catch(() => {});
          }}><Icon name={copied ? "check" : "copy"} className="h-4 w-4" /> <span role="status">{t(copied ? "copied" : "copy", lang)}</span></button>
        </div>
        <p className="mt-1">{plain(res.message)}</p>
        {g.due_at && <dl className="mt-3"><Fact label={t("byWhen", lang)}>{fmtDate(g.due_at, lang)}</Fact></dl>}
        {res.questions.length > 0 && <QuestionsCard id={g.id} questions={res.questions} lang={lang} />}
        <PhotoBox id={g.id} lang={lang} />
        <div className="mt-4 grid gap-2 sm:grid-cols-2">
          <button type="button" className={`${pill.red} min-h-14`} onClick={() => onTrack(g.id)}>{t("viewJourney", lang)}</button>
          <button type="button" className={`${pill.outline} min-h-14`} onClick={onHome}>{t("goHome", lang)}</button>
        </div>
        <div className="mt-3"><ListenButton text={plain(res.message)} lang={lang} /></div>
      </div>
    </section>
  );
}

