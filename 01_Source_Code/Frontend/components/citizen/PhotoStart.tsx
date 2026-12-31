"use client";

import { useRef } from "react";
import type { Lang } from "@/lib/api";
import type { PhotoPlace } from "@/lib/exif";
import { heldFor, hold, letGo, START, useHeld } from "@/lib/held";
import { t } from "@/lib/i18n";
import { newKey } from "@/lib/outbox";
import { pill } from "../common/ui";
import { Icon } from "../site/Icon";
import { PhotoPicker } from "./PhotoPicker";
import { Thumb } from "./PlaceAndPhoto";

const MAX = 4;

/** Start a complaint with photos. They stay on the phone; only after "I agree" are copies sent to be recognised, and nothing is registered by it. */
export function PhotoStart({ lang, account, sees, busy, onLook, onDescribe }: {
  lang: Lang; account: string; sees: boolean | null; busy: boolean; onLook: () => void; onDescribe: () => void;
}) {
  useHeld();
  const photos = heldFor(START);
  const gallery = useRef<HTMLInputElement>(null);
  const replacing = useRef<string | null>(null);
  const add = async (blob: Blob, useLocation: boolean, photoPlace: PhotoPlace | null) => {
    (await createImageBitmap(blob)).close(); // not a picture: say so now
    if (replacing.current) letGo(replacing.current);
    replacing.current = null;
    if (heldFor(START).length < MAX) hold({ key: newKey(), account, draftId: START, blob, useLocation, photoPlace });
  };
  return (
    <section data-testid="photo-start" aria-label={t("wayPhoto", lang)} className="animate-rise space-y-3 rounded-3xl bg-white p-4">
      <h3 className="flex items-start gap-2 text-lg font-bold"><Icon name="camera" className="mt-0.5 h-7 w-7 shrink-0" /> {t("photoStart", lang)}</h3>
      <p className="text-sm text-muted">{t("photoSafe", lang)}</p>
      {photos.length > 0 && (
        <ul className="flex flex-wrap gap-3">
          {photos.map((h) => <Thumb key={h.key} blob={h.blob} lang={lang} onRemove={() => letGo(h.key)} onReplace={() => { replacing.current = h.key; gallery.current?.click(); }} />)}
        </ul>
      )}
      {/* stays mounted at the limit, because "Replace" uses its file dialog */}
      <div className={photos.length >= MAX ? "sr-only" : ""}><PhotoPicker lang={lang} several={MAX} gallery={gallery} onPhoto={add} /></div>
      {photos.length > 0 && (
        <div className="space-y-2">
          {sees === false ? <p role="status" className="rounded-2xl bg-ticket px-3 py-2 font-semibold">{t("photoNoAi", lang)}</p> : (
            <>
              <p id="photo-consent-text" className="text-sm">{t("photoConsent", lang)}</p>
              <button type="button" disabled={busy} aria-describedby="photo-consent-text" className={`${pill.forest} min-h-14 w-full`} onClick={onLook}>{t("photoAgree", lang)}</button>
            </>
          )}
          <button type="button" disabled={busy} className={`${pill.outline} w-full`} onClick={onDescribe}>{t("photoDescribe", lang)}</button>
        </div>
      )}
    </section>
  );
}
