import type { Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { STOPS, type Journey, type StopState } from "@/lib/journey";
import { MiniBus } from "../illustrations/Bus";
import { Icon } from "../site/Icon";

// Road geometry on a 360 x 500 grid: five stops, alternating left and right.
const W = 360, H = 500, LEFT = 58, RIGHT = 302, TOP = 44, STEP = 94, PULL = 46;
const stop = (i: number) => ({ x: i % 2 ? RIGHT : LEFT, y: TOP + i * STEP });
const PATH = STOPS.slice(1).reduce((d, _, i) => {
  const a = stop(i), b = stop(i + 1);
  return `${d} C${a.x} ${a.y + PULL} ${b.x} ${b.y - PULL} ${b.x} ${b.y}`;
}, `M${stop(0).x} ${stop(0).y}`) + ` V${H + 10}`;
const pct = (x: number, y: number) => ({ left: `${(x / W) * 100}%`, top: `${(y / H) * 100}%` });

/** The winding road with its five stops. `label` is the server's own status text, used while the bus is between stops. */
export function JourneyRoad({ journey, label, alert, lang }: { journey: Journey; label: string; alert?: boolean; lang: Lang }) {
  // between two stops the bus waits at the last one it really reached, with the server's own words under it
  const last = Math.floor(journey.at), bus = stop(last), between = last !== journey.at;
  return (
    <div className="relative mx-auto w-full max-w-[27rem]" style={{ aspectRatio: `${W}/${H}` }}>
      <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full overflow-hidden" aria-hidden focusable="false">
        <path d={PATH} fill="none" stroke="#343d38" strokeWidth="38" strokeLinecap="round" />
        <path d={PATH} fill="none" stroke="#ffe58a" strokeWidth="3.5" strokeDasharray="13 11" />
      </svg>
      <ol aria-label={t("status", lang)}>
        {STOPS.map((key, i) => {
          const p = stop(i), state = journey.stops[i], right = i % 2 === 1, held = between && i === last;
          const side = right ? { right: `${((W - p.x + 32) / W) * 100}%` } : { left: `${((p.x + 32) / W) * 100}%` };
          return (
            <li key={key} aria-current={state === "here" ? "step" : undefined}>
              {state !== "here" && !held && <Checkpoint state={state} style={pct(p.x, p.y)} />}
              <span style={{ top: `${(p.y / H) * 100}%`, ...side }}
                className={`absolute max-w-[55%] -translate-y-1/2 rounded-xl px-3 py-1 text-[0.95rem] font-bold leading-snug shadow-sm ${
                  state === "here" ? "bg-sun text-ink" : state === "ahead" ? "bg-white/90 text-muted" : "bg-white text-ink"}`}>
                {t(key, lang)}
                {state === "unrecorded" && <span className="block text-xs font-medium text-muted">{t("noRecord", lang)}</span>}
                {state === "done" && <span className="sr-only"> ({t("stopPassed", lang)})</span>}
              </span>
              {held && (
                <span aria-current="step" style={{ top: `${((p.y + 18) / H) * 100}%`, ...side }}
                  className={`absolute max-w-[62%] rounded-xl px-3 py-1 text-[0.9rem] font-bold leading-snug shadow-sm ${alert ? "bg-bus-deep text-white" : "bg-sun text-ink"}`}>
                  {label}
                </span>
              )}
            </li>
          );
        })}
      </ol>
      <span className="absolute -translate-x-1/2 -translate-y-1/2 transition-[left,top] duration-1000 ease-in-out" style={pct(bus.x, bus.y)}>
        <MiniBus className="h-[4.2rem] w-[3.6rem] drop-shadow" />
      </span>
    </div>
  );
}

function Checkpoint({ state, style }: { state: StopState; style: React.CSSProperties }) {
  return (
    <span style={style} aria-hidden
      className={`absolute grid h-8 w-8 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-[3px] border-white ${
        state === "done" ? "bg-brand-ink text-white" : state === "unrecorded" ? "bg-road" : "bg-[#a3a9a4]"}`}>
      {state === "done" && <Icon name="check" className="h-4 w-4" strokeWidth={3.5} />}
    </span>
  );
}

/** One-line road for lists. Only the present place is known there, so no stop is ticked. */
export function MiniRoad({ at }: { at: number }) {
  return (
    <span className="relative mx-4 block h-9" aria-hidden>
      <span className="absolute inset-x-[-0.9rem] top-1/2 h-3.5 -translate-y-1/2 rounded-full bg-road" />
      <span className="absolute inset-x-0 top-1/2 border-t-2 border-dashed border-marking" />
      {STOPS.map((k, i) => <span key={k} style={{ left: `${i * 25}%` }} className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-road bg-white" />)}
      <span className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2" style={{ left: `${at * 25}%` }}><MiniBus className="h-9 w-8" /></span>
    </span>
  );
}
