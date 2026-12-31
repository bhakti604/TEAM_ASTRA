"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Lang } from "./api";
import { dictate, dictationSupported } from "./dictation";
import type { StringKey } from "./i18n";
import { VoiceRecorder } from "./recorder";

export type VoiceState = "idle" | "starting" | "recording" | "transcribing" | "error";

/** Voice input: the server's speech service when it has one, otherwise the browser's. The words always go back to the
 *  citizen for checking; nothing is filed from here. */
export function useVoice({ lang, serverVoice, onTranscript }: { lang: Lang; serverVoice: boolean; onTranscript: (text: string, traceId?: string) => void }) {
  const [state, setState] = useState<VoiceState>("idle");
  const [error, setError] = useState<StringKey | null>(null);
  const [heard, setHeard] = useState("");
  const [level, setLevel] = useState<number | null>(null);
  const rec = useRef<VoiceRecorder | null>(null);
  const stopDictation = useRef<(() => void) | null>(null);
  const kept = useRef<Blob | null>(null); // a recording that could not be sent yet
  const turn = useRef(0); // a cancelled attempt must not answer later

  const fail = (key: StringKey) => {
    setError(key);
    setState("error");
  };
  const finish = (text: string, traceId?: string) => {
    kept.current = null;
    setState("idle");
    onTranscript(text, traceId);
  };

  async function send(wav: Blob, me: number) {
    setState("transcribing");
    try {
      const r = await api.transcribe(wav, lang);
      if (me === turn.current) finish(r.text, r.trace_id);
    } catch (e) {
      if (me !== turn.current) return;
      const code = e instanceof ApiError ? e.status : -1;
      kept.current = code === 0 ? wav : null;
      fail(code === 0 ? "voiceNet" : code === 422 ? "noWords" : code === 503 ? "voiceOff" : "busyError");
    }
  }

  async function stop() {
    if (stopDictation.current) return stopDictation.current();
    const r = rec.current;
    if (!r) return;
    rec.current = null;
    const me = turn.current;
    setState("transcribing");
    try {
      await send(await r.stop(), me);
    } catch {
      if (me === turn.current) fail("noWords");
    }
  }

  async function start() {
    const me = ++turn.current;
    setError(null);
    setHeard("");
    setLevel(null);
    if (kept.current) return send(kept.current, me);
    if (!serverVoice) {
      if (!dictationSupported()) return fail("voiceOff");
      try {
        stopDictation.current = dictate(lang, (x) => me === turn.current && setHeard(x), (text, err) => {
          if (me !== turn.current) return;
          stopDictation.current = null;
          if (text) finish(text);
          else fail(err === "not-allowed" ? "micDenied" : err === "network" || err === "service-not-allowed" ? "voiceOff" : "noWords");
        });
        setState("recording");
      } catch {
        fail("voiceOff");
      }
      return;
    }
    if (!VoiceRecorder.supported()) return fail("micDenied");
    setState("starting");
    const r = new VoiceRecorder();
    try {
      await r.start(() => void stop(), setLevel);
      if (me !== turn.current) return r.cancel();
      rec.current = r;
      setState("recording");
    } catch {
      if (me === turn.current) fail("micDenied");
    }
  }

  function cancel() {
    turn.current++;
    kept.current = null;
    stopDictation.current?.();
    stopDictation.current = null;
    rec.current?.cancel();
    rec.current = null;
    setState("idle");
  }
  useEffect(() => () => {
    stopDictation.current?.();
    rec.current?.cancel();
  }, []);

  return { state, error, heard, level, start: () => void start(), stop: () => void stop(), cancel };
}
