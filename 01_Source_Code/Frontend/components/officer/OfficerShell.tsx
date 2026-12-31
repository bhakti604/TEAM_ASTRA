"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { GRV_PATTERN } from "@/lib/api";
import { officerLogout, type Summary } from "@/lib/officer-api";
import { useSession } from "@/lib/session";
import { Splash } from "../common/Splash";
import { MiniBus } from "../illustrations/Bus";
import { Icon } from "../site/Icon";
import { LiveBar } from "./LiveBar";
import { Empty } from "./ui";

type Tab = { href: string; label: string; icon: string; need?: "desk" | "district" | "admin"; group: "Daily work" | "See the pattern" | "Administration" };
const TABS: Tab[] = [
  { href: "/officer", label: "Queue", icon: "list", group: "Daily work" },
  { href: "/officer/incidents", label: "Groups", icon: "layers", group: "Daily work" },
  { href: "/officer/alerts", label: "Alerts", icon: "bell", group: "Daily work" },
  { href: "/officer/work-orders", label: "Work orders", icon: "check", group: "Daily work" },
  { href: "/officer/tasks", label: "Department tasks", icon: "arrow", group: "Daily work" },
  { href: "/officer/desk", label: "Coordination desk", icon: "eye", need: "desk", group: "Daily work" },
  { href: "/officer/security", label: "Security log", icon: "lock", group: "Daily work" },
  { href: "/officer/map", label: "Hotspot map", icon: "map", group: "See the pattern" },
  { href: "/officer/recurring", label: "Recurring problems", icon: "search", group: "See the pattern" },
  { href: "/officer/insights", label: "Bottlenecks", icon: "clock", group: "See the pattern" },
  { href: "/officer/ask", label: "Ask the district", icon: "chart", need: "district", group: "See the pattern" },
  { href: "/officer/policy", label: "Policy updates", icon: "file", need: "admin", group: "Administration" },
  { href: "/officer/team", label: "Officers", icon: "user", need: "admin", group: "Administration" },
  { href: "/officer/drill", label: "Monsoon Drill", icon: "rain", need: "admin", group: "Administration" },
  { href: "/officer/mission-control", label: "Mission Control", icon: "activity", need: "admin", group: "Administration" },
  { href: "/officer/kavach", label: "Kavach", icon: "shield", need: "admin", group: "Administration" },
  { href: "/officer/ledger", label: "Sakshi Ledger", icon: "ledger", need: "admin", group: "Administration" },
  { href: "/officer/eval", label: "Eval", icon: "sparkles", need: "admin", group: "Administration" },
];
const FIRST = 5; // these stay visible on large screens; the rest is one press away under "All tools"

/** Admin console frame. Without an admin session every page sends you to /officer/login; the backend
 *  refuses every admin request without one too, so hiding the pages is not the only protection. */
