"use client";

import { useState } from "react";
import { api, type Answer, type Lang, type PolicyQuestion } from "@/lib/api";
import { t } from "@/lib/i18n";
import { field, pill } from "../common/ui";
import { QuestionFields } from "../QuestionFields";

/** Only what is still missing is asked; the complaint keeps its number and everything already answered. */
export function QuestionsCard({ id, questions, lang }: { id: string; questions: PolicyQuestion[]; lang: Lang }) {
  const [open, setOpen] = useState(questions);
  const [values, setValues] = useState<Record<string, Answer>>({});
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState<"network" | "invalid" | null>(null);
  if (!open.length) return <p role="status" className="mt-3 rounded-2xl bg-mist p-3 font-bold text-brand-ink">{t("answersSaved", lang)}</p>;
  return (
    <form className="mt-3 rounded-2xl bg-saffron-100 p-4" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      setBad(null);
      try {
        const r = await api.answers(id, values, lang);
        setOpen(r.questions);
        setBad(r.rejected.length ? "invalid" : null);
      } catch {
        setBad("network");
      } finally {
        setBusy(false);
      }
    }}>
      <p className="font-semibold">{t("moreQuestions", lang)}</p>
      <p className="mb-3 text-sm text-muted">{t("moreQuestionsNote", lang)}</p>
      <QuestionFields questions={open} values={values} onChange={setValues} yes={t("yes", lang)} no={t("no", lang)} choose={t("choose", lang)}
        className={field} />
      <button type="submit" disabled={busy || !Object.keys(values).length}
        className={`${pill.red} mt-3 w-full`}>{t("sendAnswers", lang)}</button>
      {bad && <p role="alert" className="mt-2 text-sm text-danger-700">{t(bad === "network" ? "networkError" : "answerInvalid", lang)}</p>}
    </form>
  );
}
