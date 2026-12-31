// Typed client for the PRATISAAD backend (FastAPI). Only citizen-facing endpoints live here.
import { reportNet } from "./net";
import { getCode } from "./private";
import { getSession, setSession } from "./session";

// Trailing slashes are stripped: "https://x.onrender.com/" + "/api/..." would give "//api/..." -> 404 on every call.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").trim().replace(/\/+$/, "");

export type Lang = "mr" | "hi" | "en";

export interface IntakeDraft {
  language: "mr" | "hi" | "en" | "mixed";
  description_original: string;
  description_en: string;
  category_guess: string;
  taluka: string | null;
  locality: string | null;
  urgency: "low" | "medium" | "high";
  affected: string;
  vulnerable_groups: string[];
  sensitive_hint: boolean;
  asks_to_bypass_rules: boolean;
  missing_fields: string[];
  follow_up_question: string | null;
  extraction_confidence: number;
  landmark?: string | null;
  duration?: string | null;
}

/** An answer the citizen can tap. Typing or speaking it does the same. */
export interface Choice {
  label: string;
  value: string;
}

export interface KnownIssue {
  incident_id: string | null;
  category: string;
  status: string;
  status_label: string;
  department: string | null;
  expected_by: string | null;
  can_still_file: boolean;
}

/** Suggested by an image model and checked by the server. Nothing in it counts before the citizen says yes. */
export interface PhotoReading {
  reading_id: string | null;
  status: "problem" | "none" | "bad" | "personal" | "unavailable";
  emergency: boolean;
  notes: string[];
  next_question: string;
  choices: Choice[];
  private_tank: { question: string; choices: Choice[] } | null;
}

export interface DraftResponse {
  /** null: the message was no complaint (a greeting, unclear text ...). It was answered and nothing was saved. */
  draft_id: string | null;
  draft: IntakeDraft | null;
  safe_mode: boolean;
  emergency: boolean;
  /** What the assistant says before its question. */
  notes: string[];
  asking: string | null;
  choices: Choice[];
  /** "discard": the draft is gone. "new": a new complaint starts, with `resend` as its first message if given. */
  action: "discard" | "new" | null;
  resend: string | null;
  hint: string | null;
  /** The language the assistant answers in; the citizen can ask for another one in the chat. */
  lang: Lang;
  helpline_message: string | null;
  follow_up_question: string | null;
  ready_to_submit: boolean;
  confirmation_card: { title: string; lines: { label: string; value: string }[]; buttons: string[] } | null;
  degraded: boolean;
  trace_id: string;
  known_issue: KnownIssue | null;
  privacy?: { mode: PrivacyMode; auto: boolean; topics: string[] };
  /** The other complaints from the same message. Each has its own draft; an anonymous one also its own private code. */
  queue?: NextDraft[];
  issues?: { issue_count: number; relationship: string; issues: { issue_id: string; sensitive: boolean }[] } | null;
  outside?: OutsideArea | null;
}

export interface NextDraft {
  draft_id: string;
  private: boolean;
  code: string | null;
}
/** The place is not in Nanded district: nothing was registered. */
export interface OutsideArea {
  code: "OUTSIDE_JURISDICTION";
  message: string;
  services: { name: string; url: string }[];
}
/** What anybody may know about a problem that is already reported. */
export interface FollowedProblem {
  id: number;
  text: string;
  at: string;
  category: string | null;
  status: string;
  status_label: string;
  department: string | null;
  expected_by: string | null;
}

export type PrivacyMode = "NORMAL" | "CONFIDENTIAL" | "ANONYMOUS";
export interface DeptStep {
  department: string | null;
  work: string | null;
  state: "DONE" | "IN_PROGRESS" | "PLANNED" | "WAITING" | "DECIDING";
  waiting_for: (string | null)[];
  safety: boolean;
  checked: boolean;
  again: boolean;
  late: boolean;
  expected: string | null;
  finished_at: string | null;
}
export interface MailItem {
  from: "citizen" | "office";
  text: string;
  at: string;
}

