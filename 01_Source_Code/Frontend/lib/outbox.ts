// Complaints that could not be sent yet (no connection). They wait in this browser, per account, and are sent again
// with the same key, so the server registers each one exactly once even when an earlier attempt did arrive.
import type { Failure, IntakeDraft, Lang, Spot } from "./api";

/** `stuck`: the server answered, and sending the same thing again cannot help. It waits for the citizen, it is not repeated by itself. */
export type OutboxItem = { stuck?: Failure | "app"; tries?: number } & (
  | { kind: "text"; key: string; text: string; lang: Lang; traceId?: string; channel: "web" | "voice" }
  | { kind: "submit"; key: string; draft: IntakeDraft; contact: string | null; channel: "web" | "voice"; different?: boolean; spot?: Spot }
);

const outKey = (user: string) => `pratisaad.outbox.${user}`;
const typeKey = (user: string) => `pratisaad.typing.${user}`;

const usable = (x: OutboxItem) =>
  Boolean(x) && typeof x.key === "string" && (x.kind === "text" ? typeof x.text === "string" && x.text.trim() !== "" : x.kind === "submit" && typeof x.draft?.description_original === "string");

/** Entries that cannot be read are skipped here but stay in the browser's storage: nothing the citizen wrote is deleted silently. */
export function readOutbox(user: string): OutboxItem[] {
  return stored(user).filter(usable);
}

function stored(user: string): OutboxItem[] {
  const raw = localStorage.getItem(outKey(user));
  if (!raw) return [];
  try {
    const items: unknown = JSON.parse(raw);
    if (Array.isArray(items)) return items as OutboxItem[];
  } catch {
    /* kept below */
  }
  localStorage.setItem(`${outKey(user)}.unreadable`, raw);
  localStorage.removeItem(outKey(user));
  return [];
}

function write(user: string, items: OutboxItem[]) {
  if (items.length) localStorage.setItem(outKey(user), JSON.stringify(items));
  else localStorage.removeItem(outKey(user));
}

export function putOutbox(user: string, item: OutboxItem): OutboxItem[] {
  const now = readOutbox(user);
  // the same words sent again while the first are still waiting are one complaint, not two
  if (item.kind === "text" && now.some((x) => x.kind === "text" && x.key !== item.key && x.text.trim().toLowerCase() === item.text.trim().toLowerCase())) return now;
  write(user, [...stored(user).filter((x) => x?.key !== item.key), item]);
  return readOutbox(user);
}

/** Remember why an item could not be delivered (or clear it, to let it be sent again). */
export function markOutbox(user: string, key: string, stuck: OutboxItem["stuck"]): OutboxItem[] {
  write(user, stored(user).map((x) => (x?.key === key ? { ...x, stuck } : x)));
  return readOutbox(user);
}

/** Count an attempt before it is made; the server writes the number into the history of the complaint. */
export function countTry(user: string, key: string): number {
  write(user, stored(user).map((x) => (x?.key === key ? { ...x, tries: (x.tries ?? 0) + 1 } : x)));
  return readOutbox(user).find((x) => x.key === key)?.tries ?? 1;
}

export function dropOutbox(user: string, key: string): OutboxItem[] {
  write(user, stored(user).filter((x) => x?.key !== key));
  return readOutbox(user);
}

export const newKey = (): string =>
  typeof crypto.randomUUID === "function" ? crypto.randomUUID() : Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

/** The words typed but not sent yet survive a closed tab or an empty battery. */
export const readTyping = (user: string): string => localStorage.getItem(typeKey(user)) ?? "";
export function saveTyping(user: string, text: string): void {
  if (text) localStorage.setItem(typeKey(user), text);
  else localStorage.removeItem(typeKey(user));
}
