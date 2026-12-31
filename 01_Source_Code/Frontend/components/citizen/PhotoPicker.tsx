"use client";

import { useRef, useState } from "react";
import type { Lang } from "@/lib/api";
import { cleanPhoto, readPhoto, type PhotoPlace } from "@/lib/exif";
import { t } from "@/lib/i18n";
import { pill } from "../common/ui";
import { Icon } from "../site/Icon";

const MAX = 6 * 1024 * 1024;
const button = "inline-flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-full border-2 border-line bg-white px-4 text-center font-bold focus-within:outline-3 focus-within:outline-ink hover:bg-mist";

/** Take or choose one photo. When the phone wrote the place into it, the citizen decides; without a yes it is cut out here, on the phone. */
export function PhotoPicker({ lang, neverPlace, several, gallery, onPhoto }: {
  lang: Lang; neverPlace?: boolean; several?: number; gallery?: React.RefObject<HTMLInputElement | null>; onPhoto: (photo: Blob, useLocation: boolean, place: PhotoPlace | null) => Promise<void>;
}) {
  const [asking, setAsking] = useState<{ file: File; place: PhotoPlace | null } | null>(null);
  const [state, setState] = useState<"idle" | "busy" | "bad" | "cleaned">("idle");

  const rest = useRef<File[]>([]);

  const send = async (file: File, place: PhotoPlace | null, mode: "asIs" | "withPlace" | "clean") => {
    setAsking(null);
    setState("busy");
    try {
      const small = mode === "clean" || file.size > MAX; // a very large photo is made smaller, which also removes its details
      await onPhoto(small ? await cleanPhoto(file) : file, mode === "withPlace" && !small, mode === "withPlace" ? place : null);
      setState(mode === "clean" ? "cleaned" : "idle");
      await next();
    } catch {
      setState("bad"); // never sent with its position when the position could not be removed
    }
  };
  const chosen = async (e: React.ChangeEvent<HTMLInputElement>) => {
    rest.current = [...(e.target.files ?? [])].slice(0, several ?? 1);
    e.target.value = "";
    await next();
  };
  const next = async () => { // one after the other: each photo with a place in it is asked about
    const file = rest.current.shift();
    if (!file) return;
    setState("busy");
    const facts = await readPhoto(file).catch(() => ({ place: null, located: true }));
    if (facts.located && !neverPlace && facts.place) {
      setState("idle");
      setAsking({ file, place: facts.place });
    } else await send(file, null, facts.located || neverPlace ? "clean" : "asIs");
  };
  const input = (camera: boolean) => (
    <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={state === "busy"} onChange={(e) => void chosen(e)}
      data-testid={camera ? "photo-camera" : "photo-gallery"} {...(camera ? { capture: "environment" as const } : { multiple: (several ?? 1) > 1, ref: gallery })} />
  );
  return (
    <div>
      {asking ? (
        <div role="group" aria-label={t("photoHasPlace", lang)} data-testid="photo-consent" className="space-y-2 rounded-2xl bg-ticket p-3">
          <p className="font-bold">{t("photoHasPlace", lang)}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            <button type="button" className={pill.forest} onClick={() => void send(asking.file, asking.place, "withPlace")}>{t("photoPlaceYes", lang)}</button>
            <button type="button" className={pill.outline} onClick={() => void send(asking.file, null, "clean")}>{t("photoPlaceNo", lang)}</button>
          </div>
        </div>
      ) : (
        <div className="grid gap-2 min-[400px]:grid-cols-2">
          <label className={button}><Icon name="camera" /> {t("takePhoto", lang)}{input(true)}</label>
          <label className={button}><Icon name="image" /> {state === "busy" ? "…" : t("fromGallery", lang)}{input(false)}</label>
        </div>
      )}
      {state === "bad" && <p role="alert" className="mt-1 text-sm text-danger-700">{t("photoBad", lang)}</p>}
      {state === "cleaned" && <p role="status" className="mt-1 text-sm text-muted">{t("photoCleaned", lang)}</p>}
    </div>
  );
}
