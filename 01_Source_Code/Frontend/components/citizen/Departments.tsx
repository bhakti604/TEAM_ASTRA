import type { DeptStep, Lang } from "@/lib/api";
import { fmtDate } from "@/lib/i18n";
import { p, WORK } from "@/lib/privacy-i18n";
import { MiniBus } from "../illustrations/Bus";
import { Icon } from "../site/Icon";

const LOOK: Record<DeptStep["state"], { icon: string; ring: string }> = {
  DONE: { icon: "check", ring: "bg-brand-ink text-white" }, IN_PROGRESS: { icon: "activity", ring: "bg-bus text-white" }, PLANNED: { icon: "clock", ring: "bg-white text-ink" },
  WAITING: { icon: "clock", ring: "bg-sun text-ink" }, DECIDING: { icon: "user", ring: "bg-sun text-ink" },
};

/** One complaint, several departments: who is working, who waits for whom and why, and when it should be done. */
export function Departments({ parts, lang, open }: { parts: DeptStep[]; lang: Lang; open: boolean }) {
  const why = (d: DeptStep) => {
    if (d.state === "DECIDING") return p("deciding", lang);
    if (d.state !== "WAITING") return d.again ? p("againWork", lang) : d.late ? p("lateWork", lang) : null;
    return d.waiting_for.filter(Boolean).map((name) => p(parts.some((x) => x.department === name && x.safety && x.state !== "DONE") ? "waitSafe" : "waitWork", lang).replace("{d}", name!)).join(" ");
  };
  return (
    <section data-testid="departments">
      <h2 className="font-extrabold">{p("parts", lang)}</h2>
      <ol className="relative mt-2 space-y-2 before:absolute before:bottom-6 before:left-[1.45rem] before:top-6 before:border-l-4 before:border-dashed before:border-road">
        {parts.map((d, i) => (
          <li key={i} data-state={d.state} className="relative flex gap-3 rounded-2xl bg-mist px-3 py-3">
            <span className={`relative grid h-9 w-9 shrink-0 place-items-center rounded-full border-2 border-ink ${LOOK[d.state].ring}`}>
              {d.state === "IN_PROGRESS" ? <MiniBus className="h-6 w-6" /> : <Icon name={LOOK[d.state].icon} className="h-5 w-5" strokeWidth={2.4} />}
            </span>
            <div className="min-w-0">
              <p className="font-bold">{d.department ?? "-"}</p>
              {d.work && WORK[d.work] && <p className="text-sm">{p(WORK[d.work], lang)}</p>}
              <p className="font-semibold">{p(d.state, lang)}{d.checked ? ` · ${p("checked", lang)}` : ""}
                {d.finished_at ? <span className="font-normal text-muted"> · {fmtDate(d.finished_at, lang)}</span> : d.expected && open ? <span className="font-normal text-muted"> · {p("expected", lang)}: {fmtDate(d.expected, lang)}</span> : null}</p>
              {why(d) && <p className={d.late || d.again ? "text-danger-700" : ""}>{why(d)}</p>}
            </div>
          </li>
        ))}
      </ol>
      {open && <p className="mt-2 text-sm text-muted">{p("allNeeded", lang)}</p>}
    </section>
  );
}
