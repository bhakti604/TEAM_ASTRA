import type { Lang } from "@/lib/api";
import { p } from "@/lib/privacy-i18n";
import { Icon } from "../site/Icon";

/** Always in the same place while something private is open. */
export function QuickExit({ lang, onExit }: { lang: Lang; onExit: () => void }) {
  return (
    <div className="flex justify-end bg-brand-900 px-3 py-1.5">
      <button type="button" onClick={onExit} data-testid="quick-exit" className="inline-flex min-h-11 items-center gap-2 rounded-full bg-bus px-5 font-bold text-white hover:bg-bus-deep"><Icon name="logout" /> {p("exit", lang)}</button>
    </div>
  );
}
