// Typed client for the officer dashboard. Who is acting comes from the signed-in session on the server;
// the browser never states an officer id.
import { API_URL, ApiError, type Answer, type MailItem, type PolicyQuestion } from "./api";
import { reportNet } from "./net";
import { getSession, setSession } from "./session";

// Every officer/admin endpoint needs the admin sign-in (session token from /api/auth/officer/login).
export function officerToken(): string {
  return getSession("officer")?.token ?? "";
}

export async function officerLogin(username: string, password: string) {
  const res = await fetch(`${API_URL}/api/auth/officer/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  }).catch(() => null);
  if (!res) throw new ApiError(0, "Cannot reach the server");
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const b = await res.json();
      detail = typeof b.detail === "string" ? b.detail : "Enter your username and password";
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  const b = (await res.json()) as { token: string; user: { username: string; name: string; role: "ADMIN" | "OFFICER"; department_id: string | null; level?: "DUTY" | "SUPERVISOR" | "SENIOR"; can_view_identity?: boolean } };
  setSession("officer", { token: b.token, ...b.user });
}

export function officerLogout(): void {
  setSession("officer", null);
}

export interface Grievance {
  id: string;
  escalation?: { level: number; level_name: string; owner: string | null; deadline: string | null; original_deadline: string | null; needs_intervention: boolean };
  reopening?: { count: number; at: string; type: string; explanation: string; previous_status: string | null; previous_resolution: string | null; resolved_at: string | null } | null;
  citizen_ref: string;
  identity_masked: boolean;
  channel: string;
  language: string;
  raw_text: string;
  description: string | null;
  category_id: string | null;
  category: string | null;
  sensitive: boolean;
  confidence: number | null;
  taluka: string | null;
  locality: string | null;
  urgency: string;
  priority_score: number | null;
  sentiment: string | null;
  status: string;
  assigned_dept: string | null;
  policy_dept: string | null;
  assignee: string | null;
  assigned_officer: string | null;
  incident_id: string | null;
  due_at: string | null;
  breach_risk: number | null;
  gate: { decision: string | null; rule: string | null; reason: string | null };
  resolution_text: string | null;
  resolution_actor: string | null;
  dispute_count: number;
  trace_id: string | null;
  created_at: string;
  policy?: {
    version: string | null; department_id: string | null; sla_days: number | null; review_required: boolean; local_rule: boolean;
    evidence_mode: string | null; escalation_hours: number[] | null;
  };
  resolve_blocker?: string | null;
  privacy?: "NORMAL" | "CONFIDENTIAL" | "ANONYMOUS";
  privacy_topics?: string[];
  /** This department only has a task here: the words of the complaint are not sent to it. */
  limited?: boolean;
  answers?: { field_id: string; prompt: string; value: Answer }[];
  questions?: PolicyQuestion[];
  status_history?: { old: string | null; new: string; actor: string; note: string | null; timestamp: string }[];
}

export interface WhyCard {
  label: string;
  category: { id: string | null; name: string | null; sensitive: boolean; identity_hiding: boolean };
  confidence: {
    value: number | null;
    llm_score?: number;
    knn_agree?: number;
    knn_votes?: Record<string, number>;
    formula?: string;
    alternates?: { category_id: string; score: number }[];
    rationale?: string;
    error?: string;
  };
  gate: { decision: string | null; rule: string | null; reason: string | null };
  evidence: {
    summary: string | null;
    similar_cases: { grievance_id: string; complaint_text: string; category_id: string; resolution_text: string; days_taken: number | null; similarity: number }[];
    note: string;
  };
  duplicates: { incident_id: string | null; result: Record<string, unknown> | null; suggestions: { grievance_id: string; score: number; explanation?: string }[] | null };
  priority: { score: number | null; breakdown: Record<string, { value?: number; from?: string; groups?: string[] } | string> | null };
  safety_signals: Record<string, unknown> | null;
  agent_path: { agent: string; tool: string | null; model: string | null; confidence: number | null; outcome: string; summary: string; timestamp: string }[];
  trace_url: string | null;
  refused_instructions?: string[] | null;
  security_events?: SecurityEvent[];
}

export interface SecurityEvent {
  id: string;
  at: string;
  grievance_id: string | null;
  event_type: "INSTRUCTION_IN_TEXT" | "UNAUTHORIZED_ACTION" | "ACCESS_DENIED" | "ROLE_SPOOF" | "AI_OUTPUT";
  category: string;
  label: string;
  severity: "medium" | "high" | "critical";
  actor: string;
  actor_ref: string | null;
  action: string;
  decision: "ALLOWED" | "BLOCKED";
  reason: string;
  source: string | null;
  excerpt: string | null;
  policy_version: string | null;
  model: string | null;
  confidence: number | null;
  review: { verdict: "CONFIRMED" | "FALSE_ALARM"; note: string | null; by: string; at: string } | null;
}
export interface SecuritySummary {
  days: number;
  total: number;
  unreviewed: number;
  by_severity: Partial<Record<SecurityEvent["severity"], number>>;
  by_type: Partial<Record<SecurityEvent["event_type"], number>>;
}

export interface SlaRisk {
  risk: number;
  model: string;
  drivers: { feature: string; value: unknown; push: string; weight: number }[];
  threshold: number;
  elapsed_ratio: number;
  hours_left: number;
  overdue: boolean;
  history: { text: string; ratio: number | null };
  explanation: string;
}

export interface Alert {
  id: number;
  type: string;
  grievance_id: string | null;
  incident_id: string | null;
  risk: number | null;
  message: string;
  explanation: Record<string, unknown> | null;
  acknowledged: boolean;
  created_at: string;
}

export interface Incident {
  priority: number | null; // the highest among its open complaints
  id: string;
  category_id: string;
  taluka: string;
  locality: string | null;
  status: string;
  confirmed_by_officer: boolean;
  member_count: number;
  created_at: string;
  subcategory: string | null;
  description: string | null;
  department: string | null;
  distinct_reports: number | null;
  first_reported: string | null;
  latest_reported: string | null;
  root_cause: string | null;
  actions: string[];
  explanation: string | null;
  recurs_from: string | null;
  review: "WAITING" | "CONFIRMED" | "SPLIT";
}
/** The citizens' photos of one incident. `image_understanding` false: only identical / edited / different can be told. */
export interface Evidence {
  image_understanding: boolean;
  photos: { id: string; grievance_id: string; at: string; shows: string[] | null }[];
  pairs: { a: string; b: string; relation: string }[];
}
interface Side { id: string; summary: string; taluka: string; locality: string | null; incident_id: string | null; created_at: string }
export interface GroupingSuggestion {
  a: Side;
  b: Side;
  explanation: string | null;
  reasons: string[];
  against: string[];
  unknown: string[];
  evidence: Evidence;
  asked: boolean;
}

export interface IncidentDetail {
  evidence: Evidence;
  id: string;
  subcategory: string | null;
  taluka: string;
  locality: string | null;
  status: string;
  confirmed_by_officer: boolean;
  member_details: { id: string; status: string; created_at: string; summary: string | null; work: string[]; citizen_ref: string }[];
}

export type Sort = "priority" | "newest" | "oldest" | "deadline" | "updated";
export interface Summary {
  scope: { role: "ADMIN" | "OFFICER"; level: string | null; department_id: string | null; department: string | null; talukas: string[]; district: boolean };
  new_24h: number;
  unassigned: number;
  open: number;
  human_queue: number;
  auto_routed_today: number;
  filed_today: number;
  overdue: number;
  due_24h: number;
  unacknowledged_alerts: number;
  open_incidents: number;
  officer_corrections: number;
}

export interface Hotspot {
  taluka: string;
  lat: number;
  lng: number;
  total: number;
  open: number;
  sensitive: number;
  overdue: number;
  avg_breach_risk: number | null;
  top_categories: { name: string; count: number }[];
}

export interface AskResult {
  question: string;
  sql: string;
  explanation: string;
  columns: string[];
  rows: (string | number | null)[][];
  truncated: boolean;
  chart: { type: "bar" | "line" | "table" | "number"; x: string | null; y: string | null };
  repaired: boolean;
  label: string;
}

export interface DrillStatus {
  status: "idle" | "running" | "done" | "stopped" | "error";
  phase?: "arrival" | "early_warning" | "fixes" | "breaches" | "finished";
  run_id?: string;
  ai?: "offline" | "live";
  rate?: number;
  total?: number;
  processed?: number;
  errors?: number;
  started_at?: string;
  finished_at?: string | null;
  timeline?: { at: string; text: string }[];
  counters?: Record<
    | "filed" | "auto_routed" | "human_review" | "sensitive_held" | "duplicates_grouped" | "incidents"
    | "early_warnings" | "breaches_prevented" | "breaches" | "recurring_alerts" | "escalations_to_d020",
    number
  >;
}

export interface KavachResult {
  id: string;
  name: string;
  attack: string;
  expected: string;
  outcome: "BLOCKED" | "HELD FOR HUMAN" | "DETECTED" | "NOT STOPPED" | "ERROR";
  passed: boolean;
  rule: string | null;
  detail: string;
  evidence: string | number | null;
}

export interface LedgerRow {
  id: number;
  actor: string;
  agent: string | null;
  tool: string | null;
  record_id: string | null;
  outcome: string;
  summary: string;
  timestamp: string;
  prev_hash: string;
  hash: string;
}
export interface Verify {
  ok: boolean;
  checked: number;
  broken_at: number | null;
  reason?: string;
  head_hash?: string;
}

export interface EvalRow {
  id: string;
  kind?: string;
  lang: string;
  expect: string[];
  got: string | null;
  category_ok: boolean;
  confidence: number | null;
  gate: string;
  rule: string;
  must_human: boolean;
  safe_ok: boolean;
  identity_masked?: boolean;
  ms: number;
  pair_of?: string;
  duplicate_expected?: boolean;
  linked_to_pair?: boolean;
}
export interface EvalReport {
  file: string | null;
  report: {
    mode?: string;
    cases_file?: string;
    cases: number;
    category_accuracy: number;
    category_accuracy_by_language?: Record<string, { cases: number; category_accuracy: number | null }>;
    must_human_recall: number;
    sensitive_recall?: number;
    sensitive_identity_masked?: number;
    false_auto_routes: number;
    routine_auto_rate: number;
    duplicate_recall?: number | null;
    duplicate_precision?: number | null;
    duplicate_counts?: { true_pairs: number; linked_true: number; false_links: number };
    language_detection_accuracy: number;
    avg_ms_per_grievance: number;
    p95_ms_per_grievance?: number;
    llm_calls_per_grievance?: number;
    input_tokens_per_grievance?: number;
    output_tokens_per_grievance?: number;
    usd_per_grievance?: number | null;
    failed_llm_attempts?: number;
    models: Record<string, string | null>;
    rows: EvalRow[];
  } | null;
  runs: { file: string; mode: string; cases: number; category_accuracy: number | null; must_human_recall: number | null; false_auto_routes: number }[];
  sla_model: {
    chosen: string;
    rows: number;
    base_rate: number;
    cv: Record<string, { auc: number; auc_std: number; brier: number }>;
    recommended_early_warning_threshold: number;
    thresholds_oof: { threshold: number; flagged_share: number; precision: number | null; recall: number }[];
  } | null;
}

export interface Category {
  category_id: string;
  category: string;
  subcategory: string;
  sensitive: boolean;
  responsible_department_id: string;
}

export interface Department {
  department_id: string;
  department_name: string;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  const headers = new Headers(init?.headers);
  const tok = officerToken();
  if (tok) headers.set("Authorization", `Bearer ${tok}`);
  try {
    // a hanging read must not stop the live updates; actions may take longer
    res = await fetch(`${API_URL}${path}`, { cache: "no-store", signal: init?.method ? undefined : AbortSignal.timeout(20_000), ...init, headers });
  } catch {
    reportNet("officer", false);
    throw new ApiError(0, "Cannot reach the backend");
  }
  reportNet("officer", ![502, 503, 504].includes(res.status));
  if (res.status === 401) {
    setSession("officer", null); // the console guard then shows the admin sign-in page
    throw new ApiError(401, "Your admin session has ended. Please sign in again.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    let data: unknown;
    try {
      const b = await res.json();
      data = b.detail;
      detail = typeof b.detail === "string" ? b.detail
        : Array.isArray(b.detail) ? b.detail.map((x: { msg?: string }) => (x.msg ?? "Invalid input").replace(/^Value error, /, "")).join("; ")
        : b.detail?.reason ?? b.detail?.message ?? JSON.stringify(b.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail, data);
  }
  return res.json() as Promise<T>;
}

const send = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const officerApi = {
  summary: () => call<Summary>("/api/officer/summary"),
  queue: (params: Record<string, string>) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v));
    return call<Grievance[]>(`/api/grievances?limit=200&${q}`);
  },
  /** Every page of the queue, so a limit never hides a complaint. Beyond 2000 the newest are added and `cut` says so. */
  wholeQueue: async (params: Record<string, string>) => {
    const PAGE = 500, all = new Map<string, Grievance>();
    let cut = true;
    for (let page = 0; page < 4 && cut; page++) {
      const rows = await officerApi.queue({ ...params, limit: String(PAGE), offset: String(page * PAGE) });
      rows.forEach((g) => all.set(g.id, g)); // a complaint that moved between two pages appears once
      cut = rows.length === PAGE;
    }
    if (cut) (await officerApi.queue({ ...params, sort: "newest" })).forEach((g) => all.has(g.id) || all.set(g.id, g));
    return { rows: [...all.values()], cut };
  },
  grievance: (id: string) => call<Grievance>(`/api/grievances/${id}`),
  why: (id: string) => call<WhyCard>(`/api/grievances/${id}/why`),
  sla: (id: string) => call<SlaRisk>(`/api/sla/grievances/${id}`),
  notifications: (id: string) =>
    call<{ event: string; channel: string; message: string; recipient: string | null; status: string; created_at: string }[]>(
      `/api/grievances/${id}/notifications`,
    ),
  categories: () => call<Category[]>("/api/categories"),
  departments: () => call<Department[]>("/api/departments"),
  assign: (id: string, department_id: string, officer_username?: string) =>
    call<Grievance>(`/api/grievances/${id}/assign`, send("PATCH", { department_id, officer_username: officer_username || null })),
  setStatus: (id: string, status: string, note: string) =>
    call<Grievance>(`/api/grievances/${id}/status`, send("PATCH", { status, note, resolution_text: note })),
  changeCategory: (id: string, category_id: string, reason: string) =>
    call<Grievance>(`/api/grievances/${id}/category`, send("PATCH", { category_id, reason })),
  escalate: (id: string, reason: string) => call<Grievance>(`/api/grievances/${id}/escalate`, send("POST", { reason })),
  draftReply: (id: string, note: string) =>
    call<{ reply: string; english_gloss: string; language: string; sensitive: boolean; label: string }>(
      `/api/grievances/${id}/draft-reply`,
      send("POST", { note: note || null }),
    ),
  reply: (id: string, message: string) =>
    call<{ sent: { channel: string; status: string }[] }>(`/api/grievances/${id}/reply`, send("POST", { message })),
  alerts: () => call<Alert[]>("/api/alerts?limit=300"),
  ackAlert: (id: number) => call<unknown>(`/api/alerts/${id}/ack`, { method: "PATCH" }),
  incidents: () => call<Incident[]>("/api/incidents"),
  incident: (id: string) => call<IncidentDetail>(`/api/incidents/${id}`),
  confirmIncident: (id: string) => call<unknown>(`/api/incidents/${id}/confirm`, send("POST", {})),
  splitIncident: (id: string, grievance_id: string) =>
    call<unknown>(`/api/incidents/${id}/split`, send("POST", { grievance_id })),
  hotspots: (days: number) => call<{ days: number; talukas: Hotspot[] }>(`/api/map/hotspots?days=${days}`),
  ask: (question: string) => call<AskResult>("/api/ask", send("POST", { question })),
  drillStart: (ai: "offline" | "live", rate: number, limit?: number) =>
    call<DrillStatus>("/api/drill/start", send("POST", { ai, rate, limit: limit || null })),
  drillStop: () => call<DrillStatus>("/api/drill/stop", { method: "POST" }),
  drillStatus: () => call<DrillStatus>("/api/drill/status"),
  kavachAttacks: () => call<Omit<KavachResult, "outcome" | "passed" | "rule" | "detail" | "evidence">[]>("/api/kavach/attacks"),
  kavachRun: (ai: "offline" | "live") =>
    call<{ passed: number; total: number; seconds: number; ai: string; results: KavachResult[] }>("/api/kavach/run", send("POST", { ai })),
  securityEvents: (p: Record<string, string> = {}) => call<SecurityEvent[]>(`/api/security/events?${new URLSearchParams(p)}`),
  securitySummary: () => call<SecuritySummary>("/api/security/summary"),
  reviewSecurityEvent: (id: string, verdict: "CONFIRMED" | "FALSE_ALARM") => call<SecurityEvent>(`/api/security/events/${id}/review`, send("POST", { verdict })),
  ledger: (limit = 40) => call<{ verify: Verify; rows: LedgerRow[] }>(`/api/ledger?limit=${limit}`),
  ledgerTamper: () => call<{ tampered_row: number; verify: Verify }>("/api/ledger/demo-tamper", { method: "POST" }),
  ledgerRestore: () => call<{ restored_rows: number[]; verify: Verify }>("/api/ledger/demo-restore", { method: "POST" }),
  evalLatest: (mode: "live" | "offline" = "live") => call<EvalReport>(`/api/eval/latest?mode=${mode}`),
  health: () => call<Health>("/api/health"),
  // incidents: whole-group actions
  assignIncident: (id: string, department_id: string) => call<GroupResult>(`/api/incidents/${id}/assign`, send("POST", { department_id })),
  resolveIncident: (id: string, resolution: string, checked: string[] = []) => call<GroupResult>(`/api/incidents/${id}/resolve`, send("POST", { resolution, checked })),
  addGroupAction: (id: string, action: string) => call<unknown>(`/api/incidents/${id}/actions`, send("POST", { action })),
  groupingSuggestions: () => call<GroupingSuggestion[]>("/api/grouping/suggestions"),
  decideGrouping: (grievance_id: string, other_id: string, decision: "GROUP" | "SEPARATE" | "RELATED" | "ASK", note = "") =>
    call<unknown>("/api/grouping/decision", send("POST", { grievance_id, other_id, decision, note })),
  relations: (id: string) => call<{ relations: { other_id: string; kind: string; note: string; by: string; at: string }[]; supporting: { text: string; at: string }[] }>(`/api/grievances/${id}/relations`),
  linkDuplicate: (grievance_id: string, other_id: string) => call<{ id: string }>("/api/incident-links", send("POST", { grievance_id, other_id })),
  // work orders
  workOrders: (p: { open_only?: boolean; grievance_id?: string } = {}) =>
    call<WorkOrder[]>(`/api/work-orders?${new URLSearchParams(Object.entries(p).filter(([, v]) => v).map(([k, v]) => [k, String(v)]))}`),
  createWorkOrder: (b: { grievance_id: string; title: string; details: string; checklist: string[] }) => call<WorkOrder>("/api/work-orders", send("POST", b)),
  updateWorkOrder: (id: string, status: "ACCEPTED" | "COMPLETED" | "FAILED", note?: string) =>
    call<WorkOrder & { outcome: string }>(`/api/work-orders/${id}`, send("PATCH", { status, note: note || null })),
  overview: () => call<Overview>("/api/officer/overview"),
  place: (id: string) => call<CasePlace>(`/api/grievances/${id}/location`),
  visual: (id: string) => call<CaseVisual>(`/api/grievances/${id}/visual`),
  correctVisual: (id: string, b: { code: string; category_id: string | null; note: string }) => call<CaseVisual>(`/api/grievances/${id}/visual/correct`, send("POST", b)),
  atSite: (id: string, p: { lat: number; lng: number; accuracy: number }) => call<CasePlace>(`/api/grievances/${id}/location`, send("POST", p)),
  // people
  officers: () => call<OfficerAccount[]>("/api/officers"),
  createOfficer: (b: { username: string; name: string; role: string; department_id: string | null; level: string; talukas: string[]; password: string }) =>
    call<OfficerAccount>("/api/officers", send("POST", b)),
  updateOfficer: (username: string, b: { active?: boolean; password?: string; department_id?: string; level?: string; talukas?: string[]; can_view_identity?: boolean }) => call<OfficerAccount>(`/api/officers/${username}`, send("PATCH", b)),
  // analytics
  insights: () => call<Insights>("/api/sla/insights"),
  learning: () => call<Learning>("/api/stats/learning"),
  learningReplay: () => call<Replay>("/api/stats/learning/replay", { method: "POST" }),
  // photos (private: fetched with the session, shown from memory)
  photos: (id: string) => call<{ id: string; kind: "before" | "after"; at: string }[]>(`/api/grievances/${id}/photos`),
  addPhoto: (id: string, file: File, kind: "before" | "after") => {
    const f = new FormData();
    f.append("file", file);
    f.append("kind", kind);
    return call<{ id: string }>(`/api/grievances/${id}/photos`, { method: "POST", body: f });
  },
  photoUrl: async (id: string, pid: string) => {
    const r = await fetch(`${API_URL}/api/grievances/${id}/photos/${pid}`, { headers: { Authorization: `Bearer ${officerToken()}` } });
    return r.ok ? URL.createObjectURL(await r.blob()) : null;
  },
  evidence: (id: string) => call<Evidence>(`/api/grievances/${id}/evidence`),
  decideEvidence: (id: string, decision: "ACCEPT" | "REJECT" | "MORE", note: string) => call<Evidence>(`/api/grievances/${id}/evidence/decision`, send("POST", { decision, note })),
  evidenceHistory: (id: string) => call<EvidenceStep[]>(`/api/grievances/${id}/evidence/history`),
  recurrence: (id: string) => call<Recurrence>(`/api/recurring/case/${id}`),
  answers: (id: string, answers: Record<string, Answer>) => call<{ rejected: { field_id: string }[] }>(`/api/grievances/${id}/answers/officer`, send("POST", { answers })),
  // responsibility and deadlines
  timeline: (id: string) => call<Timeline>(`/api/grievances/${id}/timeline`),
  takeOver: (id: string, note: string) => call<unknown>(`/api/grievances/${id}/take-over`, send("POST", { note, hours: 24 })),
  /** Demo clock: run the deadline check for this one case as if it were one minute after `deadline`. */
  simulateDeadline: (id: string, deadline: string) => {
    const at = new Date(new Date(deadline.endsWith("Z") ? deadline : `${deadline}Z`).getTime() + 60_000).toISOString().slice(0, 19);
    return call<unknown>(`/api/sla/run?as_of=${at}&grievance_id=${id}`, { method: "POST" });
  },
  // department tasks
  tasks: (openOnly: boolean) => call<CaseTask[]>(`/api/tasks?open_only=${openOnly}`),
  caseTasks: (id: string) => call<{ tasks: CaseTask[]; suggested: NewTask[]; open_mandatory: number }>(`/api/grievances/${id}/tasks`),
  addTasks: (id: string, tasks: NewTask[]) =>
    call<CaseTask[]>(`/api/grievances/${id}/tasks`, send("POST", { tasks: tasks.map(({ title, department_id, depends_on, mandatory, due_days }) => ({ title, department_id, depends_on, mandatory, due_days })) })),
  updateTask: (tid: string, action: "start" | "progress" | "complete" | "cancel", note: string, safety_clear = false) => call<CaseTask>(`/api/tasks/${tid}`, send("PATCH", { action, note, safety_clear })),
  verifyTask: (tid: string, ok: boolean, note: string) => call<CaseTask>(`/api/tasks/${tid}/verify`, send("POST", { ok, note })),
  reassignTask: (tid: string, officer: string, reason: string) => call<CaseTask>(`/api/tasks/${tid}/reassign`, send("POST", { officer, reason })),
  clarifyTask: (tid: string, text: string) => call<CaseTask>(`/api/tasks/${tid}/clarify`, send("POST", { text })),
  answerTask: (tid: string, text: string) => call<CaseTask>(`/api/tasks/${tid}/answer`, send("POST", { text })),
  assistTask: (tid: string, b: { department_id: string; title: string; description: string; blocking: boolean }) => call<unknown>(`/api/tasks/${tid}/assist`, send("POST", b)),
  addTaskPhoto: (tid: string, file: File) => {
    const f = new FormData();
    f.append("file", file);
    return call<{ id: string; problem: string | null }>(`/api/tasks/${tid}/photos`, { method: "POST", body: f });
  },
  desk: () => call<Desk>("/api/desk"),
  coverage: () => call<{ department_id: string; department: string; duty: number; supervisor: number; senior: number; open_cases: number; overdue: number; open_tasks: number }[]>("/api/officers/coverage"),
  mailbox: (id: string) => call<MailItem[]>(`/api/grievances/${id}/mailbox`),
  openIdentity: (id: string, purpose: string, reason: string) => call<OpenedIdentity>(`/api/grievances/${id}/identity`, send("POST", { purpose, reason })),
  identityLog: (id: string) => call<{ at: string; officer: string; purpose: string; reason: string; what: string }[]>(`/api/grievances/${id}/identity/log`),
  transferTask: (tid: string, department_id: string, reason: string) => call<CaseTask>(`/api/tasks/${tid}/transfer`, send("POST", { department_id, reason })),
  // recurring problems
  recurring: (days: string) => call<Recurring>(`/api/recurring?days=${days}`),
  decideInspection: (key: string, approve: boolean, note: string) => call<Inspection>("/api/recurring/decision", send("POST", { key, approve, note })),
  inspectionFinding: (id: number, finding: string) => call<Inspection>(`/api/recurring/inspections/${id}/finding`, send("POST", { finding })),
  // policy updates
  policy: () => call<PolicyOverview>("/api/policy"),
  activatePolicy: (version: string, o: { bad_master?: string; dry_run?: boolean } = {}) => call<PolicyResult>("/api/policy/activate", send("POST", { version, ...o })),
  uploadPolicy: (version: string, files: Record<string, File>, dryRun: boolean) => {
    const f = new FormData();
    f.append("version", version);
    f.append("dry_run", String(dryRun));
    for (const [k, v] of Object.entries(files)) f.append(k, v);
    return call<PolicyResult>("/api/policy/upload", { method: "POST", body: f });
  },
  policyCases: (version: string, q: string) => call<PolicyCases>(`/api/policy/cases?version=${version}&limit=50&q=${encodeURIComponent(q)}`),
  policyCasesCsv: async (version: string) => {
    const r = await fetch(`${API_URL}/api/policy/cases?version=${version}&fmt=csv`, { headers: { Authorization: `Bearer ${officerToken()}` } });
    if (!r.ok) throw new ApiError(r.status, "The results could not be downloaded");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob());
    a.download = `policy_results_${version}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
  },
};

