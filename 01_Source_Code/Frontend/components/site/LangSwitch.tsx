"use client";

import { useEffect } from "react";
import { LANGS } from "@/lib/i18n";
import { S, type SiteKey } from "@/lib/site-i18n";
import { saveLang, useLang } from "@/lib/storage";

/** Text helper for the public pages in the chosen language. */
export function useSite() {
  const lang = useLang();
  return { lang, s: (k: SiteKey) => S[k][lang] };
}

/** Marathi / Hindi / English, each in its own script. The choice is kept on this device. */
export function LangSwitch({ wide }: { wide?: boolean }) {
  const lang = useLang();
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  return (
    <div role="group" aria-label="भाषा / Language" className={`inline-flex rounded-full bg-white p-0.5 text-[0.82rem] shadow-sm ${wide ? "w-full border border-line" : ""}`}>
      {LANGS.map((l) => (
        <button key={l.code} type="button" lang={l.code} aria-pressed={lang === l.code} onClick={() => saveLang(l.code)}
          className={`min-h-11 rounded-full px-2.5 font-bold min-[380px]:px-3 ${wide ? "flex-1" : ""} ${lang === l.code ? "bg-ink text-white" : "text-ink hover:bg-mist"}`}>
          {l.label}
        </button>
      ))}
    </div>
  );
}