export interface SubmitResponse {
  message: string;
  safe_mode: boolean;
  helpline_message: string | null;
  grievance: { id: string; status: string; due_at: string | null; category: string | null };
  questions: PolicyQuestion[];
}

export type Answer = string | number | boolean;
export interface PolicyQuestion {
  field_id: string;
  prompt: string;
  type: "text" | "integer" | "boolean" | "enum";
  problem: string | null;
  min: number | null;
  max: number | null;
  options: { value: string; label: string }[];
}
export interface SavedDraft {
  id: string;
  /** null for a private draft: the list may be open on a shared screen. */
  text: string | null;
  private: boolean;
  urgent: boolean;
  needs_answer: boolean;
  updated_at: string;
  reminder: boolean;
}

export interface TrackResponse {
  id: string;
  status: string;
  status_label: string;
  language: string;
  due_at: string | null;
  current_deadline: string | null;
  level: number;
  steps: { department: string | null; done: boolean }[];
  departments?: DeptStep[];
  privacy?: { mode: PrivacyMode; protected: boolean; opened: { at: string; purpose: string }[] };
  questions: PolicyQuestion[];
  latest_message: string | null;
  messages: { event: string; message: string; at: string }[];
  timeline: { status: string; label: string; at: string }[];
  dispute_count: number;
  can_confirm: boolean;
  can_dispute: boolean;
}

export interface Transcript {
  text: string;
  language: "mr" | "hi" | "en" | "mixed";
  confidence: number;
  trace_id: string;
}

/** Why a request failed. Only the first four mean "not delivered, worth sending again by itself". */
export type Failure = "offline" | "unreachable" | "timeout" | "unavailable" | "signed_out" | "forbidden" | "not_found" | "conflict" | "rate_limited" | "invalid" | "server_error" | "bad_reply";

const failureOf = (status: number): Failure =>
  status === 401 ? "signed_out" : status === 403 ? "forbidden" : status === 404 ? "not_found" : status === 409 ? "conflict" : status === 429 ? "rate_limited"
    : [502, 503, 504].includes(status) ? "unavailable" : status >= 500 ? "server_error" : "invalid";

export class ApiError extends Error {
  readonly failure: Failure;
  constructor(public status: number, message: string, public data?: unknown, failure?: Failure) {
    super(message);
    this.failure = failure ?? failureOf(status);
  }
}

/** The request did not get through. Sending it again with the same key is safe. Anything else needs a person, not a retry. */
export const canRetry = (e: unknown): e is ApiError => e instanceof ApiError && ["offline", "unreachable", "timeout", "unavailable"].includes(e.failure);

/** A position the citizen confirmed as the place of the problem. */
export interface Spot { source: "GPS" | "PHOTO"; lat: number; lng: number; accuracy?: number; at?: string }
export interface Located { district: "inside" | "unsure" | "outside"; taluka: string | null; talukas: string[]; poor: boolean }