export function OfficerShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const s = useSession("officer");
  const [menu, setMenu] = useState(false);
  const [unread, setUnread] = useState(0);
  const [find, setFind] = useState("");
  const isLogin = path === "/officer/login";

  useEffect(() => {
    if (!isLogin && s === null) router.replace("/officer/login");
  }, [isLogin, s, router]);

  const onSummary = useCallback((x: Summary) => setUnread(x.unacknowledged_alerts), []);

  if (isLogin) return <>{children}</>;
  if (!s) return <Splash />;

  const active = (href: string) =>
    href === "/officer" ? path === "/officer" || path.startsWith("/officer/grievances") : path.startsWith(href);
  // The server enforces the same limits; this only hides what an officer cannot open.
  const isAdmin = s.role === "ADMIN";
  const district = s.department_id === "D020";
  const may = (t: Tab) => !t.need || isAdmin || (t.need === "desk" && (district || s.level === "SUPERVISOR" || s.level === "SENIOR")) || (t.need === "district" && district);
  const role = isAdmin ? "Administrator" : district ? "District coordinator" : `${s.level === "SENIOR" ? "Senior officer" : s.level === "SUPERVISOR" ? "Supervisor" : "Duty officer"}, ${s.department_id ?? ""}`;
  const tabs = TABS.filter(may);
  const here = TABS.find((t) => active(t.href));

  const signOut = () => {
    officerLogout();
    router.replace("/officer/login");
  };
  const link = (t: Tab, wide: boolean) => (
    <Link key={t.href} href={t.href} onClick={() => setMenu(false)} aria-current={active(t.href) ? "page" : undefined}
      className={`flex min-h-11 items-center gap-2.5 rounded-full px-3 font-semibold ${
        active(t.href) ? (wide ? "bg-sun text-ink" : "text-sun underline decoration-2 underline-offset-8") : wide ? "text-ink hover:bg-mist" : "text-white hover:bg-white/10"}`}>
      {wide && <Icon name={t.icon} className="h-5 w-5" />}{t.label}
    </Link>
  );
  // the queue and the case page bring their own headings
  const ownHeading = path === "/officer" || path.startsWith("/officer/grievances");

  return (
    <div className="flex min-h-dvh flex-1 flex-col bg-mist">
      <header className="sticky top-0 z-40 bg-ink text-white">
        <nav aria-label="Dashboard sections" className="relative mx-auto flex max-w-[110rem] items-center gap-1 px-3 py-1.5 text-[0.92rem] lg:px-6">
          <Link href="/officer" className="mr-2 flex min-h-11 items-center gap-2 text-xl font-extrabold" aria-label="PRATISAAD officer desk"><MiniBus className="h-8 w-7" /> प्रतिसाद</Link>
          <div className="hidden xl:flex">{tabs.slice(0, FIRST).map((t) => link(t, false))}</div>
          <button type="button" aria-expanded={menu} aria-controls="all-tools" onClick={() => setMenu(!menu)}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 font-semibold hover:bg-white/10"><Icon name={menu ? "close" : "menu"} /> <span className="max-[430px]:sr-only">All tools</span></button>
          <form role="search" className="ml-auto hidden md:block" onSubmit={(e) => {
            e.preventDefault();
            const m = find.match(GRV_PATTERN);
            if (!m) return;
            setFind("");
            router.push(`/officer/grievances/${m[0].toUpperCase()}`);
          }}>
            <label className="relative block"><span className="sr-only">Open a complaint by its number</span>
              <Icon name="search" className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink" />
              <input value={find} onChange={(e) => setFind(e.target.value)} placeholder="GRV-2026-00001" className="min-h-10 w-44 rounded-full bg-white pl-9 pr-3 text-sm text-ink placeholder:text-muted" /></label>
          </form>
          <Link href="/officer/alerts" aria-label={`Notifications, ${unread} unread`} className="relative ml-auto grid h-11 w-11 place-items-center rounded-full hover:bg-white/10 md:ml-1">
            <Icon name="bell" className="h-6 w-6" />
            {unread > 0 && <span aria-hidden className="absolute right-0 top-0 min-w-5 rounded-full bg-sun px-1 text-center text-xs font-extrabold leading-5 text-ink">{unread > 99 ? "99+" : unread}</span>}
          </Link>
          <span className="ml-2 hidden max-w-52 text-right text-sm leading-tight lg:block"><span className="block truncate font-bold">{s.name}</span><span className="block text-xs text-brand-100">{role}</span></span>
          <button type="button" onClick={signOut} aria-label="Sign out" title="Sign out" className="grid h-11 w-11 place-items-center rounded-full hover:bg-white/10"><Icon name="logout" /></button>

          {menu && (
            <div id="all-tools" className="absolute inset-x-0 top-full max-h-[calc(100dvh-4rem)] overflow-y-auto border-b-4 border-bus bg-white p-4 text-ink shadow-xl lg:inset-x-6 lg:rounded-b-3xl">
              <p className="mb-3 text-sm lg:hidden">{s.name} · {role}</p>
              <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                {(["Daily work", "See the pattern", "Administration"] as const).map((g) => {
                  const list = tabs.filter((t) => t.group === g);
                  return list.length > 0 && <div key={g}><p className="mb-1 px-3 font-extrabold">{g}</p>{list.map((t) => link(t, true))}</div>;
                })}
              </div>
            </div>
          )}
        </nav>
      </header>
      <LiveBar key={s.token} onSummary={onSummary} />
      {menu && <button type="button" data-tight aria-label="Close the menu" tabIndex={-1} className="fixed inset-0 z-30 bg-ink/40" onClick={() => setMenu(false)} />}
      {here && !may(here) ? (
        <main className="mx-auto w-full max-w-7xl p-4 lg:p-8"><Empty>{here.need === "desk" ? "This page is for supervisors, senior officers and the district coordination cell." : "This page is for administrators only."}</Empty></main>
      ) : path === "/officer" ? (
        <main className="flex flex-1 flex-col">{children}</main>
      ) : (
        <main className="mx-auto w-full max-w-7xl px-4 py-5 lg:px-8">
          {!ownHeading && <h1 className="mb-4 text-2xl font-extrabold lg:text-3xl">{here?.label ?? "Officer desk"}</h1>}
          {children}
        </main>
      )}
    </div>
  );
}
