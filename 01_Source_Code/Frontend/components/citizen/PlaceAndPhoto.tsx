"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Lang, type Located, type Spot } from "@/lib/api";
import type { PhotoPlace } from "@/lib/exif";
import { extraFor, heldFor, hold, letGo, removePlace, setExtra, spotFor, useHeld } from "@/lib/held";
import { t } from "@/lib/i18n";
import { newKey } from "@/lib/outbox";
import { TALUKAS } from "@/lib/places";
import { field, pill } from "../common/ui";
import { Icon } from "../site/Icon";
import { PhotoPicker } from "./PhotoPicker";

type Trouble = "gpsDenied" | "gpsUnavailable" | "gpsTimeout" | "gpsUnsupported";
type Step =
  | { is: "idle"; trouble?: Trouble }
  | { is: "busy" }
  | { is: "confirm"; spot: Spot; found: Located | null }
  | { is: "taluka"; spot: Spot; taluka: string }
  | { is: "change" }
  | { is: "differ"; photo: Spot; here: Spot };

const nameOf = (v: string, lang: Lang) => (lang === "en" ? v : TALUKAS.find((x) => x.value === v)?.mr ?? v);
const far = (a: Spot, b: Spot) => {
  const km = Math.hypot((a.lat - b.lat) * 111, (a.lng - b.lng) * 111 * Math.cos((a.lat * Math.PI) / 180));
  return km > 1 + ((a.accuracy ?? 0) + (b.accuracy ?? 0)) / 1000;
};
const metres = (m: number, lang: Lang) => (m >= 1000 ? `${Math.round(m / 100) / 10} ${lang === "en" ? "km" : "किमी"}` : `${Math.max(1, Math.round(m))} ${lang === "en" ? "m" : "मी"}`);

/** Drawn on the phone from the 16 taluka centres. No map service is asked, so nobody learns the position from this picture. */
export function SketchMap({ lat, lng, lang }: { lat: number; lng: number; lang: Lang }) {
  const x = (v: number) => 14 + ((v - 77.0) / 1.35) * 272;
  const y = (v: number) => 12 + ((19.95 - v) / 1.52) * 156;
  const px = Math.min(292, Math.max(8, x(lng)));
  const py = Math.min(172, Math.max(16, y(lat)));
  return (
    <svg viewBox="0 0 300 180" role="img" aria-label={t("mapAlt", lang)} className="w-full rounded-2xl bg-mist">
      {TALUKAS.map((k) => (
        <g key={k.value}><circle cx={x(k.lng)} cy={y(k.lat)} r="2.6" fill="#9caf88" stroke="#3b4d2f" /><text x={x(k.lng)} y={y(k.lat) + 11} textAnchor="middle" fontSize="8" fill="#1c2321">{nameOf(k.value, lang)}</text></g>
      ))}
      <path d={`M${px} ${py}c-5-6-7-8-7-12a7 7 0 0 1 14 0c0 4-2 6-7 12z`} fill="#cd351f" stroke="#fff" strokeWidth="1.2" />
      <circle cx={px} cy={py - 12} r="2.4" fill="#fff" />
    </svg>
  );
}

/** Photo and position for a complaint that is not registered yet. All of it is voluntary; the position is asked from the phone only after a
 *  press on the button, once, and counts only after the citizen has said "the problem is here". */