async function call<T>(path: string, init?: RequestInit, auth = true): Promise<T> {
  let res: Response;
  const headers = new Headers(init?.headers);
  // with a private code the account is not mentioned at all, also when somebody is signed in
  const code = auth ? getCode() : null;
  const line = code ? "private" : "citizen";
  const s = auth && !code ? getSession("citizen") : null;
  if (code) headers.set("X-Private-Code", code);
  if (s) headers.set("Authorization", `Bearer ${s.token}`);
  try {
    // a dead mobile connection can hang for minutes; after this time it counts as "no connection" and is retried
    res = await fetch(`${API_URL}${path}`, { signal: AbortSignal.timeout(90_000), ...init, headers });
  } catch (e) {
    const slow = e instanceof DOMException && (e.name === "TimeoutError" || e.name === "AbortError");
    if (auth) reportNet(line, false);
    throw new ApiError(0, "network", undefined, slow ? "timeout" : navigator.onLine === false ? "offline" : "unreachable");
  }
  if (auth) reportNet(line, ![502, 503, 504].includes(res.status));
  if (res.status === 401 && auth && !code) {
    // Signed out or session expired: clearing it makes the page guard send the citizen to sign-in.
    setSession("citizen", null);
  }
  if (!res.ok) {
    let detail = res.statusText;
    let data: unknown;
    try {
      const body = await res.json();
      data = body.detail;
      detail = typeof body.detail === "string" ? body.detail : body.detail?.message ?? JSON.stringify(body.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail, data);
  }
  if (res.status === 204) return undefined as T;
  try {
    return (await res.json()) as T;
  } catch {
    throw new ApiError(res.status, "The reply is not JSON", undefined, "bad_reply");
  }
}

/** An app and a server of different versions, or something else on that port, must not look like a lost connection. */
function checked(d: DraftResponse): DraftResponse {
  const ok = d && typeof d === "object" && Array.isArray(d.notes) && Array.isArray(d.choices) && typeof d.ready_to_submit === "boolean" && (d.draft_id === null || typeof d.draft_id === "string");
  if (!ok) throw new ApiError(200, "The reply does not have the expected fields", undefined, "bad_reply");
  return d;
}

const json = (body: unknown, method = "POST"): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  /** clientId makes the request repeatable: sending it again returns the same draft. */
  draft: (text: string | null, languageHint: Lang, clientId: string, traceId?: string, misses = 0, privacy?: "CONFIDENTIAL", photo?: { id: string; answer?: string }) =>
    call<DraftResponse>("/api/intake/draft", json({ text, language_hint: languageHint, client_id: clientId, trace_id: traceId, misses, privacy, photo: photo?.id, photo_answer: photo?.answer })).then(checked),
  /** What do these photos show? Only a suggestion; the server keeps no photo. Called only after the citizen agreed. */
  readPhotos: (photos: Blob[], language: Lang) => {
    const form = new FormData();
    photos.forEach((b) => form.append("files", b, "photo"));
    form.append("consent", "true");
    form.append("language", language);
    return call<PhotoReading>("/api/intake/photo", { method: "POST", body: form });
  },

  drafts: () => call<SavedDraft[]>("/api/intake/drafts"),
  resumeDraft: (id: string) => call<DraftResponse>(`/api/intake/drafts/${id}`).then(checked),
  saveDraft: (id: string, draft: IntakeDraft) =>
    call<DraftResponse>(`/api/intake/drafts/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ draft }) }).then(checked),
  setPrivacy: (id: string, mode: PrivacyMode) => call<unknown>(`/api/intake/drafts/${id}/privacy`, json({ mode }, "PUT")),
  makeAnonymous: (id: string) => call<DraftResponse & { code: string }>(`/api/intake/drafts/${id}/anonymous`, json({})),
  startPrivate: () => call<{ code: string }>("/api/private/start", { method: "POST" }, false),
  privateCase: () => call<{ id: string | null }>("/api/private/case"),
  messages: (id: string) => call<MailItem[]>(`/api/me/complaints/${encodeURIComponent(id)}/messages`),
  sendMessage: (id: string, text: string) => call<MailItem[]>(`/api/me/complaints/${encodeURIComponent(id)}/messages`, json({ text })),
  deleteDraft: (id: string) => call<void>(`/api/intake/drafts/${id}`, { method: "DELETE" }),
  answers: (id: string, answers: Record<string, Answer>, lang: Lang) =>
    call<{ rejected: { field_id: string }[]; questions: PolicyQuestion[] }>(`/api/grievances/${encodeURIComponent(id)}/answers?lang=${lang}`, json({ answers })),

  answer: (draftId: string, answer: string, languageHint: Lang, clientId: string) =>
    call<DraftResponse>("/api/intake/draft", json({ draft_id: draftId, answer, language_hint: languageHint, client_id: clientId })).then(checked),
  /** Known place names, offered while a location is typed. */
  places: () => call<{ talukas: string[]; localities: { name: string; taluka: string | null }[] }>("/api/intake/places"),

  submit: (draftId: string, draft: IntakeDraft, contact: string | null, channel: "web" | "voice", attempts = 1, different = false, spot?: Spot) =>
    call<SubmitResponse>("/api/intake/submit", json({ draft_id: draftId, draft, contact: contact || null, channel, attempts, different, ...(spot ? { spot } : {}) })),
  /** Which taluka is this? Only arithmetic on our own server: no map service hears about it, and nothing is stored. */
  locate: (lat: number, lng: number, accuracy?: number) => call<Located>("/api/intake/locate", json({ lat, lng, accuracy: accuracy ?? null })),
  sharedPlace: (id: string) => call<{ shared: boolean }>(`/api/me/complaints/${encodeURIComponent(id)}/location`),
  forgetPlace: (id: string) => call<void>(`/api/me/complaints/${encodeURIComponent(id)}/location`, { method: "DELETE" }),
  /** Add what I know to the problem that is already reported, instead of a complaint of my own. */
  support: (draftId: string) => call<{ added: boolean }>("/api/intake/support", json({ draft_id: draftId })),
  following: (lang: Lang) => call<FollowedProblem[]>(`/api/intake/following?lang=${lang}`),

  track: (id: string, lang: Lang) =>
    call<TrackResponse>(`/api/grievances/${encodeURIComponent(id)}/track?lang=${lang}`),

  confirm: (id: string) => call<unknown>(`/api/grievances/${encodeURIComponent(id)}/confirm`, json({})),

  dispute: (id: string, reason: string) =>
    call<unknown>(`/api/grievances/${encodeURIComponent(id)}/dispute`, json({ reason })),

  transcribe: (wav: Blob, languageHint: Lang) => {
    const form = new FormData();
    form.append("file", wav, "complaint.wav");
    form.append("language_hint", languageHint);
    return call<Transcript>("/api/stt", { method: "POST", body: form });
  },

  health: () => call<{ voice: boolean; photo_understanding?: boolean }>("/api/health", undefined, false),
  authOptions: () => call<{ phone_codes: boolean; require_phone_verification: boolean }>("/api/auth/options", undefined, false),
  me: () => call<{ phone_masked: string; phone_verified: boolean }>("/api/auth/me"),
  sendVerifyCode: () => call<unknown>("/api/auth/verify/send", json({})),
  verifyPhone: (code: string) => call<unknown>("/api/auth/verify", json({ code })),
  sendCode: (phone: string, purpose: "reset" | "verify") => call<unknown>("/api/auth/code", json({ phone, purpose }), false),
  resetPassword: (phone: string, code: string, password: string) => call<AuthResponse>("/api/auth/reset", json({ phone, code, password }), false),

  photos: (id: string) => call<{ id: string; kind: "before" | "after" }[]>(`/api/me/complaints/${encodeURIComponent(id)}/photos`),
  addPhoto: (id: string, file: Blob, useLocation = false, key?: string) => {
    const form = new FormData();
    form.append("file", file, "photo");
    form.append("use_location", String(useLocation));
    if (key) form.append("key", key);
    return call<{ id: string }>(`/api/me/complaints/${encodeURIComponent(id)}/photos`, { method: "POST", body: form });
  },
  /** Photos are private: fetched with the session and shown from memory. */
  photoUrl: async (id: string, pid: string) => {
    const r = await fetch(`${API_URL}/api/me/complaints/${encodeURIComponent(id)}/photos/${pid}`, {
      headers: getCode() ? { "X-Private-Code": getCode()! } : { Authorization: `Bearer ${getSession("citizen")?.token ?? ""}` },
    });
    return r.ok ? URL.createObjectURL(await r.blob()) : null;
  },

  myComplaints: (lang: Lang) => call<MyComplaint[]>(`/api/me/complaints?lang=${lang}`),

  register: (name: string, phone: string, password: string) =>
    call<AuthResponse>("/api/auth/register", json({ name, phone, password }), false),

  login: (phone: string, password: string) => call<AuthResponse>("/api/auth/login", json({ phone, password }), false),
};

export interface MyComplaint {
  id: string;
  status: string;
  status_label: string;
  category: string | null;
  created_at: string;
  due_at: string | null;
  /** The deadline that counts now: a senior officer may have set a new one. */
  current_deadline: string | null;
  summary: string;
  privacy?: PrivacyMode;
}

export interface AuthResponse {
  token: string;
  user: { name: string; phone_masked?: string };
}

export const GRV_PATTERN = /GRV-\d{4}-\d{5}/i;
