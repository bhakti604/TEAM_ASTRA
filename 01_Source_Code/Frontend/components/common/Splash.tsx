"use client";

import { LANGS, t } from "@/lib/i18n";
import { saveLang, useLang } from "@/lib/storage";
import { MiniBus, PratisaadBus } from "../illustrations/Bus";
import { RoadScene } from "../illustrations/Landscape";

/** Shown only while the app really is opening; there is no added waiting time. */
export function Splash() {
  const lang = useLang();
  return (
    <div className="relative grid min-h-dvh flex-1 place-items-center overflow-hidden bg-brand-700" role="status">
      <RoadScene />
      <div className="relative flex flex-col items-center px-6 pb-16 text-center">
        <p className="text-5xl font-extrabold">प्रतिसाद</p>
        <p className="mt-2 text-lg font-semibold">{t("appTagline", lang)}</p>
        <PratisaadBus board={t("board", lang)} className="bus-arrive mt-6 w-56" />
        <span className="sr-only">{t("opening", lang)}</span>
      </div>
    </div>
  );
}

/** First visit on this device: three languages, each in its own script. Marathi comes first. */
export function LanguageChoice() {
  return (
    <main className="relative flex min-h-dvh flex-1 flex-col overflow-hidden bg-brand-700">
      <RoadScene />
      <div className="relative m-auto w-full max-w-sm px-6 py-8 text-center">
        <MiniBus className="mx-auto h-24 w-20" />
        <p className="mt-3 text-4xl font-extrabold">प्रतिसाद</p>
        <h1 className="mt-6 text-xl font-bold">भाषा निवडा <span aria-hidden>·</span> भाषा चुनें <span aria-hidden>·</span> <span lang="en">Choose your language</span></h1>
        <div className="mt-5 space-y-3">
          {LANGS.map((l, i) => (
            <button key={l.code} type="button" lang={l.code} onClick={() => saveLang(l.code)}
              className={`min-h-16 w-full rounded-full text-2xl font-extrabold ${i === 0 ? "bg-bus text-white hover:bg-bus-deep" : "bg-white text-ink hover:bg-mist"}`}>
              {l.label}
            </button>
          ))}
        </div>
      </div>
    </main>
  );
}
