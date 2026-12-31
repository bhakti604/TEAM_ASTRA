// Signed-in sessions, kept in this browser. Two separate sessions: a citizen account and the admin console.
// The backend checks every request; these values only decide what the UI shows.
import { useMemo, useSyncExternalStore } from "react";

export type Kind = "citizen" | "officer";
export interface Session {
  token: string;
  name: string;
  phone_masked?: string;
  // officer console only
  username?: string;
  role?: "ADMIN" | "OFFICER";
  department_id?: string | null;
  level?: "DUTY" | "SUPERVISOR" | "SENIOR" | null;
  can_view_identity?: boolean;
}

const KEY: Record<Kind, string> = { citizen: "pratisaad.session", officer: "pratisaad.adminSession" };
const EVENT = "pratisaad:session";

export function getSession(kind: Kind): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(KEY[kind]);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function setSession(kind: Kind, s: Session | null): void {
  if (s) localStorage.setItem(KEY[kind], JSON.stringify(s));
  else localStorage.removeItem(KEY[kind]);
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(cb: () => void) {
  window.addEventListener("storage", cb);
  window.addEventListener(EVENT, cb);
  return () => {
    window.removeEventListener("storage", cb);
    window.removeEventListener(EVENT, cb);
  };
}

/** Signed in, signed out or changed, in this tab or another one. */
export const onSession = subscribe;

/** `undefined` while the page hydrates (unknown yet), then the session or `null`. */
export function useSession(kind: Kind): Session | null | undefined {
  const raw = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(KEY[kind]) ?? "",
    () => undefined as unknown as string,
  );
  return useMemo(() => {
    if (raw === undefined) return undefined;
    if (!raw) return null;
    try {
      return JSON.parse(raw) as Session;
    } catch {
      return null;
    }
  }, [raw]);
}

/** Where to go after signing in: a same-site path from ?next=, never another site. */
export function nextPath(fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const n = new URLSearchParams(window.location.search).get("next") ?? "";
  return n.startsWith("/") && !n.startsWith("//") ? n : fallback;
}
