"use client";

import { useEffect, useState } from "react";
import { MiniBus } from "../illustrations/Bus";

// Status colours: always paired with a shape and a word, never colour alone.
export const STATUS = {
  critical: { color: "#cd351f", icon: "■" },
  serious: { color: "#c2571a", icon: "▲" },
  warning: { color: "#b98900", icon: "◆" },
  good: { color: "#4c7a2f", icon: "●" },
} as const;

export function StatusChip({ level, children }: { level: keyof typeof STATUS; children: React.ReactNode }) {
  const s = STATUS[level];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-line bg-white px-2 py-0.5 text-xs font-semibold text-ink">
      <span aria-hidden style={{ color: s.color }}>
        {s.icon}
      </span>
      {children}
    </span>
  );
}

export function Pill({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "brand" | "safe" }) {
  const cls =
    tone === "brand" ? "bg-brand-50 text-brand-ink" : tone === "safe" ? "bg-safe-50 text-safe-700" : "bg-paper text-muted";
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{children}</span>;
}

export function GateBadge({ decision, rule }: { decision: string | null; rule: string | null }) {
  if (!decision) return <Pill>—</Pill>;
  return decision === "AUTO_ROUTE" ? (
    <StatusChip level="good">AUTO · {rule?.split("_")[0]}</StatusChip>
  ) : (
    <StatusChip level={rule?.startsWith("R1") ? "critical" : "warning"}>HUMAN · {rule?.split("_")[0]}</StatusChip>
  );
}

export function useNow(intervalMs = 30000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}

export const parseUtc = (iso: string) => new Date(iso.endsWith("Z") ? iso : `${iso}Z`);

/** SLA countdown, e.g. "4h left", "2d left", "overdue 3h". */
export function Countdown({ due, closed }: { due: string | null; closed?: boolean }) {
  const now = useNow();
  if (!due) return <span className="text-muted">—</span>;
  if (closed) return <span className="text-muted">done</span>;
  const ms = parseUtc(due).getTime() - now;
  const h = Math.abs(ms) / 3.6e6;
  const txt = h >= 48 ? `${Math.round(h / 24)}d` : `${Math.max(1, Math.round(h))}h`;
  if (ms < 0) return <StatusChip level="critical">overdue {txt}</StatusChip>;
  if (h < 24) return <StatusChip level="serious">{txt} left</StatusChip>;
  return <span className="text-sm text-ink">{txt} left</span>;
}

export function Meter({ value, label }: { value: number | null | undefined; label: string }) {
  const v = Math.max(0, Math.min(1, value ?? 0));
  return (
    <div>
      <div className="flex justify-between text-xs text-muted">
        <span>{label}</span>
        <span className="font-semibold text-ink">{value == null ? "—" : v.toFixed(2)}</span>
      </div>
      <div className="mt-1 h-2 rounded-full bg-brand-100" role="meter" aria-valuemin={0} aria-valuemax={1} aria-valuenow={v} aria-label={label}>
        <div className="h-2 rounded-full" style={{ width: `${v * 100}%`, background: "#3b4d2f" }} />
      </div>
    </div>
  );
}

export function Card({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="rounded-3xl border border-line bg-white p-5">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="text-lg font-extrabold leading-snug text-ink">
          {title}
        </h2>
        {right}
      </div>
      {children}
    </section>
  );
}

export const btn = "min-h-11 rounded-full px-4 text-sm font-bold transition disabled:opacity-50";
export const btnPrimary = `${btn} bg-ink text-white hover:bg-road`;
export const btnGhost = `${btn} border-2 border-ink bg-white text-ink hover:bg-mist`;
export const btnDanger = `${btn} border-2 border-bus-deep bg-white text-bus-deep hover:bg-danger-50`;
export const field = "min-h-11 w-full rounded-xl border-2 border-line bg-white px-3 py-2 text-sm text-ink outline-none focus:border-brand-ink";

/** Nothing to show: a bus waiting at an empty stop, and what to do. */
export function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-3xl bg-white px-6 py-8 text-center">
      <MiniBus className="mx-auto h-16 w-14" />
      <p className="mt-2">{children}</p>
    </div>
  );
}

export function ErrorNote({ error }: { error: string | null }) {
  return error ? (
    <p role="alert" className="mt-2 rounded-xl bg-danger-50 px-3 py-2 text-sm text-danger-700">
      {error}
    </p>
  ) : null;
}