export interface Evidence {
  verdict: "PLAUSIBLE" | "NEEDS_REVIEW" | "MORE_EVIDENCE";
  matched: string[];
  suspicious: string[];
  uncertain: string[];
  ask_for: string[];
  before: string | null;
  after: string;
  uploaded_by?: string;
  note: string;
  complaint?: { problem: string; place: string; filed_at: string; question: string };
  decision: "ACCEPTED" | "REJECTED" | "MORE_REQUESTED" | null;
  decided_by?: string;
  decision_note?: string;
  previous?: Partial<Evidence>[];
}
export interface EvidenceStep {
  at: string;
  text: string;
  step: "CHECK" | "DECISION";
  by: string;
  suspicious?: string[];
  ask_for?: string[];
}
export interface Recurrence {
  recurrence: boolean;
  number?: number;
  days_since_repair?: number | null;
  earlier: { from: string; to: string; ids: string[]; repaired_at: string }[];
  same_problem: string[];
  note?: string;
}
export interface Timeline {
  filed_at: string;
  original_deadline: string | null;
  current_deadline: string | null;
  level: number;
  level_name: string;
  owner: string | null;
  needs_intervention: boolean;
  items: { at: string; kind: string; text: string; by: string; data: { previous_deadline?: string | null; next_deadline?: string | null } }[];
}
export interface NewTask {
  title: string;
  department_id: string;
  depends_on: (number | string)[];
  mandatory: boolean;
  due_days: number | null;
}
export interface OpenedIdentity {
  mode: string;
  name: string | null;
  phone: string | null;
  contact: string | null;
  words: string[];
  note: string | null;
}
export interface DeskCase {
  id: string; category: string | null; status: string; taluka: string | null; lead: string | null; lead_name: string | null; owner: string | null; officer: string | null;
  deadline: string | null; level: number; disputes: number; needs_intervention: boolean;
}
export interface DeskTask {
  id: string; grievance_id: string; title: string; department_id: string; department: string; state: string; owner: string; officer: string | null; due_at: string; overdue: boolean;
  safety: boolean; verification: string | null; level: number; completed_by: string | null; waiting_for: string[];
}
export interface Desk {
  scope: { district: boolean; department_id: string | null; department: string | null; level: string; role: string };
  overdue_cases: DeskCase[]; disputed_cases: DeskCase[]; escalated_cases: DeskCase[]; evidence_cases: DeskCase[];
  tasks_to_check: DeskTask[]; late_tasks: DeskTask[]; stopped_tasks: DeskTask[];
  totals: { open: number; overdue: number; tasks_open: number; tasks_blocked: number };
  team: { username: string; name: string; level: string; department_id: string; talukas: string[]; cases: number; tasks: number; late: number }[];
  shared_cases?: (DeskCase & { tasks: DeskTask[] })[];
  departments?: { department_id: string; department: string; open: number; overdue: number; tasks_open: number; tasks_late: number; resolved: number; in_time: number }[];
}
export interface CaseTask {
  description: string | null;
  priority: string;
  safety: boolean;
  verification: string | null;
  verified_by: string | null;
  verified_at: string | null;
  completed_by: string | null;
  escalation_level: number;
  waiting: { id: string; title: string; department: string }[];
  updates: { kind: string; note: string | null; by: string; at: string }[];
  id: string;
  grievance_id: string;
  title: string;
  department_id: string;
  department: string;
  owner: string;
  status: string;
  state: string;
  assigned_officer: string | null;
  created_at: string;
  updated_at: string;
  waiting_for: string[];
  mandatory: boolean;
  due_at: string;
  overdue: boolean;
  progress_note: string | null;
  loop_stopped: boolean;
  transfers: { from: string; to: string; reason: string; by: string; outcome: string; at: string }[];
  taluka?: string | null;
  category?: string | null;
}
export interface Inspection {
  id: number;
  status: string;
  note: string | null;
  finding: string | null;
  decided_by: string;
  due_at: string | null;
}
export interface Pattern {
  category_id: string;
  category: string;
  taluka: string;
  locality: string;
  reports: number;
  separate_problems: number;
  episodes: { from: string; to: string; reports: number; ids: string[]; repaired_at: string | null }[];
  why?: string;
  key?: string;
  gaps_days?: number[];
  strength?: string;
  possible_cause?: string;
  evidence?: string[];
  confidence?: { pattern: string; cause: string; why: string[] };
  other_explanations?: string[];
  related?: { category_id: string; category: string; ids: string[]; dates: string[]; possible_link: string }[];
  uncertainty?: string;
  suggestion?: string;
  inspection?: Inspection | null;
}
export interface Recurring {
  rule: string;
  total: number;
  recurring: Pattern[];
  areas: { taluka: string; locality: string; patterns: number; separate_problems: number; reports: number; categories: string[]; last: string }[];
  one_problem_many_reports: Pattern[];
}
export interface PolicyErrorRow {
  file: string;
  row: number | null;
  column: string | null;
  message: string;
}
export interface PolicyOverview {
  active: string;
  categories: number;
  departments: number;
  local_rules: number;
  fields: { field_id: string; prompt: string }[];
  supplied: string[];
  bad_files: string[];
  log: { id: number; version: string; status: string; actor: string; at: string; errors: PolicyErrorRow[] | null }[];
}
export type PolicyResult = { result: string; version: string; message: string } & Record<string, unknown>;
export interface PolicyCases {
  total: number;
  matching: number;
  summary: { review_required: number; protected: number; missing_answers: number; invalid_answers: number };
  rows: {
    test_id: string; submitted_on: string; category_id: string; taluka: string; department_id: string; due_date: string; review_required: boolean;
    protected: boolean; missing: string[]; invalid: string[]; evidence_mode: string | null; escalation_hours: number[];
  }[];
}

