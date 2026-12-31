"use client";

import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { setSession, useSession } from "@/lib/session";
import { pill, Wordmark } from "../common/ui";
import { Icon } from "./Icon";
import { LangSwitch, useSite } from "./LangSwitch";

/** Public header. The officer link only leads to a sign-in page; the server refuses every officer request without it. */
export function SiteHeader() {
  const user = useSession("citizen");
  const { s } = useSite();
  const [open, setOpen] = useState(false);
  const links = [
    { href: "/", label: s("home") },
    { href: "/citizen", label: s("file") },
    { href: "/citizen?open=list", label: s("trackNav") },
    { href: "/#how", label: s("how") },
  ];
  const item = "flex min-h-11 items-center rounded-full px-3.5 font-semibold hover:bg-mist";
  const account = user ? (
    <button type="button" onClick={() => setSession("citizen", null)} className={`${item} gap-2`}><Icon name="logout" className="h-4 w-4" /> {s("signOut")}</button>
  ) : (
    <Link href="/login" className={`${pill.forest} min-h-11`}>{s("citizenLogin")}</Link>
  );
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-white">
      <div className="mx-auto flex max-w-7xl items-center gap-2 px-4 py-2.5 lg:px-8">
        <Link href="/" aria-label="PRATISAAD home"><Wordmark sub="Pratisaad" /></Link>
        <nav className="ml-4 hidden text-[0.95rem] xl:flex" aria-label="Main">
          {links.map((l) => <Link key={l.href} href={l.href} className={item}>{l.label}</Link>)}
        </nav>
        <div className="ml-auto hidden sm:block"><LangSwitch /></div>
        <div className="hidden items-center gap-1 text-[0.95rem] xl:flex">
          <Link href="/officer/login" className={item}>{s("officerLogin")}</Link>
          {account}
        </div>
        <button type="button" className="ml-auto grid h-12 w-12 place-items-center rounded-full hover:bg-mist sm:ml-0 xl:hidden" aria-label={s("menu")} aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name={open ? "close" : "menu"} className="h-7 w-7" />
        </button>
      </div>
      {open && (
        <div className="space-y-1 border-t border-line px-4 py-3 text-lg xl:hidden">
          <div className="pb-2 sm:hidden"><LangSwitch wide /></div>
          {links.map((l) => <Link key={l.href} href={l.href} onClick={() => setOpen(false)} className={`${item} min-h-12`}>{l.label}</Link>)}
          <Link href="/officer/login" className={`${item} min-h-12`}>{s("officerLogin")}</Link>
          <div className="pt-2">{account}</div>
        </div>
      )}
    </header>
  );
}

interface InstallEvent extends Event { prompt(): Promise<unknown> }
let offer: InstallEvent | null = null;
if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    offer = e as InstallEvent;
    window.dispatchEvent(new Event("pratisaad:install"));
  });
}
const onOffer = (cb: () => void) => {
  window.addEventListener("pratisaad:install", cb);
  return () => window.removeEventListener("pratisaad:install", cb);
};

/** Appears only when this browser really offers to install the app. */
export function InstallButton() {
  const ready = useSyncExternalStore(onOffer, () => offer !== null, () => false);
  const { s } = useSite();
  if (!ready) return null;
  return (
    <button type="button" className={`${pill.sage} mt-4`} onClick={() => void offer?.prompt().finally(() => {
      offer = null; // a browser lets an offer be used once
      window.dispatchEvent(new Event("pratisaad:install"));
    })}><Icon name="download" /> {s("install")}</button>
  );
}

export function SiteFooter() {
  const { s } = useSite();
  const link = "inline-flex min-h-11 items-center underline-offset-4 hover:underline";
  return (
    <footer className="bg-ink text-white">
      <div className="mx-auto grid max-w-7xl gap-8 px-5 py-10 md:grid-cols-[1.6fr_1fr_1fr] lg:px-8">
        <div>
          <Wordmark light sub="Pratisaad" />
          <p className="mt-4 max-w-sm text-brand-100">{s("footer")}</p>
          <InstallButton />
        </div>
        <div>
          <h2 className="font-bold">{s("citizens")}</h2>
          <ul className="mt-1 text-brand-100">
            <li><Link className={link} href="/citizen">{s("file")}</Link></li>
            <li><Link className={link} href="/citizen?open=list">{s("track")}</Link></li>
            <li><Link className={link} href="/register">{s("create")}</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="font-bold">{s("safety")}</h2>
          <ul className="mt-1 text-brand-100">
            {([["112", "hp112"], ["181", "hp181"], ["1098", "hp1098"]] as const).map(([n, k]) => <li key={n}><a className={link} href={`tel:${n}`}>{n} · {s(k)}</a></li>)}
          </ul>
        </div>
      </div>
      <p className="mx-auto max-w-7xl border-t border-white/20 px-5 py-4 text-sm text-brand-100 lg:px-8">© 2026 PRATISAAD · {s("cell")} · HackFusion 4.0</p>
    </footer>
  );
}
