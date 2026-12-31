"use client";

import { useCallback, useState } from "react";
import type { MailItem } from "@/lib/api";
import { useLive } from "@/lib/live";
import { officerApi, type Grievance, type OpenedIdentity } from "@/lib/officer-api";
import { useSession } from "@/lib/session";
import { btnDanger, btnGhost, Card, ErrorNote, field, parseUtc } from "./ui";

const when = (iso: string) => parseUtc(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const PURPOSE = { CONTACT_FOR_SAFETY: "Contact the person for their safety", INVESTIGATION: "Needed for the investigation", LEGAL_DUTY: "The law requires it", CITIZEN_ASKED: "The citizen asked for it" };

/** The conversation with the citizen. For an anonymous complaint it is the only way to reach them. */
export function CaseMailbox({ id }: { id: string }) {
  const [items, setItems] = useState<MailItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.mailbox(id).then((r) => { setItems(r); setError(null); }).catch((e) => setError(e.message)), [id]);
  useLive("officer", load, ["messages"], id);
  if (!items?.length) return error ? <ErrorNote error={error} /> : null;
  return (
    <Card title="Conversation with the citizen">
      <ul className="space-y-2 text-sm" data-testid="officer-mailbox">
        {items.map((m, i) => <li key={i} className={`w-fit max-w-[88%] whitespace-pre-wrap rounded-2xl px-3 py-2 ${m.from === "citizen" ? "bg-mist" : "ml-auto bg-brand-ink text-white"}`}><span className="block text-xs opacity-80">{m.from === "citizen" ? "Citizen" : "Office"} · {when(m.at)}</span>{m.text}</li>)}
      </ul>
      <p className="mt-2 text-xs text-muted">Answer with “Reply to the citizen” below. Personal details in the messages are hidden.</p>
    </Card>
  );
}

/** Who the citizen is stays closed. Permission, responsibility for the case and a written reason are all needed; each opening is recorded. */
export function CaseIdentity({ g }: { g: Grievance }) {
  const me = useSession("officer");
  const [open, setOpen] = useState(false);
  const [purpose, setPurpose] = useState("");
  const [reason, setReason] = useState("");
  const [data, setData] = useState<OpenedIdentity | null>(null);
  const [log, setLog] = useState<Awaited<ReturnType<typeof officerApi.identityLog>>>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => officerApi.identityLog(g.id).then(setLog).catch(() => {}), [g.id]);
  useLive("officer", load, ["messages"], g.id);
  if (!(g.sensitive || g.identity_masked || (g.privacy && g.privacy !== "NORMAL"))) return null;
  return (
    <Card title="Protected identity">
      <p className="text-sm">{g.privacy === "ANONYMOUS" ? "This complaint is anonymous. No name, number or account is stored, so nobody can open it. Use the conversation to reach the citizen."
        : "The citizen's name and number are kept apart from the complaint. Personal details in the text are hidden."}</p>
      {g.privacy !== "ANONYMOUS" && (me?.can_view_identity ? (
        data ? (
          <div className="mt-3 rounded-2xl bg-ticket p-3 text-sm" data-testid="identity">
            <p><b>{data.name ?? "No name stored"}</b> {data.phone}</p>
            {data.contact && <p>Other contact: {data.contact}</p>}
            {data.words.map((w, i) => <p key={i} className="mt-1">“{w}”</p>)}
            <button type="button" className={`${btnGhost} mt-2`} onClick={() => setData(null)}>Hide again</button>
          </div>
        ) : open ? (
          <form className="mt-3 space-y-2" onSubmit={async (e) => {
            e.preventDefault();
            setError(null);
            try {
              setData(await officerApi.openIdentity(g.id, purpose, reason.trim()));
              setOpen(false);
              setReason("");
              await load();
            } catch (x) {
              setError(x instanceof Error ? x.message : "Failed");
            }
          }}>
            <select aria-label="Purpose" required className={field} value={purpose} onChange={(e) => setPurpose(e.target.value)}><option value="">Purpose…</option>{Object.entries(PURPOSE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <input aria-label="Reason to open the identity" required minLength={10} className={field} placeholder="Why do you need it for this case?" value={reason} onChange={(e) => setReason(e.target.value)} />
            <p className="text-xs">Your name, the time and the purpose are recorded, and the citizen is shown that the identity was opened.</p>
            <button type="submit" className={btnDanger}>Open and record</button>
          </form>
        ) : <button type="button" className={`${btnGhost} mt-3`} onClick={() => setOpen(true)}>Open the identity…</button>
      ) : <p className="mt-2 text-xs text-muted">Your account does not have the permission to open it.</p>)}
      <ErrorNote error={error} />
      {log.length > 0 && <ul className="mt-3 space-y-1 border-t border-line pt-2 text-xs" aria-label="Openings">{log.map((l, i) => <li key={i}>{when(l.at)}: <b>{l.officer}</b> opened {l.what === "PHOTO" ? "an original photo" : "the identity"}, {l.purpose.toLowerCase().replace(/_/g, " ")}: {l.reason}</li>)}</ul>}
    </Card>
  );
}