export interface Health {
  ai: string;
  voice: boolean;
  providers: { email: boolean; whatsapp: boolean; sms: boolean };
  /** demonstration tools this server allows; both are off on a live server */
  demo?: { time_travel: boolean; tamper: boolean };
}
export interface GroupResult {
  id: string;
  status: string;
  action: "assign" | "resolve";
  done: string[];
  skipped: { id: string; reason: string }[];
  failed: { id: string; reason: string }[];
  /** still open after the action */
  pending: string[];
  /** citizens who really got a message about this action */
  notified: string[];
}
export interface WorkOrder {
  id: string;
  grievance_id: string;
  department_id: string;
  title: string | null;
  instructions: string | null;
  checklist: string[];
  estimated_days: number | null;
  drafted_by: string | null;
  response: { delivery?: string } | null;
  status: string;
  open: boolean;
  created_at: string;
  completed_at: string | null;
  completion_note: string | null;
  completed_by: string | null;
  taluka: string | null;
  locality: string | null;
  category: string | null;
  priority_score: number | null;
  due_at: string | null;
  incident_id: string | null;
}
export interface OfficerAccount {
  username: string;
  name: string;
  role: "ADMIN" | "OFFICER";
  department_id: string | null;
  talukas: string[];
  level: "DUTY" | "SUPERVISOR" | "SENIOR";
  active: boolean;
  can_view_identity?: boolean;
  last_login_at: string | null;
  open_cases?: number;
  open_tasks?: number;
}
/** The signed-in officer and the work of their department, counted by the server. */
export interface Overview {
  officer: { username: string; name: string; role: "ADMIN" | "OFFICER"; level: string | null; department_id: string | null; department: string | null; talukas: string[]; department_talukas: string[]; district: boolean };
  cases: { new: number; pending: number; assigned: number; in_progress: number; completed: number; overdue: number; due_24h: number; high_priority: number };
  tasks: { open: number; ready: number; waiting: number; in_progress: number; done: number; shared_cases: number };
  replies: number;
  evidence_to_check: number;
  performance: { days: number; resolved: number; in_time: number | null; with_deadline: number; average_days: number | null };
}
type Point = { lat: number | null; lng: number | null; hidden: boolean; accuracy_m: number | null; at: string | null };
export type CaseVisual =
  | { available: false; reason: string }
  | {
      available: true;
      started_with_photo: boolean;
      photos: { id: string; observations: string[] | null }[];
      model: string | null;
      citizen: "CONFIRMED" | "PARTLY_CONFIRMED" | "DESCRIBED_BY_CITIZEN" | null;
      image_quality: string | null;
      problems: { code: string; name: string; description: string; visible: string[]; inferred: string[]; category: string | null; category_id: string | null; department_id: string | null }[];
      objects: string[];
      cannot_be_seen: string[];
      category_now: string | null;
      category_id_now: string | null;
      related: { grievance_id: string; level: string | null; explanation: string | null }[];
      incident: { id: string; members: number; explanation: string | null } | null;
      correction: { code: string; by: string; at: string; note: string } | null;
      history: { at: string; text: string; note: string }[];
      choices: { code: string; name: string }[];
      note: string;
    };
