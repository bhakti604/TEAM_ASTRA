"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type Lang } from "@/lib/api";
import { t } from "@/lib/i18n";
import { getCode } from "@/lib/private";
import { sendHeld, useHeld, waitingFor } from "@/lib/held";
import { PhotoPicker } from "./PhotoPicker";

/** The citizen's own photos of the problem, plus the officer's "after" photos. Private to them and the officers. */
export function PhotoBox({ id, lang, canAdd = true }: { id: string; lang: Lang; canAdd?: boolean }) {
  const [items, setItems] = useState<{ id: string; kind: string; url: string | null }[]>([]);
  const [shared, setShared] = useState<"no" | "yes" | "gone">("no");
  useHeld();
  const waiting = waitingFor(id).length;
  const load = useCallback(async () => {
    const list = await api.photos(id);
    setItems(await Promise.all(list.map(async (p) => ({ ...p, url: await api.photoUrl(id, p.id) }))));
  }, [id]);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch(() => {});
    api.sharedPlace(id).then((r) => setShared((x) => (r.shared ? "yes" : x === "yes" ? "no" : x))).catch(() => {});
  }, [load, id, waiting]); // again when a waiting photo has arrived
  useEffect(() => () => items.forEach((i) => i.url && URL.revokeObjectURL(i.url)), [items]);
  const mine = items.filter((i) => i.kind === "before").length;
  if (!canAdd && !items.length && shared === "no") return null;
  return (
    <div className="mt-3">
      {items.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {items.map((p) => p.url && (
            <li key={p.id} className="text-center">
              {/* eslint-disable-next-line @next/next/no-img-element -- private blob URL */}
              <img src={p.url} alt={t(p.kind === "after" ? "photoAfter" : "photoAlt", lang)} className="h-24 w-24 rounded-2xl border border-line object-cover" />
              {p.kind === "after" && <span className="text-xs text-muted">{t("photoAfter", lang)}</span>}
            </li>
          ))}
        </ul>
      )}
      {canAdd && mine < 4 && (
        <div className="mt-2">
          <PhotoPicker lang={lang} neverPlace={getCode() !== null} onPhoto={async (blob, useLocation) => {
            await api.addPhoto(id, blob, useLocation);
            await load();
          }} />
        </div>
      )}
      {waiting > 0 && (
        <p role="status" data-testid="photos-waiting" className="mt-2 flex flex-wrap items-center gap-2 text-sm font-semibold">{t("photoWaiting", lang)}: {waiting}
          <button type="button" className="min-h-11 underline underline-offset-4" onClick={() => void sendHeld()}>{t("retryNow", lang)}</button></p>
      )}
      {shared !== "no" && <p role="status" className="mt-2 flex flex-wrap items-center gap-x-3 text-sm">{t(shared === "gone" ? "placeTaken" : "placeShared", lang)}
        {shared === "yes" && <button type="button" className="min-h-11 font-bold underline underline-offset-4" onClick={() => void api.forgetPlace(id).then(() => setShared("gone")).catch(() => {})}>{t("placeTakeBack", lang)}</button>}</p>}
    </div>
  );
}
