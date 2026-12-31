import Link from "next/link";
import type { Lang } from "@/lib/api";
import { p } from "@/lib/privacy-i18n";
import { Icon } from "../site/Icon";

const tile = "flex min-h-12 items-center justify-center gap-1.5 rounded-full border-2 px-2 text-center text-sm font-bold min-[380px]:text-base";

/** Chosen before the first word is written. Anonymous leaves the account and opens its own page. */
export function PrivacyChoice({ lang, value, onChange }: { lang: Lang; value: "NORMAL" | "CONFIDENTIAL"; onChange: (v: "NORMAL" | "CONFIDENTIAL") => void }) {
  return (
    <fieldset className="mb-3">
      <legend className="mb-1.5 text-sm font-bold">{p("how", lang)}</legend>
      <div className="grid grid-cols-3 gap-2">
        {(["NORMAL", "CONFIDENTIAL"] as const).map((v) => (
          <button key={v} type="button" aria-pressed={value === v} onClick={() => onChange(v)} className={`${tile} ${value === v ? "border-ink bg-ink text-white" : "border-line bg-white hover:bg-mist"}`}>
            {v === "CONFIDENTIAL" && <Icon name="lock" className="hidden h-4 w-4 shrink-0 sm:block" />}{p(v === "NORMAL" ? "normal" : "confidential", lang)}
          </button>
        ))}
        <Link href="/private" className={`${tile} border-line bg-white hover:bg-mist`}><Icon name="eyeOff" className="hidden h-4 w-4 shrink-0 sm:block" />{p("anonymous", lang)}</Link>
      </div>
      {value === "CONFIDENTIAL" && <p role="status" className="mt-2 rounded-2xl bg-mist px-4 py-2 text-sm">{p("confidentialText", lang)} {p("noVoice", lang)}</p>}
    </fieldset>
  );
}
