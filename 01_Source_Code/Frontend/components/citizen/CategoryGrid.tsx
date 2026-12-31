import type { Lang } from "@/lib/api";
import { FAMILY, SHORTCUTS } from "@/lib/category";
import { CategoryIcon } from "../illustrations/CategoryIcon";

export type Shortcut = (typeof SHORTCUTS)[number];

/** Six picture buttons. They only start the normal conversation; every official category stays reachable by words. */
export function CategoryGrid({ lang, onPick, small }: { lang: Lang; onPick: (f: Shortcut) => void; small?: boolean }) {
  return (
    <ul className={`grid grid-cols-3 ${small ? "gap-1.5" : "gap-2 sm:gap-3"}`}>
      {SHORTCUTS.map((f) => (
        <li key={f}>
          <button type="button" onClick={() => onPick(f)}
            className={`flex w-full flex-col items-center justify-center rounded-2xl font-bold leading-tight text-ink ring-ink transition hover:ring-2 active:scale-95 ${FAMILY[f].tile} ${small ? "gap-0.5 p-1.5 text-xs" : "gap-1 px-1 py-2.5 text-[0.95rem] max-[359px]:text-[0.8rem] lg:py-5 lg:text-lg"}`}>
            <CategoryIcon family={f} className={small ? "h-8 w-8" : "h-11 w-11 lg:h-16 lg:w-16"} />
            {FAMILY[f].name[lang]}
          </button>
        </li>
      ))}
    </ul>
  );
}
