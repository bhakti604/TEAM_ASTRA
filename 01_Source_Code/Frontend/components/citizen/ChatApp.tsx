"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  api,
  ApiError,
  canRetry,
  GRV_PATTERN,
  type Choice,
  type DraftResponse,
  type IntakeDraft,
  type KnownIssue,
  type Lang,
  type FollowedProblem,
  type MyComplaint,
  type NextDraft,
  type OutsideArea,
  type PhotoReading,
  type SavedDraft,
  type SubmitResponse,
  type TrackResponse,
} from "@/lib/api";
import { COMMON, FAMILY } from "@/lib/category";
import { adopt, forgetDraft, heldFor, keepOffDevice, loadHeld, makeNameless, sendHeld, spotFor, START } from "@/lib/held";
import { t } from "@/lib/i18n";
import { countTry, dropOutbox, markOutbox, newKey, putOutbox, readOutbox, readTyping, saveTyping, type OutboxItem } from "@/lib/outbox";
import { getPrivate, looksPersonal, quickExit, setPrivate } from "@/lib/private";
import { p } from "@/lib/privacy-i18n";
import { setSession } from "@/lib/session";
import { saveLang, useLang } from "@/lib/storage";
import { useVoice } from "@/lib/use-voice";
import { pill, Wordmark } from "../common/ui";
import { BusMic, PratisaadBus } from "../illustrations/Bus";
import { RoadScene } from "../illustrations/Landscape";
import { Icon } from "../site/Icon";
import { LangSwitch } from "../site/LangSwitch";
import { DraftCard, KnownIssueCard, NextDraftCard, RegisteredCard } from "./cards";
import { CategoryGrid, type Shortcut } from "./CategoryGrid";
import { useLive } from "@/lib/live";
import { ComplaintJourney } from "./ComplaintJourney";
import { MyComplaints } from "./MyComplaints";
import { PhotoStart } from "./PhotoStart";
import { PlaceAndPhoto, Thumb } from "./PlaceAndPhoto";
import { PrivacyChoice } from "./PrivacyChoice";
import { QuickExit } from "./QuickExit";
import { EmergencyCard, SafeCard, SafeMode } from "./SafeMode";
import { VoiceScreen } from "./VoiceScreen";

/** A draft the server has declared complete. Only this can be shown as a ticket. */
type Ready = DraftResponse & { draft_id: string; draft: IntakeDraft };
type Msg =
  | { id: number; from: "me"; kind: "text"; text: string; voice?: boolean }
  | { id: number; from: "bot"; kind: "text"; text: string; tone?: "error" | "info" }
  | { id: number; from: "bot"; kind: "pick"; family: Shortcut }
  | { id: number; from: "bot"; kind: "ask"; text: string; choices: Choice[] }
  | { id: number; from: "me"; kind: "photos"; blobs: Blob[] }
  | { id: number; from: "bot"; kind: "camera" }
  | { id: number; from: "bot"; kind: "seen"; text: string; choices: Choice[]; reading: PhotoReading }
  | { id: number; from: "bot"; kind: "emergency" }
  | { id: number; from: "bot"; kind: "draft"; data: Ready; channel: "web" | "voice"; filed?: boolean; different?: boolean; editing?: boolean }
  | { id: number; from: "bot"; kind: "next"; next: NextDraft }
  | { id: number; from: "bot"; kind: "services"; services: OutsideArea["services"] }
  | { id: number; from: "bot"; kind: "safe" }
  | { id: number; from: "bot"; kind: "known"; known: KnownIssue; data: Ready; channel: "web" | "voice" }
  | { id: number; from: "bot"; kind: "registered"; res: SubmitResponse };

// Omit that keeps each union member separate (plain Omit<Union, K> collapses the union).
type NewMsg = Msg extends infer M ? (M extends Msg ? Omit<M, "id"> : never) : never;

/** The draft the next message belongs to: an answer to its question, or a correction of its ticket (ready). */
type Pending = { draftId: string; channel: "web" | "voice"; asking: string | null; ready: boolean } | null;
const alreadyFiled = (e: unknown) => (e instanceof ApiError && e.status === 409 ? (e.data as { id?: string } | undefined)?.id : undefined);

const codeOf = (e: unknown) => (e instanceof ApiError ? (e.data as { code?: string } | undefined)?.code : undefined);
/** Not registered: a question is open, or the place is outside the district. The reply brings the draft back to correct it. */
const needsMore = (e: unknown) =>
  ["needs_clarification", "OUTSIDE_JURISDICTION"].includes(codeOf(e) ?? "") ? (((e as ApiError).data as { draft?: DraftResponse }).draft ?? undefined) : undefined;

const watchLine = (f: () => void) => {
  window.addEventListener("online", f);
  window.addEventListener("offline", f);
  return () => {
    window.removeEventListener("online", f);
    window.removeEventListener("offline", f);
  };
};

type Activity = "idle" | "thinking" | "submitting" | "photoLooking";
type View = "home" | "chat" | "track" | "list" | "safe";