export function PlaceAndPhoto({ draftId, account, taluka, lang, anonymous, isPrivate, onPlace, onManual }: {
  draftId: string; account: string; taluka: string | null; lang: Lang; anonymous?: boolean; isPrivate?: boolean;
  onPlace: (taluka: string) => void; onManual: () => void;
}) {
  useHeld();
  const extra = extraFor(draftId);
  const sure = spotFor(draftId, taluka) ?? (taluka ? undefined : extra.spot);
  const photos = heldFor(draftId);
  const shot = photos.findLast((h) => h.useLocation && h.photoPlace)?.photoPlace;
  const [step, setStep] = useState<Step>({ is: "idle" });
  const [pick, setPick] = useState("");
  const [open, setOpen] = useState(true);
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => { live.current = false; };
  }, []);

  const consider = async (spot: Spot) => {
    setStep({ is: "busy" });
    setPick("");
    const found = await api.locate(spot.lat, spot.lng, spot.accuracy).catch(() => null); // no answer: the citizen names the taluka
    if (live.current) setStep({ is: "confirm", spot, found });
  };
  const measure = () => {
    if (!("geolocation" in navigator) || !window.isSecureContext) return setStep({ is: "idle", trouble: "gpsUnsupported" });
    setStep({ is: "busy" });
    navigator.geolocation.getCurrentPosition((r) => {
      if (!live.current) return;
      const here: Spot = { source: "GPS", lat: r.coords.latitude, lng: r.coords.longitude, accuracy: Math.round(r.coords.accuracy), at: new Date(r.timestamp).toISOString() };
      const photo: Spot | null = shot ? { source: "PHOTO", ...shot } : null;
      if (photo && far(photo, here)) setStep({ is: "differ", photo, here });
      else void consider(here);
    }, (e) => live.current && setStep({ is: "idle", trouble: e.code === 1 ? "gpsDenied" : e.code === 3 ? "gpsTimeout" : "gpsUnavailable" }), { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  };
  const confirm = (spot: Spot, where: string, force = false) => {
    if (taluka && taluka !== where && !force) return setStep({ is: "taluka", spot, taluka: where }); // never replaces what the citizen wrote without asking
    setExtra(draftId, { spot, taluka: where });
    setStep({ is: "idle" });
    onPlace(where);
  };
  const manual = () => {
    setExtra(draftId, { spot: undefined, taluka: undefined });
    setStep({ is: "idle" });
    onManual();
  };
  const remove = () => {
    setStep({ is: "idle" });
    void removePlace(draftId);
  };
  const addPhoto = async (blob: Blob, useLocation: boolean, place: PhotoPlace | null) => {
    (await createImageBitmap(blob)).close(); // not a picture: say so now, not after the complaint is sent
    hold({ key: newKey(), account, draftId, blob, useLocation, photoPlace: place });
    if (!place) return;
    const taken: Spot = { source: "PHOTO", ...place };
    const known = extraFor(draftId).spot;
    if (known?.source === "GPS") {
      if (far(taken, known)) setStep({ is: "differ", photo: taken, here: known });
    } else await consider(taken);
  };

  const found = step.is === "confirm" ? step.found : null;
  const options = found?.talukas.length ? found.talukas : TALUKAS.map((x) => x.value);
  const where = found?.taluka ?? pick;
  return (
    <section data-testid="place-photo" aria-label={t("photoPlaceTitle", lang)} className="space-y-3 rounded-2xl bg-white p-4">
      <h3 className="flex items-center gap-2 font-bold"><Icon name="pin" className="h-6 w-6" /> {t("photoPlaceTitle", lang)}</h3>

      {photos.length > 0 && (
        <>
          <ul className="flex flex-wrap gap-2">
            {photos.map((h) => <Thumb key={h.key} blob={h.blob} lang={lang} onRemove={() => letGo(h.key)} />)}
          </ul>
          <p className="text-sm text-muted">{t("photoLater", lang)}</p>
        </>
      )}
      {photos.length < 4 && <PhotoPicker lang={lang} neverPlace={anonymous} onPhoto={addPhoto} />}

      {step.is === "busy" && <p role="status" className="font-semibold text-muted">{t("gpsBusy", lang)}</p>}

      {step.is === "idle" && sure && (
        <div data-testid="place-confirmed" className="space-y-2 rounded-2xl bg-mist p-3">
          <p role="status" className="flex items-center gap-2 font-bold"><Icon name="check" className="h-5 w-5" strokeWidth={3} /> {t("gpsDone", lang)}{extra.taluka ? `: ${t("gpsNear", lang).replace("{taluka}", nameOf(extra.taluka, lang))}` : ""}</p>
          <button type="button" className={pill.outline} onClick={remove}>{t("gpsRemove", lang)}</button>
        </div>
      )}

      {step.is === "idle" && !sure && open && !extra.declined && (
        <div className="space-y-2">
          <p id={`why-${draftId}`} className="text-sm text-muted">{t(anonymous ? "gpsAnonymous" : isPrivate ? "gpsConfidential" : "gpsWhy", lang)}</p>
          {shot && <button type="button" className={`${pill.outline} w-full`} onClick={() => void consider({ source: "PHOTO", ...shot })}><Icon name="camera" /> {t("gpsPhotoPlace", lang)}</button>}
          {step.trouble && <p role="status" data-testid="gps-trouble" className="rounded-2xl bg-ticket px-3 py-2 font-semibold">{t(step.trouble, lang)}</p>}
          <button type="button" aria-describedby={`why-${draftId}`} className={`${pill.sage} min-h-14 w-full`} onClick={measure}><Icon name="pin" className="h-6 w-6" /> {t("useGps", lang)}</button>
          <div className="grid gap-2 min-[400px]:grid-cols-2">
            <button type="button" className={pill.outline} onClick={manual}><Icon name="edit" /> {t("placeByHand", lang)}</button>
            <button type="button" className={pill.outline} onClick={() => { setOpen(false); setExtra(draftId, { declined: true }); }}>{t("noGps", lang)}</button>
          </div>
        </div>
      )}

      {step.is === "differ" && (
        <div role="group" data-testid="place-differ" aria-label={t("gpsDiffer", lang)} className="space-y-2">
          <p className="text-lg font-bold">{t("gpsDiffer", lang)}</p>
          <button type="button" className={`${pill.outline} w-full`} onClick={() => void consider(step.photo)}><Icon name="camera" /> {t("gpsPhotoPlace", lang)}</button>
          <button type="button" className={`${pill.outline} w-full`} onClick={() => void consider(step.here)}><Icon name="pin" /> {t("gpsHerePlace", lang)}</button>
          <button type="button" className={`${pill.outline} w-full`} onClick={manual}><Icon name="edit" /> {t("gpsOther", lang)}</button>
        </div>
      )}

      {step.is === "change" && (
        <div role="group" data-testid="place-change" aria-label={t("gpsChange", lang)} className="space-y-2">
          <p className="text-lg font-bold">{t("gpsChange", lang)}</p>
          <button type="button" className={`${pill.outline} w-full`} onClick={measure}><Icon name="pin" /> {t("gpsAgain", lang)}</button>
          {shot && <button type="button" className={`${pill.outline} w-full`} onClick={() => void consider({ source: "PHOTO", ...shot })}><Icon name="camera" /> {t("gpsPhotoPlace", lang)}</button>}
          <button type="button" className={`${pill.outline} w-full`} onClick={manual}><Icon name="edit" /> {t("gpsOther", lang)}</button>
        </div>
      )}

      {step.is === "taluka" && (
        <div role="group" data-testid="place-taluka" className="space-y-2">
          <p className="text-lg font-bold">{t("gpsOtherTaluka", lang).replace("{a}", nameOf(taluka ?? "", lang)).replace("{b}", nameOf(step.taluka, lang))}</p>
          <div className="grid gap-2 min-[400px]:grid-cols-2">
            <button type="button" className={pill.outline} onClick={() => { setExtra(draftId, { spot: undefined, taluka: undefined }); setStep({ is: "idle" }); }}>{nameOf(taluka ?? "", lang)}</button>
            <button type="button" className={pill.outline} onClick={() => confirm(step.spot, step.taluka, true)}>{nameOf(step.taluka, lang)}</button>
          </div>
        </div>
      )}

      {step.is === "confirm" && (
        <div role="group" data-testid="place-confirm" aria-label={t("gpsAsk", lang)} className="space-y-3">
          <SketchMap lat={step.spot.lat} lng={step.spot.lng} lang={lang} />
          {found?.district === "outside" ? <p role="status" className="rounded-2xl bg-ticket px-3 py-2 font-semibold">{t("gpsOutside", lang)}</p> : (
            <>
              {found?.taluka && <p className="text-lg font-bold">{t("gpsNear", lang).replace("{taluka}", nameOf(found.taluka, lang))}</p>}
              {step.spot.accuracy !== undefined && <p className="text-sm text-muted">{t("gpsAccuracy", lang).replace("{m}", metres(step.spot.accuracy, lang))}</p>}
              {found?.poor && <p role="status" className="rounded-2xl bg-ticket px-3 py-2 font-semibold">{t("gpsPoor", lang)}</p>}
              {!found && <p role="status" className="font-semibold">{t("gpsNoName", lang)}</p>}
              {!found?.taluka && (
                <label className="block font-bold">{t("gpsWhichTaluka", lang)}
                  <select className={`${field} mt-1 font-normal`} value={pick} onChange={(e) => setPick(e.target.value)}>
                    <option value="">{t("chooseTaluka", lang)}</option>
                    {options.map((v) => <option key={v} value={v}>{nameOf(v, lang)}</option>)}
                  </select>
                </label>
              )}
              <p className="text-lg font-bold">{t("gpsAsk", lang)}</p>
              <button type="button" disabled={!where} className={`${pill.forest} min-h-14 w-full`} onClick={() => confirm(step.spot, where)}>{t("gpsYes", lang)}</button>
            </>
          )}
          <div className="grid gap-2 min-[400px]:grid-cols-2">
            <button type="button" className={pill.outline} onClick={() => setStep({ is: "change" })}>{t("gpsChange", lang)}</button>
            <button type="button" className={pill.outline} onClick={manual}>{t("gpsManual", lang)}</button>
            <button type="button" className={`${pill.outline} min-[400px]:col-span-2`} onClick={remove}>{t("gpsRemove", lang)}</button>
          </div>
        </div>
      )}
    </section>
  );
}

export function Thumb({ blob, lang, onRemove, onReplace }: { blob: Blob; lang: Lang; onRemove?: () => void; onReplace?: () => void }) {
  const url = useMemo(() => URL.createObjectURL(blob), [blob]);
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  return (
    <li className="relative">
      {/* eslint-disable-next-line @next/next/no-img-element -- picture on this phone */}
      <img src={url} alt={t("photoAlt", lang)} className="h-24 w-24 rounded-2xl border border-line object-cover" />
      {onReplace && <button type="button" onClick={onReplace} className="block min-h-11 w-24 text-sm font-bold underline underline-offset-4">{t("photoReplace", lang)}</button>}
      {onRemove && <button type="button" aria-label={t("photoRemove", lang)} onClick={onRemove} className="absolute -right-2 -top-2 grid h-11 w-11 place-items-center rounded-full border-2 border-white bg-ink text-white"><Icon name="close" className="h-4 w-4" /></button>}
    </li>
  );
}
