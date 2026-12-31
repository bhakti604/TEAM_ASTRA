"use client";

import type { Answer, PolicyQuestion } from "@/lib/api";

/** Input fields for the questions of the active policy (text, number, yes/no, choice). Used by citizens and officers. */
export function QuestionFields({ questions, values, onChange, yes, no, choose, className }: {
  questions: PolicyQuestion[];
  values: Record<string, Answer>;
  onChange: (v: Record<string, Answer>) => void;
  yes: string;
  no: string;
  choose: string;
  className: string;
}) {
  const set = (id: string, v: Answer | undefined) => {
    const next = { ...values };
    if (v === undefined || v === "") delete next[id];
    else next[id] = v;
    onChange(next);
  };
  return (
    <div className="space-y-3">
      {questions.map((q) => (
        <label key={q.field_id} className="block text-sm font-medium">
          {q.prompt}
          {q.type === "enum" || q.type === "boolean" ? (
            <select className={`${className} mt-1`} value={values[q.field_id] === undefined ? "" : String(values[q.field_id])}
              onChange={(e) => set(q.field_id, e.target.value === "" ? undefined : q.type === "boolean" ? e.target.value === "true" : e.target.value)}>
              <option value="">{choose}</option>
              {q.type === "boolean" ? (<><option value="true">{yes}</option><option value="false">{no}</option></>)
                : q.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : q.type === "integer" ? (
            <input type="number" inputMode="numeric" step={1} min={q.min ?? undefined} max={q.max ?? undefined} className={`${className} mt-1`}
              value={values[q.field_id] === undefined ? "" : String(values[q.field_id])}
              onChange={(e) => set(q.field_id, e.target.value === "" || !Number.isInteger(Number(e.target.value)) ? undefined : Number(e.target.value))} />
          ) : (
            <input type="text" maxLength={300} className={`${className} mt-1`} value={String(values[q.field_id] ?? "")} onChange={(e) => set(q.field_id, e.target.value)} />
          )}
        </label>
      ))}
    </div>
  );
}
