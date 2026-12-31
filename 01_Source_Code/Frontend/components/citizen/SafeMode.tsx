import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { p } from "@/lib/privacy-i18n";
import { pill } from "../common/ui";
import { SafetyShield } from "../illustrations/SafetyShield";
import { Icon } from "../site/Icon";

export function Helplines({ lang }: { lang: Lang }) {
  return (
    <ul className="space-y-2.5">
      {([["112", "l112"], ["181", "l181"], ["1098", "l1098"]] as const).map(([n, k]) => (
        <li key={n}>
          <a href={`tel:${n}`} className="flex min-h-16 items-center justify-between rounded-2xl bg-white px-5 font-bold text-ink hover:bg-mist">
            <span className="text-lg">{t(k, lang)}</span>
            <span className="text-2xl font-extrabold">{n}</span>
          </a>
        </li>
      ))}
    </ul>
  );
}

/** Shown when the server treats a complaint as sensitive. The words of the complaint are not repeated here. */
export function SafeMode({ lang, anonymous, onContinue, onAnonymous, onHide }: { lang: Lang; anonymous?: boolean; onContinue: () => void; onAnonymous?: () => void; onHide: () => void }) {
  return (
    <main className="flex flex-1 flex-col overflow-y-auto bg-brand-900 text-white">
      <div className="m-auto flex min-h-full w-full max-w-md flex-col px-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] pt-8 lg:min-h-0 lg:py-10">
        <SafetyShield className="h-20 w-20" />
        <h1 className="mt-4 text-3xl font-extrabold">{t("safeTitle", lang)}</h1>
        <p className="mt-2 text-lg text-brand-100">{t("safeBody", lang)}</p>
        {!anonymous && <p className="mt-3 flex items-start gap-2 rounded-2xl bg-white/10 px-4 py-3"><Icon name="lock" className="mt-0.5 h-5 w-5 shrink-0" /> {p("protectedNow", lang)}</p>}
        <h2 className="mb-3 mt-6 font-bold">{t("helpNow", lang)}</h2>
        <Helplines lang={lang} />
        <div className="mt-auto space-y-2 pt-8">
          <button type="button" onClick={onContinue} className={`${pill.sage} min-h-14 w-full text-lg`}>{t("askPrivate", lang)}</button>
          {onAnonymous && <button type="button" onClick={onAnonymous} className="min-h-14 w-full rounded-full border-2 border-white text-lg font-bold hover:bg-white/10">{p("makeAnonymous", lang)}</button>}
          <button type="button" onClick={onHide} className="min-h-12 w-full rounded-full font-bold underline underline-offset-4 hover:bg-white/10">{t("hideScreen", lang)}</button>
        </div>
      </div>
    </main>
  );
}

/** Somebody may be hurt by a wire, a pit ...: the emergency number first, the complaint after it. */
export function EmergencyCard({ lang }: { lang: Lang }) {
  return (
    <a href="tel:112" role="alert" className="animate-rise flex min-h-16 items-center justify-between gap-3 rounded-2xl bg-danger-700 px-5 py-3 text-lg font-extrabold text-white">
      {t("dangerTitle", lang)} <span className="text-3xl">112</span>
    </a>
  );
}

/** Short version inside the conversation. */
export function SafeCard({ lang }: { lang: Lang }) {
  return (
    <div className="animate-rise rounded-2xl bg-brand-900 p-4 text-white" role="note">
      <p className="flex items-center gap-3 text-xl font-extrabold"><SafetyShield className="h-9 w-9" /> {t("safeTitle", lang)}</p>
      <p className="my-3 text-brand-100">{t("safeBody", lang)}</p>
      <Helplines lang={lang} />
    </div>
  );
}