/** With `anonymous`, there is no account: the private code in lib/private.ts opens the one complaint that belongs to it. */
export function ChatApp({ userName, account, anonymous, onLeave }: { userName: string; account: string; anonymous?: boolean; onLeave?: () => void }) {
  const lang = useLang();
  const router = useRouter();
  useEffect(() => {
    if (!anonymous) setPrivate(null); // back in the account: the code is forgotten
  }, [anonymous]);
  const [view, setView] = useState<View>(anonymous ? "chat" : "home");
  const [choice, setChoice] = useState<"NORMAL" | "CONFIDENTIAL">("NORMAL"); // for the next new complaint
  const [guarded, setGuarded] = useState(false); // the open draft is protected
  const secret = anonymous || guarded || (choice === "CONFIDENTIAL" && view === "home");
  const online = useSyncExternalStore(watchLine, () => navigator.onLine, () => true);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [activity, setActivity] = useState<Activity>("idle");
  const [pending, setPending] = useState<Pending>(null);
  const [tracked, setTracked] = useState<TrackResponse | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [mine, setMine] = useState<MyComplaint[] | null>(null);
  const [followed, setFollowed] = useState<FollowedProblem[]>([]);
  const queue = useRef<NextDraft[]>([]); // the other complaints from the same message, not finished yet
  const [mineFailed, setMineFailed] = useState(false);
  const [waiting, setWaiting] = useState<OutboxItem[]>([]);
  const [drafts, setDrafts] = useState<SavedDraft[]>([]);
  const [queueNote, setQueueNote] = useState<string | null>(null); // why the waiting items are still waiting
  const [removing, setRemoving] = useState<string | null>(null);
  const flushing = useRef(false);
  const nextId = useRef(1);
  const misses = useRef(0); // unclear messages before there is a draft: the next reply explains more
  const retry = useRef<{ text: string; draftId: string; key: string } | null>(null); // an answer whose reply was lost keeps its key
  const degradedShown = useRef(false);
  const [places, setPlaces] = useState<{ name: string; taluka: string | null }[]>([]);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const spoken = useRef<{ traceId?: string } | null>(null); // the text in the box came from speech
  const [serverVoice, setServerVoice] = useState(false);
  const [sees, setSees] = useState<boolean | null>(null); // can the server understand photos? null: not known yet
  const photo = useRef<{ reading?: string } | null>(null); // the next new complaint belongs to the chosen photos
  useEffect(() => {
    api.health().then((h) => { setServerVoice(h.voice); setSees(Boolean(h.photo_understanding)); }).catch(() => {});
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [msgs, activity, view]);

  const loadMine = useCallback(() => {
    if (anonymous) return;
    setMineFailed(false);
    api.myComplaints(lang).then(setMine).catch(() => setMineFailed(true));
    api.following(lang).then(setFollowed).catch(() => {});
  }, [lang, anonymous]);
  // While a journey is open it follows the server, so the bus moves when the status really changes.
  const openId = view === "track" ? tracked?.id : undefined;
  const listed = view === "track" || view === "list";
  const follow = useCallback(async () => {
    if (!listed) return;
    // quietly: a failed check keeps what is shown
    await Promise.all([anonymous ? null : api.myComplaints(lang).then((r) => { setMine(r); setMineFailed(false); }).catch(() => {}),
      anonymous ? null : api.following(lang).then(setFollowed).catch(() => {}),
      openId ? api.track(openId, lang).then((d) => setTracked((x) => (x?.id === d.id ? d : x))).catch(() => {}) : null]);
  }, [listed, openId, lang, anonymous]);
  useLive(anonymous ? "private" : "citizen", follow, ["grievances", "messages", "tasks", "photos"]);
  const hasFollowed = view === "list" && followed.length > 0;
  useEffect(() => { // somebody else's complaint sends this account no events, so its progress is asked for
    if (!hasFollowed) return;
    const timer = setInterval(() => void api.following(lang).then(setFollowed).catch(() => {}), 15000);
    return () => clearInterval(timer);
  }, [hasFollowed, lang]);
  const focusInput = () => setTimeout(() => inputRef.current?.focus(), 60);
  const voice = useVoice({
    lang,
    serverVoice,
    onTranscript: (text, traceId) => {
      // Never file straight from speech: the citizen reads, corrects and sends the words.
      type(text);
      spoken.current = { traceId };
      if (view === "home") setPending(null); // the start page always begins a new complaint
      setView("chat");
      say(t("checkWords", lang), "info");
      focusInput();
    },
  });

  const type = (text: string) => {
    setInput(text);
    if (!anonymous) saveTyping(account, secret || looksPersonal(text) ? "" : text); // private words are never kept on the phone
  };
  const listen = () => {
    if (!secret) return voice.start();
    setView("chat");
    say(p("noVoice", lang), "info");
  };
  const loadDrafts = useCallback(() => {
    if (anonymous) return;
    api.drafts().then((r) => setDrafts(r.filter((d) => !readOutbox(account).some((o) => o.key === d.id)))).catch(() => {});
  }, [account, anonymous]);
  useEffect(() => {
    if (anonymous) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- localStorage is only readable after hydration
    setInput(readTyping(account));
    setWaiting(readOutbox(account));
    loadDrafts();
    void loadHeld(account).then(() => sendHeld()); // photos of a registered complaint that did not get through
  }, [account, loadDrafts, anonymous]);

  const push = (...items: NewMsg[]) =>
    setMsgs((m) => [...m, ...items.map((x) => ({ ...x, id: nextId.current++ }) as Msg)]);
  const say = (text: string, tone?: "error" | "info") => push({ from: "bot", kind: "text", text, tone });

  /** Every kind of failure says what it is. Only a real connection problem is called one. */
  function errorText(e: unknown, missing: "notFound" | "draftGone" = "notFound"): string {
    if (!(e instanceof ApiError)) {
      console.error("PRATISAAD: error in the page", e);
      return t("appError", lang);
    }
    if (codeOf(e) === "OUTSIDE_JURISDICTION") return t("outsideArea", lang);
    console.warn(`PRATISAAD: request failed (${e.failure}, status ${e.status})`);
    switch (e.failure) {
      case "offline": return t("offlineError", lang);
      case "unreachable": case "unavailable": return t("networkError", lang);
      case "timeout": return t("timeoutError", lang);
      case "rate_limited": return t("rateError", lang);
      case "signed_out": return t("signInError", lang);
      case "not_found": return t(missing, lang);
      case "server_error": return t("serverError", lang);
      case "bad_reply": return t("replyError", lang);
      default: return t("invalidError", lang);
    }
  }
  /** The request did not get through and is kept on this device. */
  const savedText = (e: ApiError) => t(e.failure === "offline" ? "savedOffline" : "savedServer", lang);

  /** Show the assistant's reply. The ticket appears only when the server says the complaint is complete. */
  function showDraft(data: DraftResponse, channel: "web" | "voice") {
    setView(data.safe_mode && !data.issues ? "safe" : "chat"); // several concerns: first ask what to do with each of them
    if (data.lang && data.lang !== lang) saveLang(data.lang); // "speak in Hindi": the whole app follows
    if (data.degraded && !degradedShown.current) say(t("degraded", lang), "info");
    degradedShown.current = data.degraded;
    if (data.emergency && !msgs.some((m) => m.kind === "emergency")) push({ from: "bot", kind: "emergency" });
    const covered = Boolean(data.privacy && data.privacy.mode !== "NORMAL");
    if (data.draft_id && (covered || anonymous || data.draft?.sensitive_hint)) keepOffDevice(data.draft_id);
    if (data.action && pending) forgetDraft(pending.draftId);
    if (data.draft_id && !covered) for (const n of data.queue ?? []) if (!n.private && !n.code) adopt(data.draft_id, n.draft_id, true); // one picture, two ordinary complaints
    setGuarded(covered || Boolean(data.issues?.issues.some((i) => i.sensitive))); // quick exit is there from the first question on
    if (data.queue?.length) queue.current = data.queue;
    if (covered && !guarded && !anonymous) say(p("protectedNow", lang), "info");
    if (covered && !anonymous) saveTyping(account, "");
    const notes = [...data.notes];
    const ready = data.ready_to_submit && !data.action && data.draft_id && data.draft ? (data as Ready) : null;
    const question = data.follow_up_question ?? (data.choices.length && !ready ? notes.pop() : undefined);
    notes.forEach((n) => say(n));
    misses.current = data.draft_id ? 0 : misses.current + 1;
    if (data.action || !data.draft_id) {
      setPending(null);
      loadDrafts();
    } else setPending({ draftId: data.draft_id, channel, asking: data.asking, ready: Boolean(ready) });
    if (data.asking === "location" && !places.length) api.places().then((p) => setPlaces(p.localities)).catch(() => {});
    if (data.outside?.services.length) push({ from: "bot", kind: "services", services: data.outside.services });
    if (question) push({ from: "bot", kind: "ask", text: question, choices: data.choices });
    if (!ready) return;
    if (data.hint) say(data.hint, "info");
    if (data.safe_mode) push({ from: "bot", kind: "safe" }, { from: "bot", kind: "draft", data: ready, channel });
    else if (data.known_issue) push({ from: "bot", kind: "known", known: data.known_issue, data: ready, channel });
    else push({ from: "bot", kind: "draft", data: ready, channel });
  }

  async function track(id: string) {
    setActivity("thinking");
    setNotice(null);
    try {
      setTracked(await api.track(id, lang));
      setView("track");
      loadMine();
    } catch (e) {
      say(errorText(e), "error");
      setView("chat");
    } finally {
      setActivity("idle");
    }
  }

  /** Send what is waiting, oldest first. Each item keeps its key, so a repeated request cannot create a second case. */
  async function flush(byHand = false) {
    if (flushing.current || activity !== "idle" || !readOutbox(account).length) return;
    if (byHand) readOutbox(account).forEach((x) => x.stuck && markOutbox(account, x.key, undefined));
    setQueueNote(null);
    flushing.current = true;
    try {
      for (const item of readOutbox(account)) {
        if (item.stuck) continue; // the server already refused it: only the citizen can try again or remove it
        try {
          if (item.kind === "text") {
            if (pending && !pending.ready) { // finish the open question first
              if (byHand) setQueueNote(t("afterThis", lang));
              break;
            }
            const d = await api.draft(item.text, item.lang, item.key, item.traceId);
            if (d.draft_id) adopt(`outbox:${item.key}`, d.draft_id);
            setWaiting(dropOutbox(account, item.key));
            showDraft(d, item.channel); // the citizen still confirms before anything is registered
            break; // one conversation at a time; the next one is sent after this
          }
          const res = await api.submit(item.key, item.draft, item.contact, item.channel, countTry(account, item.key), item.different, item.spot);
          void sendHeld(item.key, res.grievance.id);
          setWaiting(dropOutbox(account, item.key));
          setView("chat");
          push({ from: "bot", kind: "registered", res });
          if (res.safe_mode) push({ from: "bot", kind: "safe" });
        } catch (e) {
          const id = alreadyFiled(e);
          const more = needsMore(e);
          if (more) { // written before the server could check it: one more question
            setWaiting(dropOutbox(account, item.key));
            showDraft(more, item.channel);
            break;
          }
          if (id) {
            void sendHeld(item.key, id);
            setWaiting(dropOutbox(account, item.key));
            void track(id);
          } else if (e instanceof ApiError && e.status === 404 && item.kind === "submit") {
            // the saved draft is older than the server keeps it: start again from the citizen's own words
            dropOutbox(account, item.key);
            setWaiting(putOutbox(account, { kind: "text", key: newKey(), text: item.draft.description_original, lang, channel: item.channel }));
          } else {
            setWaiting(readOutbox(account));
            setQueueNote(errorText(e)); // kept in the list; never thrown away
            if (canRetry(e) || (e instanceof ApiError && e.failure === "signed_out")) break;
            setWaiting(markOutbox(account, item.key, e instanceof ApiError ? e.failure : "app")); // the same request would fail again
          }
        }
      }
    } finally {
      flushing.current = false;
    }
  }
  const flushRef = useRef(flush);
  useEffect(() => {
    flushRef.current = flush;
  });
  const hasWaiting = waiting.some((x) => !x.stuck);
  useEffect(() => {
    if (!hasWaiting) return;
    const go = () => void flushRef.current();
    window.addEventListener("online", go);
    const timer = setInterval(go, 15000); // "online" is not reported by every phone
    const first = setTimeout(go, 1500);
    return () => {
      window.removeEventListener("online", go);
      clearInterval(timer);
      clearTimeout(first);
    };
  }, [hasWaiting]);

  async function resume(id: string) {
    setActivity("thinking");
    try {
      const d = await api.resumeDraft(id);
      setDrafts((x) => x.filter((r) => r.id !== id));
      if (d.draft?.description_original) push({ from: "bot", kind: "text", text: d.draft.description_original, tone: "info" });
      showDraft(d, "web");
    } catch (e) {
      const filed = alreadyFiled(e);
      if (filed) await track(filed);
      else {
        say(errorText(e, "draftGone"), "error");
        setView("chat");
      }
    } finally {
      setActivity("idle");
    }
  }

  async function handle(text: string, shown = text, family?: Shortcut) {
    const clean = text.trim();
    if (!clean || activity !== "idle") return;
    const opts = { voice: Boolean(spoken.current), traceId: spoken.current?.traceId };
    spoken.current = null;
    setView("chat");
    // The start page begins a new complaint. A picture answers the open question "what is wrong?", in any other case it begins a new one too.
    const open = family ? (pending?.asking === "problem" ? pending : null) : view === "home" ? null : pending;
    const tail = msgs.at(-1);
    const chosen = !open && !family && tail?.kind === "pick" && tail.family !== "safety" ? tail.family : null; // a picture chosen while the server was away
    const words = chosen && !COMMON[chosen].some((x) => x[lang] === clean) ? `${FAMILY[chosen].name[lang]}: ${clean}` : clean;
    if (!open) {
      setPending(null);
      setGuarded(false);
    }
    if (view === "home" || family) dropPhotos(); // this complaint was not started with the photo
    const keepOff = anonymous || looksPersonal(words) || (open ? guarded : choice === "CONFIDENTIAL");
    push({ from: "me", kind: "text", text: shown.trim(), voice: opts.voice });
    type("");
    const channel = opts.voice ? "voice" : "web";

    const id = clean.match(GRV_PATTERN);
    if (id) return track(id[0].toUpperCase());

    setActivity("thinking");
    const again = open && retry.current?.draftId === open.draftId && retry.current.text === words;
    const key = again ? retry.current!.key : newKey();
    retry.current = open ? { text: words, draftId: open.draftId, key } : null;
    let unsent: string | null = family ? null : clean; // goes back into the box when the server did not take it
    try {
      const d = open ? await api.answer(open.draftId, words, lang, key) : await api.draft(words, lang, key, opts.traceId, misses.current, choice === "CONFIDENTIAL" ? choice : undefined, photo.current?.reading ? { id: photo.current.reading } : undefined);
      retry.current = null;
      unsent = null;
      if (!open) takePhotos(d);
      showDraft(d, open?.channel ?? channel);
      if (d.resend) { // a separate problem gets its own complaint
        unsent = d.resend;
        const next = await api.draft(d.resend, d.lang, newKey(), undefined, 0, choice === "CONFIDENTIAL" ? choice : undefined);
        unsent = null;
        showDraft(next, channel);
      }
    } catch (e) {
      if (family && canRetry(e)) { // a lone word is not worth keeping: offer whole sentences, which are
        say(errorText(e), "error");
        push({ from: "bot", kind: "pick", family });
      } else if (canRetry(e) && keepOff) {
        if (unsent) setInput(unsent);
        focusInput();
        say(p("notKept", lang), "error");
      } else if (canRetry(e) && !open) {
        setWaiting(putOutbox(account, { kind: "text", key, text: words, lang, traceId: opts.traceId, channel }));
        adopt(START, `outbox:${key}`);
        photo.current = null;
        say(savedText(e), "info");
      } else {
        if (codeOf(e) === "photo_expired" && photo.current) photo.current = {}; // the photo stays, only its analysis is gone
        if (open && e instanceof ApiError && e.failure === "not_found") setPending(null);
        if (unsent) {
          type(unsent);
          focusInput();
        }
        say(errorText(e, "draftGone"), "error");
      }
    } finally {
      setActivity("idle");
    }
  }

  // ---- a complaint that starts with a photo
  function dropPhotos() {
    photo.current = null;
    forgetDraft(START);
  }
  /** The first message made a draft: the chosen photos belong to it now. */
  function takePhotos(d: DraftResponse) {
    if (!d.draft_id || !photo.current) return;
    if (anonymous || (d.privacy && d.privacy.mode !== "NORMAL")) keepOffDevice(d.draft_id);
    adopt(START, d.draft_id);
    photo.current = null;
  }
  function openCamera() {
    if (activity !== "idle") return;
    setView("chat");
    if (secret) return say(t("photoPrivate", lang), "info");
    if (view === "home" || !photo.current) {
      dropPhotos();
      setPending(null);
      setGuarded(false);
    }
    photo.current = {};
    push({ from: "bot", kind: "camera" });
  }
  function describePhoto() {
    say(t("photoTell", lang));
    focusInput();
  }
  async function lookAtPhotos() {
    const blobs = heldFor(START).map((h) => h.blob);
    if (!blobs.length || activity !== "idle") return;
    push({ from: "me", kind: "photos", blobs });
    setActivity("photoLooking");
    try {
      const r = await api.readPhotos(blobs, lang);
      photo.current = { reading: r.reading_id ?? undefined };
      if (r.emergency) push({ from: "bot", kind: "emergency" });
      r.notes.forEach((n) => say(n));
      push({ from: "bot", kind: "seen", text: r.next_question, choices: r.choices, reading: r });
    } catch (e) {
      say(errorText(e), "error");
      push({ from: "bot", kind: "camera" }); // the photos are still there
    } finally {
      setActivity("idle");
    }
  }
  async function answerPhoto(c: Choice, r: PhotoReading) {
    if (activity !== "idle") return;
    push({ from: "me", kind: "text", text: c.label });
    if (c.value === "stop") return hide();
    if (c.value === "no" || c.value === "describe") return describePhoto();
    if (c.value === "another") {
      dropPhotos();
      photo.current = {};
      return push({ from: "bot", kind: "camera" });
    }
    if (c.value === "private" && r.private_tank) return push({ from: "bot", kind: "seen", text: r.private_tank.question, choices: r.private_tank.choices, reading: r });
    setActivity("thinking");
    try {
      const d = await api.draft(null, lang, `${r.reading_id}-${c.value.replace(/\W|_/g, "")}`, undefined, 0, undefined, { id: r.reading_id!, answer: c.value });
      takePhotos(d);
      showDraft(d, "web");
    } catch (e) {
      say(errorText(e), "error");
      if (codeOf(e) === "photo_expired") photo.current = {};
      if (canRetry(e)) push({ from: "bot", kind: "seen", text: r.next_question, choices: r.choices, reading: r });
      else describePhoto();
    } finally {
      setActivity("idle");
    }
  }

  async function submit(data: Ready, draft: IntakeDraft, contact: string, channel: "web" | "voice", different = false) {
    setActivity("submitting");
    const spot = spotFor(data.draft_id, draft.taluka);
    try {
      const res = await api.submit(data.draft_id, draft, contact || null, channel, 1, different, spot);
      void sendHeld(data.draft_id, res.grievance.id);
      setPending(null);
      setMsgs((x) => x.map((m) => (m.kind === "draft" && m.data === data ? { ...m, filed: true } : m)));
      push({ from: "bot", kind: "registered", res });
      if (res.safe_mode && !data.safe_mode) push({ from: "bot", kind: "safe" });
      offerNext();
    } catch (e) {
      const before = alreadyFiled(e);
      if (before) {
        void sendHeld(data.draft_id, before);
        return void track(before);
      } // an earlier try did arrive
      if (canRetry(e) && (secret || draft.sensitive_hint || looksPersonal(draft.description_original))) {
        say(p("notKept", lang), "error");
        throw e; // the card stays, so it can be sent again
      }
      if (canRetry(e)) {
        setPending(null);
        setMsgs((x) => x.map((m) => (m.kind === "draft" && m.data === data ? { ...m, filed: true } : m)));
        setWaiting(putOutbox(account, { kind: "submit", key: data.draft_id, tries: 1, draft, contact: contact || null, channel, different, spot }));
        say(savedText(e), "info");
        offerNext();
        return; // the card is done; the outbox takes over
      }
      const more = needsMore(e);
      if (more) {
        showDraft(more, channel);
        throw e;
      }
      say(errorText(e, "draftGone"), "error");
      throw e;
    } finally {
      setActivity("idle");
    }
  }

  /** One message can hold several complaints. They are finished one after the other; each is confirmed on its own. */
  function offerNext() {
    const next = queue.current.shift();
    if (next) push({ from: "bot", kind: "next", next });
  }
  async function openNext(next: NextDraft) {
    if (next.code) setPrivate({ code: next.code, fresh: false, draftId: next.draft_id }); // from here on this page belongs to the other report
    await resume(next.draft_id);
  }
  async function addInfo(data: Ready): Promise<boolean> {
    setActivity("submitting");
    try {
      await api.support(data.draft_id);
      setPending(null);
      say(t("infoAdded", lang));
      loadDrafts();
      offerNext();
      return true;
    } catch (e) {
      say(codeOf(e) === "no_match" ? t("noMatchNow", lang) : errorText(e, "draftGone"), "error");
      return false;
    } finally {
      setActivity("idle");
    }
  }

  /** A picture says what the complaint is about; the server remembers it and asks what is wrong. */
  function pick(family: Shortcut) {
    const name = FAMILY[family].name[lang];
    if (family !== "safety") return void handle(name, name, family);
    setView("chat"); // "safety" is not one subject: whole sentences lead straight to the protected route
    const tail = msgs.at(-1);
    if (tail?.kind === "pick" && tail.family === family) return focusInput();
    setPending(null);
    push({ from: "me", kind: "text", text: name }, { from: "bot", kind: "pick", family });
  }
  /** The unfinished complaint stays on the start page; this conversation begins again. */
  function startOver() {
    dropPhotos();
    setPending(null);
    misses.current = 0;
    say(t("startOverDone", lang));
    loadDrafts();
    focusInput();
  }
  /** The same draft without the account: it moves behind a private code and this account keeps no trace of it. */
  async function goAnonymous() {
    if (!pending || activity !== "idle") return;
    setActivity("thinking");
    try {
      const d = await api.makeAnonymous(pending.draftId);
      if (d.draft_id) await makeNameless(pending.draftId, d.draft_id);
      saveTyping(account, "");
      setPrivate({ code: d.code, fresh: true, draftId: d.draft_id ?? undefined });
      router.push("/private");
    } catch (e) {
      setView("chat");
      say(errorText(e, "draftGone"), "error");
      setActivity("idle");
    }
  }
  async function goConfidential() {
    if (!pending) return;
    try {
      await api.setPrivacy(pending.draftId, "CONFIDENTIAL");
      keepOffDevice(pending.draftId);
      setGuarded(true);
      saveTyping(account, "");
      say(p("protectedNow", lang), "info");
    } catch (e) {
      say(errorText(e, "draftGone"), "error");
    }
  }
  /** Leaves nothing about the conversation on the screen. The saved draft stays on the server, listed without its words. */
  function hide() {
    dropPhotos();
    if (anonymous) return onLeave?.();
    setGuarded(false);
    setMsgs([]);
    setPending(null);
    type("");
    setView("home");
    loadDrafts();
  }
  const goHome = () => {
    if (anonymous) return onLeave?.();
    setView("home");
    loadDrafts();
  };
  const goList = () => {
    if (anonymous) return onLeave?.();
    setView("list");
    loadMine();
  };

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    if (anonymous) {
      const draftId = getPrivate()?.draftId;
      // eslint-disable-next-line react-hooks/set-state-in-effect -- the code is only known in the browser
      if (draftId) return void resume(draftId);
      api.privateCase().then((r) => (r.id ? track(r.id) : say(p("whatHappened", lang)))).catch((e) => say(errorText(e), "error"));
      return;
    }
    const q = new URLSearchParams(window.location.search);
    const about = q.get("about") as Shortcut | null;
    if (q.get("open") === "list") goList();
    else if (about && about in COMMON) pick(about);
    if (q.size) window.history.replaceState(null, "", window.location.pathname);
  });

  // Only the newest ticket or question counts. An older version of the ticket disappears, so it cannot be sent by mistake.
  const current = msgs.findLast((m) => m.kind === "draft" || m.kind === "known" || m.kind === "ask" || m.kind === "next" || m.kind === "camera" || m.kind === "seen");
  const visible = msgs.filter((m) => m.kind !== "draft" || m.filed || m === current);
  const last = visible.at(-1);
  const deciding = current?.kind === "draft" && !current.filed && Boolean(pending);
  const words = input.trim().toLowerCase();
  const found = pending?.asking === "location" && words.length > 1 ? places.filter((p) => p.name.toLowerCase().startsWith(words)).slice(0, 4) : [];
  const chip = "min-h-12 rounded-full border-2 border-brand-ink bg-white px-4 font-bold hover:bg-mist disabled:opacity-60";
  const way = "flex min-h-20 w-full flex-col items-center justify-center gap-1 rounded-2xl px-1 text-center font-bold leading-tight ring-ink hover:ring-2 active:scale-95 disabled:opacity-60";
  const outbox = waiting.length > 0 && (
    <div className="mb-2 flex flex-wrap items-center gap-2 rounded-2xl bg-saffron-100 px-4 py-2" data-testid="outbox">
      <Icon name="clock" /> <span className="font-bold">{t("waiting", lang)}: {waiting.length}</span>
      <button type="button" className="ml-auto min-h-12 rounded-full bg-white px-4 font-bold" onClick={() => void flush(true)}>{t("retryNow", lang)}</button>
      {queueNote && <p role="status" className="basis-full text-sm">{queueNote}</p>}
      <ul className="max-h-36 basis-full divide-y divide-ink/15 overflow-y-auto">
        {waiting.map((x) => (
          <li key={x.key} className="flex items-center gap-2 text-sm">
            <span className="min-w-0 flex-1 truncate">{x.kind === "text" ? x.text : x.draft.sensitive_hint ? t("privateDraft", lang) : x.draft.description_original}</span>
            {!!x.tries && <span className="shrink-0 text-muted">{t("triedTimes", lang)}: {x.tries}</span>}
            <button type="button" className="min-h-12 shrink-0 px-2 font-bold underline underline-offset-4" onBlur={() => setRemoving(null)}
              onClick={() => { if (removing === x.key) { setRemoving(null); setWaiting(dropOutbox(account, x.key)); } else setRemoving(x.key); }}>{t(removing === x.key ? "removeSure" : "remove", lang)}</button>
          </li>
        ))}
      </ul>
    </div>
  );
  const composer = (mic: boolean) => (
    <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); void handle(input); }}>
      {mic && (
        <button type="button" aria-label={t("micStart", lang)} disabled={activity !== "idle"} onClick={listen}
          className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-sun hover:bg-ticket disabled:opacity-50 lg:hidden"><Icon name="mic" className="h-7 w-7" strokeWidth={2.2} /></button>
      )}
      {mic && !pending && (
        <button type="button" aria-label={t("wayPhoto", lang)} disabled={activity !== "idle"} onClick={openCamera}
          className="grid h-14 w-14 shrink-0 place-items-center rounded-full border-2 border-brand-ink bg-white hover:bg-mist disabled:opacity-50"><Icon name="camera" className="h-7 w-7" strokeWidth={2.2} /></button>
      )}
      <label className="sr-only" htmlFor="composer">{t("placeholder", lang)}</label>
      <textarea id="composer" ref={inputRef} rows={1} value={input} placeholder={t(mic && deciding ? "changeHere" : "placeholder", lang)}
        onChange={(e) => {
          type(e.target.value);
          if (!e.target.value) spoken.current = null;
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            void handle(input);
          }
        }}
        className="field-sizing-content max-h-40 min-h-14 flex-1 resize-none rounded-[1.75rem] border-2 border-brand-ink bg-white px-5 py-3 outline-none placeholder:text-muted focus:ring-4 focus:ring-brand-200" />
      <button type="submit" aria-label={t("send", lang)} disabled={!input.trim() || activity !== "idle"}
        className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-brand-ink text-white hover:bg-brand-900 disabled:opacity-60"><Icon name="send" className="h-7 w-7" strokeWidth={2.4} /></button>
    </form>
  );
  const bus = (className: string) => (
    <button type="button" aria-label={t("micStart", lang)} disabled={activity !== "idle"} onClick={listen}
      className={`rounded-3xl transition active:scale-[0.98] disabled:opacity-60 ${className}`}>
      <PratisaadBus board={t("board", lang)} label={t("speak", lang)} className="bus-arrive h-full w-full"><BusMic /></PratisaadBus>
    </button>
  );
  const signOut = () => setSession("citizen", null);

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-mist">
      {/* Large screens: navigation, voice and pictures stay at hand */}
      <aside className="hidden w-72 shrink-0 flex-col gap-4 overflow-y-auto border-r border-line bg-white p-4 lg:flex">
        <Link href="/" aria-label="PRATISAAD home"><Wordmark sub={t("appTagline", lang)} /></Link>
        <nav aria-label="PRATISAAD" className="space-y-1">
          <SideLink icon="home" on={view === "home"} onClick={goHome}>{anonymous ? p("back", lang) : t("quickFile", lang)}</SideLink>
          {msgs.length > 0 && <SideLink icon="message" on={view === "chat" || view === "safe"} onClick={() => setView("chat")}>{t("currentTalk", lang)}</SideLink>}
          {!anonymous && <SideLink icon="list" on={view === "list" || view === "track"} onClick={goList}>{t("myComplaints", lang)}</SideLink>}
        </nav>
        {view === "chat" && !secret && (
          <>
            {bus("mx-auto w-36")}
            <CategoryGrid lang={lang} onPick={pick} small />
          </>
        )}
        <div className="mt-auto space-y-3 border-t border-line pt-4">
          <LangSwitch wide />
          {!anonymous && <div className="flex items-center gap-2">
            <Icon name="user" className="h-5 w-5 shrink-0" /><span className="min-w-0 flex-1 truncate font-semibold">{userName}</span>
            <button type="button" onClick={signOut} className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 text-sm font-bold hover:bg-mist"><Icon name="logout" className="h-4 w-4" /> {t("signOut", lang)}</button>
          </div>}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {view === "home" && (
          <main className="flex flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
            <section className="relative flex min-h-[22rem] flex-1 max-[359px]:min-h-[24rem] flex-col overflow-hidden bg-brand-700 lg:flex-[1.15]">
              <RoadScene />
              <div className="relative flex items-center justify-between gap-2 px-3 pt-[max(0.75rem,env(safe-area-inset-top))] min-[380px]:px-4 lg:hidden">
                <Link href="/" aria-label="PRATISAAD home" className="flex min-h-11 items-center text-xl font-extrabold min-[380px]:text-2xl">प्रतिसाद</Link>
                <LangSwitch />
              </div>
              <h1 className="relative px-4 pt-3 text-center text-[1.45rem] font-extrabold leading-snug lg:pt-12 lg:text-4xl">{t("homeTitle", lang)}</h1>
              <div className="relative mt-2 flex min-h-0 flex-1 items-end justify-center pb-2 lg:pb-8">{bus("h-full max-h-[24rem] min-h-[12rem] aspect-[300/352] lg:max-h-[33rem]")}</div>
            </section>
            <section className="shrink-0 bg-white px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 lg:flex lg:flex-1 lg:shrink lg:flex-col lg:justify-center lg:overflow-y-auto lg:px-10">
              <div className="mx-auto w-full max-w-xl lg:my-auto lg:py-8">
                {outbox}
                <h2 className="mb-2 font-bold lg:text-2xl">{t("threeWays", lang)}</h2>
                <ul data-testid="three-ways" className="mb-3 grid grid-cols-3 gap-2 sm:gap-3">
                  <li><button type="button" disabled={activity !== "idle"} onClick={listen} className={`${way} bg-mist`}><Icon name="mic" className="h-8 w-8" strokeWidth={2.2} />{t("waySpeak", lang)}</button></li>
                  <li><button type="button" disabled={activity !== "idle"} onClick={() => focusInput()} className={`${way} bg-mist`}><Icon name="edit" className="h-8 w-8" strokeWidth={2.2} />{t("wayWrite", lang)}</button></li>
                  <li><button type="button" disabled={activity !== "idle"} onClick={openCamera} className={`${way} bg-sun`}><Icon name="camera" className="h-8 w-8" strokeWidth={2.2} />{t("wayPhoto", lang)}</button></li>
                </ul>
                <PrivacyChoice lang={lang} value={choice} onChange={setChoice} />
                <h2 className="mb-2 font-bold lg:mb-4 lg:text-2xl">{t("orPick", lang)}</h2>
                <CategoryGrid lang={lang} onPick={pick} />
                <p className="mb-1.5 mt-3 text-sm lg:mt-6 lg:text-base">{t("otherHint", lang)}</p>
                {composer(false)}
                <div className="mt-1.5 flex items-center justify-between lg:hidden">
                  <button type="button" onClick={goList} className="min-h-12 font-bold text-brand-ink underline underline-offset-4">{t("whereMine", lang)}</button>
                  <button type="button" onClick={signOut} className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold"><Icon name="logout" className="h-4 w-4" /> {t("signOut", lang)}</button>
                </div>
                {drafts.length > 0 && (
                  <section className="mt-3 rounded-2xl bg-mist p-4 lg:mt-6">
                    <h2 className="font-extrabold">{t("unfinished", lang)}</h2>
                    <p className="text-sm">{t("unfinishedNote", lang)}</p>
                    <ul className="mt-2 divide-y divide-line">
                      {drafts.slice(0, 5).map((d) => (
                        <li key={d.id} className="flex flex-wrap items-center gap-2 py-2">
                          <span className="min-w-0 flex-1 basis-40 truncate">{d.urgent || d.private ? t("privateDraft", lang) : d.text}{d.reminder && <b className="block text-sm text-danger-700">{t("draftReminder", lang)}</b>}</span>
                          <button type="button" disabled={activity !== "idle"} onClick={() => void resume(d.id)} className={pill.forest}>{t("resume", lang)}</button>
                          <button type="button" onClick={() => { void api.deleteDraft(d.id).then(() => { forgetDraft(d.id); loadDrafts(); }).catch((e) => { say(errorText(e), "error"); setView("chat"); }); }}
                            className={pill.outline}>{t("remove", lang)}</button>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </div>
            </section>
          </main>
        )}

        {(secret || view === "safe" || Boolean(tracked?.privacy?.protected && view === "track")) && <QuickExit lang={lang} onExit={() => quickExit(!anonymous)} />}

        {view === "chat" && (
          <>
            <TopBar lang={lang} onBack={goHome} />
            <main className="flex-1 overflow-y-auto">
              <div className="mx-auto flex min-h-full max-w-2xl flex-col gap-3 px-4 pt-4" aria-live="polite" aria-relevant="additions">
                {visible.map((m) => <div key={m.id}>{renderMsg(m, m === last)}</div>)}
                {activity !== "idle" && <p role="status" className="flex items-center gap-2 font-semibold text-muted"><span className="wave-idle h-4 w-1.5 rounded bg-bus" /> {t(activity, lang)}</p>}
                <div ref={endRef} className="h-3 shrink-0" />
              </div>
            </main>
            <footer className="border-t border-line bg-white px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
              <div className="mx-auto max-w-2xl">
                {outbox}
                {found.length > 0 && (
                  <ul aria-label={t("pickPlace", lang)} className="mb-2 flex flex-wrap gap-2">
                    {found.map((p) => <li key={p.name}><button type="button" disabled={activity !== "idle"} className={chip} onClick={() => void handle([p.name, p.taluka].filter(Boolean).join(", "))}>{[p.name, p.taluka].filter(Boolean).join(", ")}</button></li>)}
                  </ul>
                )}
                {((pending && !secret) || !online) && (
                  <p role={online ? undefined : "status"} data-testid="save-state" className="mb-1.5 flex items-center gap-1.5 text-sm font-semibold text-muted">
                    <Icon name={online ? "check" : "clock"} className="h-4 w-4 shrink-0" /> {[pending && !secret && t("draftSaved", lang), !online && t("noConnection", lang)].filter(Boolean).join(" ")}
                  </p>
                )}
                {composer(!secret)}
                {pending && (
                  <div className="-mb-1 mt-1 flex flex-wrap justify-between gap-x-4">
                    <button type="button" disabled={activity !== "idle"} onClick={startOver} className="min-h-11 text-sm font-bold text-brand-ink underline underline-offset-4 disabled:opacity-60">{t("startOver", lang)}</button>
                    <button type="button" disabled={activity !== "idle"} onClick={() => void handle(t("cancelDraft", lang))} className="min-h-11 text-sm font-bold text-brand-ink underline underline-offset-4 disabled:opacity-60">{t("cancelDraft", lang)}</button>
                    {!anonymous && !guarded && <button type="button" disabled={activity !== "idle"} onClick={() => void goConfidential()} className="min-h-11 text-sm font-bold text-brand-ink underline underline-offset-4 disabled:opacity-60">{p("makeConfidential", lang)}</button>}
                    {!anonymous && <button type="button" disabled={activity !== "idle"} onClick={() => void goAnonymous()} className="min-h-11 text-sm font-bold text-brand-ink underline underline-offset-4 disabled:opacity-60">{p("makeAnonymous", lang)}</button>}
                  </div>
                )}
              </div>
            </footer>
          </>
        )}

        {view === "safe" && <SafeMode lang={lang} anonymous={anonymous} onAnonymous={!anonymous && pending ? () => void goAnonymous() : undefined} onContinue={() => setView("chat")} onHide={hide} />}

        {view === "list" && (
          <>
            <TopBar lang={lang} onBack={goHome} />
            <MyComplaints lang={lang} rows={mine} followed={followed} failed={mineFailed} onPick={(id) => void track(id)} onRetry={loadMine} />
          </>
        )}

        {view === "track" && tracked && (
          <ComplaintJourney key={tracked.id} data={tracked} anonymous={anonymous} info={mine?.find((x) => x.id === tracked.id)} notice={notice} lang={lang} onBack={goList}
            onConfirm={async () => {
              await api.confirm(tracked.id);
              await track(tracked.id);
              setNotice(t("thanksConfirm", lang));
            }}
            onDispute={async (reason) => {
              await api.dispute(tracked.id, reason);
              await track(tracked.id);
            }} />
        )}
      </div>
      {voice.state !== "idle" && <VoiceScreen voice={voice} lang={lang} />}
    </div>
  );

  function renderMsg(m: Msg, isLast: boolean) {
    switch (m.kind) {
      case "text":
        return m.from === "me" ? (
          <p className="animate-rise ml-auto w-fit max-w-[88%] whitespace-pre-wrap break-words rounded-3xl rounded-br-lg bg-brand-ink px-4 py-3 text-lg leading-relaxed text-white">
            {"voice" in m && m.voice && <Icon name="mic" className="mr-1 inline h-5 w-5" />}{m.text}
          </p>
        ) : (
          <p role={m.tone === "error" ? "alert" : undefined} className={`animate-rise w-fit max-w-[88%] break-words rounded-3xl rounded-bl-lg bg-white px-4 py-3 text-lg leading-relaxed ${m.tone === "error" ? "font-semibold text-danger-700" : m.tone === "info" ? "text-muted" : "font-semibold"}`}>{m.text}</p>
        );
      case "pick":
        return (
          <div className="animate-rise space-y-2">
            <p className="w-fit max-w-[88%] rounded-3xl rounded-bl-lg bg-white px-4 py-3 text-lg font-semibold">{t("whatAbout", lang).replace("{name}", FAMILY[m.family].name[lang])}</p>
            {isLast && (
              <ul className="space-y-2">
                {COMMON[m.family].map((x) => (
                  <li key={x.en}><button type="button" disabled={activity !== "idle"} onClick={() => void handle(x[lang])} className={`min-h-14 w-full rounded-2xl px-4 py-2 text-left text-lg font-bold ring-ink hover:ring-2 ${FAMILY[m.family].tile}`}>{x[lang]}</button></li>
                ))}
              </ul>
            )}
            <p className="px-1">{t("ownWords", lang)}</p>
          </div>
        );
      case "ask":
        return (
          <div className="animate-rise space-y-2">
            <p className="w-fit max-w-[88%] break-words rounded-3xl rounded-bl-lg bg-white px-4 py-3 text-lg font-semibold leading-relaxed">{m.text}</p>
            {isLast && m.choices.length > 0 && (
              <ul aria-label={t("pickAnswer", lang)} className="flex flex-wrap gap-2">
                {m.choices.map((c) => <li key={c.value}><button type="button" disabled={activity !== "idle"} className={chip} onClick={() => void handle(c.value, c.label)}>{c.label}</button></li>)}
              </ul>
            )}
            {isLast && pending?.asking === "location" && (
              <PlaceAndPhoto key={pending.draftId} draftId={pending.draftId} account={account} taluka={null} lang={lang} anonymous={anonymous} isPrivate={secret}
                onPlace={(taluka) => void handle(taluka)} onManual={() => { setInput(""); focusInput(); }} />
            )}
          </div>
        );
      case "photos":
        return <ul className="ml-auto flex w-fit max-w-[88%] flex-wrap justify-end gap-2">{m.blobs.map((b, i) => <Thumb key={i} blob={b} lang={lang} />)}</ul>;
      case "camera":
        return m === current ? <PhotoStart lang={lang} account={account} sees={sees} busy={activity !== "idle"} onLook={() => void lookAtPhotos()} onDescribe={describePhoto} /> : null;
      case "seen":
        return (
          <div className="animate-rise space-y-2" data-testid="photo-reading">
            <p className="w-fit max-w-[88%] whitespace-pre-line break-words rounded-3xl rounded-bl-lg bg-white px-4 py-3 text-lg font-semibold leading-relaxed">{m.text}</p>
            {isLast && (
              <ul aria-label={t("pickAnswer", lang)} className="flex flex-wrap gap-2">
                {m.choices.map((c) => <li key={c.value}><button type="button" disabled={activity !== "idle"} className={chip} onClick={() => void answerPhoto(c, m.reading)}>{c.label}</button></li>)}
              </ul>
            )}
          </div>
        );
      case "emergency":
        return <EmergencyCard lang={lang} />;
      case "draft":
        return (
          <div className="space-y-3">
            <p className="w-fit max-w-[88%] rounded-3xl rounded-bl-lg bg-white px-4 py-3 text-lg font-semibold">{t("understood", lang)}</p>
            <DraftCard data={m.data} lang={lang} isPrivate={secret} anonymous={anonymous} account={account} startEditing={m.editing} onSubmit={(d, c) => submit(m.data, d, c, m.channel, m.different)}
              onEdited={(d) => void api.saveDraft(m.data.draft_id, d).then((r) => { if (!r.ready_to_submit) showDraft(r, m.channel); }).catch(() => {})} />
          </div>
        );
      case "safe":
        return <SafeCard lang={lang} />;
      case "known":
        return <KnownIssueCard known={m.known} lang={lang} open={m === current} busy={activity !== "idle"} onAdd={anonymous ? undefined : () => addInfo(m.data)}
          onFile={(how) => push({ from: "bot", kind: "draft", data: m.data, channel: m.channel, different: how === "different", editing: how === "edit" })} />;
      case "next":
        return <NextDraftCard next={m.next} lang={lang} open={m === current} busy={activity !== "idle"} onGo={() => void openNext(m.next)} />;
      case "services":
        return (
          <section className="w-fit max-w-[88%] rounded-3xl rounded-bl-lg bg-white px-4 py-3 text-lg">
            <h2 className="font-bold">{t("officialServices", lang)}</h2>
            <ul>{m.services.map((x) => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center font-bold text-brand-ink underline underline-offset-4">{x.name}</a></li>)}</ul>
          </section>
        );
      case "registered":
        return (
          <div className="space-y-3">
            <RegisteredCard res={m.res} lang={lang} onTrack={(id) => void track(id)} onHome={hide} />
            {anonymous && <p className="flex gap-2 rounded-2xl bg-saffron-100 px-4 py-3 font-semibold"><Icon name="lock" className="mt-1 h-5 w-5 shrink-0" /> {p("keepCode", lang)}</p>}
          </div>
        );
    }
  }
}

function TopBar({ lang, onBack }: { lang: Lang; onBack: () => void }) {
  return (
    <header className="flex items-center gap-2 bg-brand-700 px-2 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))] lg:hidden">
      <button type="button" onClick={onBack} aria-label={t("back", lang)} className="grid h-12 w-12 place-items-center rounded-full hover:bg-white/30"><Icon name="back" className="h-7 w-7" strokeWidth={2.4} /></button>
      <span className="text-2xl font-extrabold">प्रतिसाद</span>
    </header>
  );
}

function SideLink({ icon, on, onClick, children }: { icon: string; on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-current={on ? "page" : undefined}
      className={`flex min-h-12 w-full items-center gap-3 rounded-full px-4 text-left font-bold ${on ? "bg-brand-700" : "hover:bg-mist"}`}>
      <Icon name={icon} /> {children}
    </button>
  );
}
