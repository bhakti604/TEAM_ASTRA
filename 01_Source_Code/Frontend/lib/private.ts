// The private code of an anonymous complaint. It lives only in this page's memory: not in localStorage, not in a cookie, not in
// the address. Closing or reloading the page forgets it; the citizen enters it again.
import { useSyncExternalStore } from "react";
import { setSession } from "./session";

interface Private { code: string; fresh: boolean; draftId?: string }
let now: Private | null = null;
const listeners = new Set<() => void>();

export const getPrivate = () => now;
export const getCode = () => now?.code ?? null;
export function setPrivate(p: Private | null): void {
  now = p;
  listeners.forEach((f) => f());
}
export const onPrivate = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};
export const usePrivate = () => useSyncExternalStore(onPrivate, getPrivate, () => null);

/** Words that must not be kept on a phone that others may use. The server decides about protection; this only decides about saving here. */
const PERSONAL = /harass|molest|rape|abuse|stalk|violence|beat|threat|brib|corrupt|blackmail|assault|hiv|suicid|chhed|rishwat|छेड|छेड़|त्रास दे|पाठलाग|मारहाण|मारपीट|अत्याचार|बलात्कार|हिंसा|धमकी|लाच|रिश्वत|भ्रष्टाचार|घूस|पीछा/i;
export const looksPersonal = (text: string) => PERSONAL.test(text);

/** Leave at once: nothing stays on the screen, "back" does not return here, and the account is signed out. */
export function quickExit(signOut: boolean): void {
  document.documentElement.style.display = "none"; // at once, also when the next page loads slowly
  window.location.replace("https://www.google.com/search?q=weather+nanded");
  setPrivate(null);
  if (signOut) setSession("citizen", null);
}
