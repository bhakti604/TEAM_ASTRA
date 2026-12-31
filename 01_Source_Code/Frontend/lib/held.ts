// Photos and a confirmed position that wait for the complaint to be registered. For a normal complaint the photos survive a closed
// page or a lost connection (IndexedDB on this phone); for a private one everything stays in memory only.
import { useSyncExternalStore } from "react";
import { api, ApiError, canRetry, type Spot } from "./api";
import { cleanPhoto } from "./exif";

export interface Held { key: string; account: string; draftId: string; gid?: string; blob: Blob; useLocation: boolean; photoPlace?: { lat: number; lng: number; at?: string } | null; since?: number }
/** spot belongs to `taluka`: when the complaint is changed to another taluka, the position is not sent. */
export interface Extra { spot?: Spot; taluka?: string; declined?: boolean }

let photos: Held[] = [];
const extras = new Map<string, Extra>();
/** Photos chosen before there is a complaint. Only in memory: closing the page removes them. */
export const START = "photo-start";
const KEEP_MS = 30 * 24 * 3600 * 1000; // as long as the server keeps an unfinished draft
const offDevice = new Set<string>([START]);
const listeners = new Set<() => void>();
let version = 0;
const changed = () => { version++; listeners.forEach((f) => f()); };
export const useHeld = () => useSyncExternalStore((f) => { listeners.add(f); return () => void listeners.delete(f); }, () => version, () => 0);

const db = () => new Promise<IDBDatabase>((ok, no) => {
  const r = indexedDB.open("pratisaad", 1);
  r.onupgradeneeded = () => r.result.createObjectStore("photos", { keyPath: "key" });
  r.onsuccess = () => ok(r.result);
  r.onerror = () => no(r.error);
});
async function disk<T>(mode: IDBTransactionMode, work: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  try {
    const d = await db();
    return await new Promise<T>((ok, no) => {
      const tx = d.transaction("photos", mode);
      const r = work(tx.objectStore("photos"));
      tx.oncomplete = () => { d.close(); ok(r.result); };
      tx.onerror = tx.onabort = () => { d.close(); no(tx.error); };
    });
  } catch {
    return undefined; // private window or full phone: memory only
  }
}
const save = (h: Held) => (offDevice.has(h.draftId) || !h.account ? Promise.resolve() : disk("readwrite", (s) => s.put(h)));
const erase = (key: string) => disk("readwrite", (s) => s.delete(key));

export const heldFor = (draftId: string) => photos.filter((h) => h.draftId === draftId && !h.gid);
export const waitingFor = (gid: string) => photos.filter((h) => h.gid === gid);
export const extraFor = (draftId: string): Extra => extras.get(draftId) ?? {};
export function setExtra(draftId: string, x: Partial<Extra>): void {
  extras.set(draftId, { ...extraFor(draftId), ...x });
  changed();
}
/** The confirmed position, unless the complaint now names another taluka. */
export const spotFor = (draftId: string, taluka: string | null): Spot | undefined => {
  const x = extraFor(draftId);
  return x.spot && x.taluka === taluka ? x.spot : undefined;
};

export function hold(given: Held): void {
  const h = { ...given, since: Date.now() };
  photos = [...photos, h];
  void save(h);
  changed();
}
/** The photos now belong to this draft. With `copy` they stay with the first one too: one picture can show two problems. */
export function adopt(from: string, to: string, copy = false): void {
  const mine = heldFor(from).map((h) => ({ ...h, draftId: to, key: copy ? crypto.randomUUID?.() ?? `${h.key}-${to.slice(-6)}` : h.key }));
  if (!mine.length) return;
  photos = [...(copy ? photos : photos.filter((h) => h.draftId !== from || h.gid)), ...mine];
  mine.forEach((h) => void save(h));
  changed();
}
export function letGo(key: string): void {
  photos = photos.filter((h) => h.key !== key);
  void erase(key);
  changed();
}
export function forgetDraft(draftId: string): void {
  photos.filter((h) => h.draftId === draftId && !h.gid).forEach((h) => letGo(h.key));
  extras.delete(draftId);
  changed();
}
/** "Remove GPS location": the position goes, and it is cut out of the waiting photos too. A photo that cannot be cleaned is dropped. */
export async function removePlace(draftId: string): Promise<void> {
  setExtra(draftId, { spot: undefined, taluka: undefined });
  for (const h of heldFor(draftId).filter((x) => x.useLocation)) {
    try {
      const next: Held = { ...h, blob: await cleanPhoto(h.blob), useLocation: false, photoPlace: null };
      photos = photos.map((x) => (x.key === h.key ? next : x));
      await save(next);
    } catch {
      letGo(h.key);
    }
  }
  changed();
}
/** The draft became protected: nothing of it stays on the phone. */
export function keepOffDevice(draftId: string): void {
  if (offDevice.has(draftId)) return;
  offDevice.add(draftId);
  photos.filter((h) => h.draftId === draftId).forEach((h) => void erase(h.key));
}
/** The same report without the account: new number, no position, nothing on the phone. */
export async function makeNameless(from: string, to: string): Promise<void> {
  await removePlace(from);
  keepOffDevice(from);
  offDevice.add(to);
  extras.delete(from);
  photos = photos.map((h) => (h.draftId === from ? { ...h, draftId: to, account: "" } : h));
  changed();
}

export async function loadHeld(account: string): Promise<void> {
  const all = (await disk<Held[]>("readonly", (s) => s.getAll())) ?? [];
  const old = all.filter((r) => !r.gid && r.since && Date.now() - r.since > KEEP_MS); // their draft no longer exists
  old.forEach((r) => void erase(r.key));
  const rows = all.filter((r) => !old.includes(r));
  photos = [...photos.filter((h) => !rows.some((r) => r.key === h.key)), ...rows.filter((r) => r.account === account)];
  changed();
}

let sending = false;
/** After the complaint is registered. Each photo has a key, so a repeated upload is stored once. False: some are still waiting. */
export async function sendHeld(draftId?: string, gid?: string): Promise<boolean> {
  if (draftId && gid) {
    photos = photos.map((h) => (h.draftId === draftId ? { ...h, gid } : h));
    photos.filter((h) => h.gid === gid).forEach((h) => void save(h));
    extras.delete(draftId);
    changed();
  }
  if (sending) return false;
  sending = true;
  try {
    for (const h of photos.filter((x) => x.gid)) {
      try {
        await api.addPhoto(h.gid!, h.blob, h.useLocation, h.key);
        letGo(h.key);
      } catch (e) {
        if (canRetry(e) || (e instanceof ApiError && ["signed_out", "rate_limited"].includes(e.failure))) return false;
        letGo(h.key); // the server does not take it (closed complaint, not a picture): sending it again cannot help
      }
    }
    return true;
  } finally {
    sending = false;
    changed();
    if (photos.some((h) => h.gid && h.gid === gid) && navigator.onLine) setTimeout(() => void sendHeld(), 15000);
  }
}
