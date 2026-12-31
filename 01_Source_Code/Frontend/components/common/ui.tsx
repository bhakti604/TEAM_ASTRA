"use client";

import { useState } from "react";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { speak } from "@/lib/speak";
import { MiniBus } from "../illustrations/Bus";
import { Icon } from "../site/Icon";

// Buttons and fields of the public site and the citizen app: large pills, 48 px or more.
const base = "inline-flex min-h-12 items-center justify-center gap-2 rounded-full px-5 py-2 text-center font-bold leading-snug transition active:scale-[0.98] disabled:opacity-50";
export const pill = {
  red: `${base} bg-bus text-white hover:bg-bus-deep`,
  forest: `${base} bg-brand-ink text-white hover:bg-brand-900`,
  dark: `${base} bg-ink text-white hover:bg-road`,
  sage: `${base} bg-brand-700 text-ink hover:bg-brand-hover`,
  outline: `${base} border-2 border-ink bg-white text-ink hover:bg-mist`,
  redOutline: `${base} border-2 border-bus-deep bg-white text-bus-deep hover:bg-danger-50`,
};
export const field = "w-full rounded-2xl border-2 border-line bg-white px-4 py-3 text-ink outline-none placeholder:text-muted focus:border-brand-ink";

export function Wordmark({ sub, light, className = "" }: { sub?: string; light?: boolean; className?: string }) {
  return (
    <span className={`flex items-center gap-2.5 ${className}`}>
      <MiniBus className="h-10 w-9 shrink-0" />
      <span className="leading-tight">
        <span className={`block text-xl font-extrabold ${light ? "text-white" : "text-ink"}`}>प्रतिसाद</span>
        {sub && <span className={`block text-xs font-medium ${light ? "text-brand-200" : "text-muted"}`}>{sub}</span>}
      </span>
    </span>
  );
}

export function ListenButton({ text, lang, floating }: { text: string; lang: Lang; floating?: boolean }) {
  const [missing, setMissing] = useState(false);
  return (
    <span className="relative inline-flex flex-col items-end">
      <button type="button" onClick={async () => setMissing(!(await speak(text, lang)))}
        className={`inline-flex min-h-12 items-center gap-2 rounded-full bg-white px-4 font-bold text-ink hover:bg-mist ${floating ? "" : "border-2 border-line"}`}>
        <Icon name="speaker" /> {t("listen", lang)}
      </button>
      {missing && <span role="status" className="absolute right-0 top-full z-10 mt-1 w-56 rounded-xl bg-white p-2 text-right text-xs text-muted shadow">{t("noVoice", lang)}</span>}
    </span>
  );
}