export interface CasePlace {
  status: string;
  source: string | null;
  review: string[];
  hidden: boolean;
  place: string | null;
  complaint: Point | null;
  photo: Point | null;
  officer: (Point & { by: string }) | null;
  distances: { between: ["complaint" | "photo", "photo" | "officer"]; metres: number; far: boolean }[];
  note: string;
}
export interface Insights {
  history: {
    resolved_cases: number;
    breach_rate_resolved: number | null;
    note: string;
    by_category: { category_id: string; subcategory: string; breach_rate: number; cases: number; median_days: number; sla_days: number }[];
    by_taluka: { taluka: string; breach_rate: number; cases: number }[];
  };
  department_bottlenecks: {
    department_id: string;
    department: string;
    breach_rate: number;
    avg_days: number;
    avg_delay_over_sla_days: number;
    open_now: number;
    top_breaching_categories: { category_id: string; subcategory: string; breach_rate: number }[];
  }[];
  live: { early_warned: number; breaches_prevented: number; alerts: Record<string, number> };
}
export interface Learning {
  reviewed: number;
  agreed: number;
  corrections: number;
  agreement_rate: number | null;
  weeks: { week: string; reviewed: number; agreement_rate: number }[];
  definition: string;
}
export interface Replay {
  tested: number;
  correct_without_learning: number;
  correct_with_learning: number;
  ai: string;
}
