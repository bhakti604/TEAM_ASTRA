"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { getPrivate, quickExit, setPrivate, usePrivate } from "@/lib/private";
import { p, type PrivacyKey } from "@/lib/privacy-i18n";
import { useLang } from "@/lib/storage";
import { field, pill } from "../common/ui";
import { SafetyShield } from "../illustrations/SafetyShield";
import { Icon } from "../site/Icon";
import { LangSwitch } from "../site/LangSwitch";
import { ChatApp } from "./ChatApp";
import { QuickExit } from "./QuickExit";

/** Anonymous reporting: no account. The private code is shown once, kept in this page's memory only, and entered again later. */
export function PrivateGate() {
  const lang = useLang();
  const now = usePrivate();
  const [inside, setInside] = useState(false);
  const [entered, setEntered] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<PrivacyKey | null>(null);
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  if (now && inside) return <ChatApp anonymous userName="" account="" onLeave={() => setInside(false)} />;

  const failed = (e: unknown) => setError(!(e instanceof ApiError) || e.status === 0 || e.status >= 500 ? "noServer" : e.status === 429 ? "tooMany" : "badCode");
  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { code } = await api.startPrivate();
      setSaved(false);
      setPrivate({ code, fresh: true });
    } catch (e) {
      failed(e);
    } finally {
      setBusy(false);
    }
  }
  async function open(code: string) {
    setBusy(true);
    setError(null);
    const before = getPrivate();
    setPrivate({ code, fresh: false });
    try {
      await api.privateCase();
      setEntered("");
      setInside(true);
    } catch (e) {
      setPrivate(before);
      failed(e);
    } finally {
      setBusy(false);
    }
  }
  const alert = error && <p role="alert" className="font-semibold text-danger-700">{p(error, lang)}</p>;

  return (
    <div className="flex min-h-dvh flex-col bg-mist">
      <QuickExit lang={lang} onExit={() => quickExit(false)} />
      <header className="flex items-center justify-between gap-2 bg-brand-700 px-4 py-2">
        <Link href="/" aria-label="PRATISAAD home" className="flex min-h-11 items-center text-2xl font-extrabold">प्रतिसाद</Link>
        <LangSwitch />
      </header>
      <main className="mx-auto w-full max-w-xl flex-1 space-y-4 px-4 py-6">
        {now?.fresh ? (
          <section className="space-y-4 rounded-2xl bg-white p-5" aria-label={p("yourCode", lang)}>
            <h1 className="text-2xl font-extrabold">{p("yourCode", lang)}</h1>
            <p data-testid="private-code" className="break-words rounded-2xl border-2 border-dashed border-ink bg-ticket px-4 py-5 text-center font-mono text-2xl font-bold leading-relaxed">{now.code}</p>
            <button type="button" className={pill.outline} onClick={() => void navigator.clipboard?.writeText(now.code).then(() => setCopied(true)).catch(() => {})}><Icon name={copied ? "check" : "copy"} className="h-4 w-4" /> {p(copied ? "copied" : "copy", lang)}</button>
            <p className="font-bold">{p("codeOnce", lang)}</p>
            <p>{p("codeLost", lang)}</p>
            <label className="flex min-h-12 items-center gap-3 font-bold"><input type="checkbox" className="h-6 w-6" checked={saved} onChange={(e) => setSaved(e.target.checked)} /> {p("wrote", lang)}</label>
            <button type="button" disabled={!saved} className={`${pill.red} min-h-14 w-full text-lg`} onClick={() => { setPrivate({ ...now, fresh: false }); setInside(true); }}>{p("go", lang)}</button>
          </section>
        ) : (
          <>
            <section className="space-y-3 rounded-2xl bg-white p-5">
              <SafetyShield className="h-16 w-16" />
              <h1 className="text-2xl font-extrabold">{p("title", lang)}</h1>
              <p className="text-lg">{p("lead", lang)}</p>
              <p>{p("anonymousText", lang)}</p>
              <button type="button" disabled={busy} onClick={() => void start()} className={`${pill.red} min-h-14 w-full text-lg`}>{p("start", lang)}</button>
            </section>
            <section className="rounded-2xl bg-white p-5">
              <h2 className="font-extrabold">{p("haveCode", lang)}</h2>
              {now ? (
                <button type="button" disabled={busy} onClick={() => void open(now.code)} className={`${pill.forest} mt-3 min-h-14 w-full`}>{p("open", lang)}</button>
              ) : (
                <form className="mt-2 space-y-3" onSubmit={(e) => { e.preventDefault(); void open(entered.trim()); }}>
                  <label className="block"><span className="sr-only">{p("yourCode", lang)}</span>
                    <input className={`${field} font-mono uppercase`} name="pc" autoComplete="off" autoCapitalize="characters" spellCheck={false} value={entered} onChange={(e) => setEntered(e.target.value)} /></label>
                  <button type="submit" disabled={busy || entered.trim().length < 10} className={`${pill.forest} min-h-14 w-full`}>{p("open", lang)}</button>
                </form>
              )}
              <p className="mt-2 text-sm text-muted">{p("confirmExitCode", lang)}</p>
            </section>
            {alert}
            <section className="rounded-2xl bg-saffron-100 p-5">
              <h2 className="font-extrabold">{p("limitsTitle", lang)}</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">{(["limit1", "limit2", "limit3"] as const).map((k) => <li key={k}>{p(k, lang)}</li>)}</ul>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
