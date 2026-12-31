// The chosen language, kept in this browser.
import { useSyncExternalStore } from "react";
import type { Lang } from "./api";

const LANG_KEY = "pratisaad.lang";
const LANG_EVENT = "pratisaad:lang";

export function savedLang(): Lang | null {
  const v = typeof window !== "undefined" ? localStorage.getItem(LANG_KEY) : null;
  return v === "mr" || v === "hi" || v === "en" ? v : null;
}

export function saveLang(lang: Lang): void {
  localStorage.setItem(LANG_KEY, lang);
  window.dispatchEvent(new Event(LANG_EVENT));
}

function subscribe(cb: () => void) {
  window.addEventListener("storage", cb);
  window.addEventListener(LANG_EVENT, cb);
  return () => {
    window.removeEventListener("storage", cb);
    window.removeEventListener(LANG_EVENT, cb);
  };
}

/** The language chosen on this device, shared by the public pages and the complaint app. Marathi until chosen. */
export function useLang(): Lang {
  return useSyncExternalStore(subscribe, () => savedLang() ?? "mr", () => "mr" as Lang);
}

/** False only on the first visit, before a language was chosen on this device. */
export function useLangChosen(): boolean {
  return useSyncExternalStore(subscribe, () => savedLang() !== null, () => true);
}
