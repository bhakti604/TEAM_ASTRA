// Live updates. One WebSocket per signed-in session and tab says WHAT changed (ids only); the pages then load the data through the
// normal API, which checks permissions. While the socket is down everything is loaded every 4 seconds instead.
import { useEffect, useSyncExternalStore } from "react";
import { API_URL } from "./api";
import { onNet, type Line } from "./net";
import { getCode, onPrivate } from "./private";
import { getSession, onSession } from "./session";

const tokenOf = (kind: Line) => (kind === "private" ? getCode() : getSession(kind)?.token) ?? "";

export type LiveStatus = "live" | "reconnecting" | "disconnected";
export type Topic = "grievances" | "incidents" | "alerts" | "work_orders" | "tasks" | "messages" | "photos" | "security" | "policy";
/** "all": load everything again, because of a new connection, a poll, the regular check or the refresh button. */
export type LiveEvent = { type: "all"; why: "ready" | "poll" | "check" | "manual" } | { type: "change"; topics: Topic[]; ids: string[]; arrived: string[]; gone: string[] };
interface LiveState { status: LiveStatus; updatedAt: number | null; fresh: string[] }

const START: LiveState = { status: "reconnecting", updatedAt: null, fresh: [] };
const POLL = 4000, CHECK = 30_000, SILENT = 25_000, FRESH = 60_000;

class Channel {
  state = START;
  private subs = new Set<(e: LiveEvent) => void>();
  private watchers = new Set<() => void>();
  private ws: WebSocket | null = null;
  private ready = false;
  private netOk = true;
  private token = "";
  private tries = 0;
  private heard = 0;
  private checked = 0;
  private seen = new Set<string>();
  private retry?: ReturnType<typeof setTimeout>;
  private stopping?: ReturnType<typeof setTimeout>;
  private stop?: () => void;
  constructor(private kind: Line) {}

  on(f: (e: LiveEvent) => void): () => void {
    this.subs.add(f);
    clearTimeout(this.stopping);
    if (!this.stop) this.start();
    return () => {
      this.subs.delete(f);
      // changing the page closes and opens the same connection within a moment
      if (!this.subs.size) this.stopping = setTimeout(() => !this.subs.size && this.stop?.(), 1000);
    };
  }
  watch = (f: () => void) => {
    this.watchers.add(f);
    return () => void this.watchers.delete(f);
  };
  private set(s: Partial<LiveState>) {
    this.state = { ...this.state, ...s };
    this.watchers.forEach((f) => f());
  }
  private judge() {
    const status: LiveStatus = this.ready ? "live" : navigator.onLine && this.netOk ? "reconnecting" : "disconnected";
    if (status !== this.state.status) this.set({ status });
  }
  private emit(e: LiveEvent) {
    if (e.type === "all") this.checked = Date.now();
    this.subs.forEach((f) => f(e));
  }

  private start() {
    const online = () => {
      this.judge();
      this.tries = 0;
      this.connect();
    };
    const offline = () => {
      this.drop();
      this.judge();
    };
    const session = () => {
      if (tokenOf(this.kind) === this.token) return;
      this.drop();
      this.seen.clear();
      this.set({ fresh: [], updatedAt: null });
      this.connect();
    };
    const offNet = onNet(this.kind, (ok) => {
      this.netOk = ok;
      this.judge();
    });
    const offSession = this.kind === "private" ? onPrivate(session) : onSession(session);
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    const timer = setInterval(() => {
      const now = Date.now();
      if (this.ready && now - this.heard > SILENT) this.drop(); // a dead line does not always say so
      if (!this.ready) {
        if (this.token || tokenOf(this.kind)) this.emit({ type: "all", why: "poll" });
        if (!this.ws && !this.retry) this.connect();
      } else if (now - this.checked > CHECK) this.emit({ type: "all", why: "check" });
    }, POLL);
    this.stop = () => {
      clearInterval(timer);
      offNet();
      offSession();
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
      this.drop();
      this.stop = undefined;
    };
    this.connect();
  }

  private drop() {
    clearTimeout(this.retry);
    this.retry = undefined;
    const old = this.ws;
    this.ws = null;
    this.ready = false;
    old?.close();
    this.judge();
  }

  private connect() {
    this.token = tokenOf(this.kind);
    clearTimeout(this.retry);
    this.retry = undefined;
    if (this.ws || !this.token || !navigator.onLine) return;
    const ws = new WebSocket(`${API_URL.replace(/^http/, "ws")}/api/live`);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ kind: this.kind, token: this.token })); // not in the URL: URLs end up in logs
    ws.onmessage = (m) => {
      if (this.ws !== ws) return;
      this.heard = Date.now();
      const e = JSON.parse(String(m.data)) as { type: "ready" | "ping" | "resync" } | Extract<LiveEvent, { type: "change" }>;
      if (e.type === "ready") {
        this.ready = true;
        this.netOk = true;
        this.tries = 0;
        this.judge();
        this.emit({ type: "all", why: "ready" });
      } else if (e.type === "resync") this.emit({ type: "all", why: "ready" });
      else if (e.type === "change") {
        this.arrive(e.arrived);
        this.emit(e);
      }
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.drop();
      this.emit({ type: "all", why: "poll" });
      this.retry = setTimeout(() => {
        this.retry = undefined;
        this.connect();
      }, Math.min(5000, 500 * 2 ** this.tries++) + Math.random() * 300);
    };
  }

  /** Complaints that came into view. Each is announced once, however it was noticed. */
  arrive(ids: string[]) {
    const add = ids.filter((i) => !this.seen.has(i));
    if (!add.length) return;
    add.forEach((i) => this.seen.add(i));
    this.set({ fresh: [...add, ...this.state.fresh] });
    setTimeout(() => this.set({ fresh: this.state.fresh.filter((i) => !add.includes(i)) }), FRESH);
  }
  loaded() {
    if (this.netOk) this.set({ updatedAt: Date.now() });
  }
  refresh = () => {
    this.emit({ type: "all", why: "manual" });
    this.connect();
  };
}

const channels: Partial<Record<Line, Channel>> = {};
export const channel = (kind: Line) => (channels[kind] ??= new Channel(kind));

export function useLiveState(kind: Line): LiveState {
  const c = channel(kind);
  return useSyncExternalStore(c.watch, () => c.state, () => START);
}

/** Loads now, and again whenever something in `topics` changes (only for complaint `id`, when given). Never two loads at once,
 *  and at most two per second. `load` must be stable (useCallback) and must not reset what a person is typing. */
export function useLive(kind: Line, load: () => Promise<unknown>, topics: Topic[], id?: string, skipPolls = false) {
  const want = topics.join();
  useEffect(() => {
    const c = channel(kind), list = want.split(",");
    let running = false, again = false, gone = false, last = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = async () => {
      timer = undefined;
      running = true;
      last = Date.now();
      try {
        await load();
      } catch {
        /* the page shows its own errors */
      }
      running = false;
      if (gone) return;
      c.loaded();
      if (again) plan();
    };
    const plan = () => {
      again = running;
      if (!running && !timer) timer = setTimeout(() => void run(), Math.max(30, last + 500 - Date.now()));
    };
    void run();
    const off = c.on((e) => {
      if (e.type === "all" ? !skipPolls || e.why === "ready" || e.why === "manual" : e.topics.some((t) => list.includes(t)) && (!id || e.ids.includes(id))) plan();
    });
    return () => {
      gone = true;
      clearTimeout(timer);
      off();
    };
  }, [kind, load, want, id, skipPolls]);
}
