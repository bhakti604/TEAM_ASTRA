"use client";

import { useEffect, useRef } from "react";
import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import type { useVoice } from "@/lib/use-voice";
import { pill } from "../common/ui";
import { VoiceWaveform } from "../illustrations/VoiceWaveform";
import { Icon } from "../site/Icon";

/** Full-screen recording. Stopping never files anything: the words go to the text box to be checked first. */
export function VoiceScreen({ voice, lang }: { voice: ReturnType<typeof useVoice>; lang: Lang }) {
  const { state, error, heard, level } = voice;
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    first.current?.focus();
  }, [state]);
  const title = { starting: "voiceStart", recording: "voiceTitle", transcribing: "transcribing", error: "tryAgain", idle: "voiceTitle" } as const;
  const on = state === "recording";
  return (
    <div role="dialog" aria-modal="true" aria-label={t("micStart", lang)} onKeyDown={(e) => e.key === "Escape" && voice.cancel()}
      className="fixed inset-0 z-50 flex flex-col items-center overflow-y-auto bg-bus px-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] pt-[max(3rem,env(safe-area-inset-top))] text-center text-white">
      <h2 className="text-4xl font-extrabold" role="status">{t(title[state], lang)}</h2>
      <p className="mt-3 max-w-sm text-lg">{error ? t(error, lang) : t("voiceSub", lang)}</p>
      <div className="my-auto flex items-center gap-4 py-8">
        {on && <VoiceWaveform side="left" level={level} />}
        <span className="relative grid h-40 w-40 place-items-center">
          {on && level === null && <span className="mic-pulse-on absolute inset-0 rounded-full bg-sun" />}
          <span className={`relative grid h-40 w-40 place-items-center rounded-full text-ink ${state === "error" ? "bg-white" : "bg-sun"}`}>
            <Icon name="mic" className="h-20 w-20" strokeWidth={2.2} />
          </span>
        </span>
        {on && <VoiceWaveform side="right" level={level} />}
      </div>
      <p className="min-h-20 max-w-md text-xl font-bold leading-relaxed" aria-live="polite">{heard && `“${heard}”`}</p>
      <div className="mt-4 w-full max-w-md space-y-3">
        {on && <button ref={first} type="button" onClick={voice.stop} className={`${pill.outline} min-h-16 w-full border-white text-xl`}>{t("voiceDone", lang)}</button>}
        {state === "error" && <button ref={first} type="button" onClick={voice.start} className={`${pill.outline} min-h-16 w-full border-white text-xl`}>{t("tryAgain", lang)}</button>}
        <button type="button" onClick={voice.cancel} className="min-h-12 w-full rounded-full font-bold underline underline-offset-4 hover:bg-bus-deep">
          {t(state === "error" ? "writeInstead" : "cancel", lang)}
        </button>
      </div>
    </div>
  );
}
