"use client";

import { useCallback, useState } from "react";
import { api, type Lang, type MailItem } from "@/lib/api";
import { fmtDate, t } from "@/lib/i18n";
import { useLive } from "@/lib/live";
import { p } from "@/lib/privacy-i18n";
import { field, pill } from "../common/ui";
import { Icon } from "../site/Icon";

/** Messages between the citizen and the officers. For an anonymous complaint this is the only way to talk to each other. */
export function Mailbox({ id, lang, anonymous }: { id: string; lang: Lang; anonymous?: boolean }) {
  const [items, setItems] = useState<MailItem[]>([]);
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "failed">("idle");
  const load = useCallback(() => api.messages(id).then(setItems), [id]);
  useLive(anonymous ? "private" : "citizen", load, ["messages"], id);
  return (
    <section data-testid="mailbox">
      <h2 className="flex items-center gap-2 font-extrabold"><Icon name="message" /> {p("mailbox", lang)}</h2>
      <p className="text-sm text-muted">{p("mailboxNote", lang)}</p>
      <ul className="mt-2 space-y-2">
        {items.map((m, i) => (
          <li key={i} className={`w-fit max-w-[88%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2 ${m.from === "citizen" ? "ml-auto bg-brand-ink text-white" : "bg-mist"}`}>
            <span className="block text-xs opacity-80">{p(m.from === "citizen" ? "you" : "office", lang)} · {fmtDate(m.at, lang, true)}</span>{m.text}
          </li>
        ))}
      </ul>
      <form className="mt-2 flex items-end gap-2" onSubmit={async (e) => {
        e.preventDefault();
        setState("busy");
        try {
          setItems(await api.sendMessage(id, text.trim()));
          setText("");
          setState("idle");
        } catch {
          setState("failed");
        }
      }}>
        <label className="flex-1"><span className="sr-only">{p("write", lang)}</span>
          <textarea rows={2} maxLength={2000} className={field} placeholder={p("write", lang)} value={text} onChange={(e) => setText(e.target.value)} /></label>
        <button type="submit" className={pill.forest} disabled={state === "busy" || text.trim().length < 2}>{p("send", lang)}</button>
      </form>
      {state === "failed" && <p role="alert" className="mt-1 font-semibold text-danger-700">{t("networkError", lang)}</p>}
    </section>
  );
}
