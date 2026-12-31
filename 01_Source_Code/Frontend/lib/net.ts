// Whether the last request reached the server. Written by the two API clients, read by the live connection (lib/live.ts).
import type { Kind } from "./session";

/** "private": an anonymous complaint opened with its code. */
export type Line = Kind | "private";

type Listener = (ok: boolean) => void;
const listeners: Record<Line, Set<Listener>> = { citizen: new Set(), officer: new Set(), private: new Set() };
export const reportNet = (kind: Line, ok: boolean) => listeners[kind].forEach((f) => f(ok));
export function onNet(kind: Line, f: Listener): () => void {
  listeners[kind].add(f);
  return () => void listeners[kind].delete(f);
}
