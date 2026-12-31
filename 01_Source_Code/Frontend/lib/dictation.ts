// Browser speech recognition, used only when the server has no speech service. Chrome and Edge support Marathi and
// Hindi; the browser maker processes the audio (the app says so before the first use).
import type { Lang } from "./api";

interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}
type Ctor = new () => Recognition;
const ctor = (): Ctor | undefined => {
  if (typeof window === "undefined") return undefined;
  const w = window as unknown as { SpeechRecognition?: Ctor; webkitSpeechRecognition?: Ctor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};

export const dictationSupported = () => Boolean(ctor());

/** Starts listening; `heard` gets the words so far, `done` the final words (or an error code) once. Returns a function that stops listening. */
export function dictate(lang: Lang, heard: (text: string) => void, done: (text: string, error?: string) => void): () => void {
  const r = new (ctor()!)();
  r.lang = `${lang}-IN`;
  r.interimResults = true;
  r.continuous = true;
  let text = "";
  let error: string | undefined;
  r.onresult = (e) => {
    text = Array.from(e.results).filter((x) => x.isFinal).map((x) => x[0].transcript).join(" ");
    heard(Array.from(e.results).map((x) => x[0].transcript).join(" ").trim());
  };
  r.onerror = (e) => {
    error = e.error;
  };
  r.onend = () => done(text.trim(), text.trim() ? undefined : error ?? "no-speech");
  r.start();
  return () => r.stop();
}
