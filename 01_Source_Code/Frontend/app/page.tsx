"use client";

import Link from "next/link";
import { pill } from "@/components/common/ui";
import { BusMic, MiniBus, PratisaadBus } from "@/components/illustrations/Bus";
import { CategoryIcon } from "@/components/illustrations/CategoryIcon";
import { RoadScene } from "@/components/illustrations/Landscape";
import { SafetyShield } from "@/components/illustrations/SafetyShield";
import { Icon } from "@/components/site/Icon";
import { useSite } from "@/components/site/LangSwitch";
import { SiteFooter, SiteHeader } from "@/components/site/SiteChrome";
import { FAMILY, SHORTCUTS } from "@/lib/category";
import { t } from "@/lib/i18n";
import { STOPS } from "@/lib/journey";
import { p } from "@/lib/privacy-i18n";

const STOP_TEXT = ["r1", "r2", "r3", "r4", "r5"] as const;

export default function Home() {
  const { s, lang } = useSite();
  return (
    <div className="flex min-h-dvh flex-col bg-white">
      <SiteHeader />
      <main className="flex-1">
        {/* Hero: words on the left, the bus on its road on the right */}
        <section className="relative overflow-hidden bg-brand-700">
          <RoadScene besideText className="hidden lg:block lg:left-[38%] lg:w-[62%]" />
          <div className="relative mx-auto grid max-w-7xl lg:min-h-[36rem] lg:grid-cols-2 lg:px-8">
            <div className="px-5 pb-6 pt-8 lg:self-center lg:py-14 lg:pl-0">
              <p className="font-bold">{s("cell")}</p>
              <h1 className="mt-3 text-[2.4rem] font-extrabold leading-[1.25] lg:text-6xl lg:leading-[1.2]">{s("h1a")} {s("h1b")}</h1>
              <p className="mt-4 max-w-xl text-lg font-medium">{s("lead")}</p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link href="/citizen" className={`${pill.red} min-h-14 px-7 text-lg`}>{s("file")}</Link>
                <Link href="/citizen?open=list" className={`${pill.outline} min-h-14 px-7 text-lg`}>{s("track")}</Link>
              </div>
            </div>
            <div className="relative flex min-h-[21rem] items-end justify-center overflow-hidden pb-4 lg:overflow-visible lg:pb-8">
              <RoadScene className="lg:hidden" />
              <Link href="/citizen" aria-label={s("speakNow")} className="relative rounded-3xl">
                <PratisaadBus board={t("board", lang)} label={t("speak", lang)} className="bus-arrive h-[20rem] lg:h-[30rem]"><BusMic /></PratisaadBus>
              </Link>
            </div>
          </div>
        </section>

        {/* Pictures of common problems */}
        <section className="mx-auto max-w-7xl px-5 py-12 lg:px-8 lg:py-16">
          <h2 className="text-3xl font-extrabold leading-snug">{s("pickH")}</h2>
          <p className="mt-1 text-lg">{s("pickT")}</p>
          <ul className="mt-6 grid grid-cols-3 gap-2.5 lg:grid-cols-6 lg:gap-4">
            {SHORTCUTS.map((f) => (
              <li key={f}>
                <Link href={`/citizen?about=${f}`} className={`flex flex-col items-center gap-2 rounded-3xl px-1 py-5 text-center font-bold ring-ink transition hover:ring-2 lg:py-8 lg:text-xl ${FAMILY[f].tile}`}>
                  <CategoryIcon family={f} className="h-14 w-14 lg:h-20 lg:w-20" /> {FAMILY[f].name[lang]}
                </Link>
              </li>
            ))}
          </ul>
        </section>

        {/* How it works: the five stops */}
        <section id="how" className="scroll-mt-20 bg-mist py-12 lg:py-16">
          <div className="mx-auto max-w-7xl px-5 lg:px-8">
            <h2 className="text-3xl font-extrabold leading-snug">{s("roadH")}</h2>
            <p className="mt-1 max-w-3xl text-lg">{s("roadT")}</p>
            <div className="relative mt-8">
              {/* a straight road: down the side on phones, across on large screens */}
              <span aria-hidden className="absolute bottom-0 left-[1.15rem] top-0 w-7 rounded-full bg-road lg:inset-x-0 lg:bottom-auto lg:top-3 lg:h-9 lg:w-auto" />
              <span aria-hidden className="absolute bottom-2 left-[1.95rem] top-2 border-l-[3px] border-dashed border-ticket lg:inset-x-3 lg:bottom-auto lg:top-[1.85rem] lg:border-l-0 lg:border-t-[3px]" />
              <ol className="relative grid gap-7 lg:grid-cols-5 lg:gap-5">
                {STOPS.map((k, i) => (
                  <li key={k} className="flex gap-4 lg:block lg:text-center">
                    <span className="grid h-16 w-16 shrink-0 place-items-center lg:mx-auto">
                      {i === 0 ? <MiniBus className="h-16 w-14" /> : <span className="grid h-10 w-10 place-items-center rounded-full border-4 border-white bg-brand-ink font-extrabold text-white">{i + 1}</span>}
                    </span>
                    <span className="lg:mt-3 lg:block"><span className="block text-xl font-extrabold">{t(k, lang)}</span><span className="block">{s(STOP_TEXT[i])}</span></span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* Voice, on bus red like the recording screen */}
        <section className="bg-bus text-white">
          <div className="mx-auto grid max-w-7xl items-center gap-8 px-5 py-12 lg:grid-cols-[1fr_auto] lg:px-8 lg:py-16">
            <div>
              <h2 className="text-3xl font-extrabold leading-snug lg:text-4xl">{s("voiceH")}</h2>
              <p className="mt-3 max-w-2xl text-lg">{s("voiceT")}</p>
              <ul className="mt-5 space-y-2 text-lg font-bold">
                {(["v1", "v2", "v3"] as const).map((k) => <li key={k} className="flex items-start gap-3"><Icon name="check" className="mt-1 h-6 w-6 shrink-0 text-sun" strokeWidth={3} /> {s(k)}</li>)}
              </ul>
            </div>
            <Link href="/citizen" aria-label={s("speakNow")} className="mx-auto grid h-44 w-44 place-items-center rounded-full bg-sun text-ink transition hover:bg-ticket lg:mx-16 lg:h-56 lg:w-56"><Icon name="mic" className="h-24 w-24" strokeWidth={2} /></Link>
          </div>
        </section>

        {/* Safety */}
        <section id="safety" className="scroll-mt-20 bg-brand-900 text-white">
          <div className="mx-auto grid max-w-7xl items-center gap-8 px-5 py-12 lg:grid-cols-2 lg:px-8 lg:py-16">
            <div className="flex flex-col gap-5 sm:flex-row">
              <SafetyShield className="h-24 w-24 shrink-0" />
              <div>
                <h2 className="text-3xl font-extrabold leading-snug">{s("dangerH")}</h2>
                <p className="mt-3 text-lg text-brand-100">{s("dangerT")}</p>
                <Link href="/private" className="mt-5 inline-flex min-h-14 items-center gap-2 rounded-full bg-sun px-6 text-lg font-bold text-ink hover:bg-ticket"><Icon name="lock" /> {p("title", lang)}</Link>
              </div>
            </div>
            <ul className="space-y-3">
              {([["112", "hp112"], ["181", "hp181"], ["1098", "hp1098"]] as const).map(([n, k]) => (
                <li key={n}><a href={`tel:${n}`} className="flex min-h-16 items-center justify-between rounded-2xl bg-white px-6 text-lg font-bold text-ink hover:bg-mist">{s(k)} <span className="text-3xl font-extrabold">{n}</span></a></li>
              ))}
            </ul>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
