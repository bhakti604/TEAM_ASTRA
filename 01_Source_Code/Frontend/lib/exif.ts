// What a photo says about where it was taken. Read on the phone, before anything is sent.
export interface PhotoPlace { lat: number; lng: number; at?: string }
/** place: a readable position. located: some position is inside, even when it cannot be read. */
export interface PhotoFacts { place: PhotoPlace | null; located: boolean }

const find = (b: Uint8Array, word: string, from = 0): number => {
  const w = Array.from(word, (c) => c.charCodeAt(0));
  outer: for (let i = from; i <= b.length - w.length; i++) {
    for (let k = 0; k < w.length; k++) if (b[i + k] !== w[k]) continue outer;
    return i;
  }
  return -1;
};

/** JPEG ("Exif"), PNG ("eXIf") and WebP ("EXIF") all hold the same TIFF block a few bytes after the word. */
function tiffStart(b: Uint8Array): number {
  for (const word of ["Exif", "eXIf", "EXIF"]) {
    for (let at = find(b, word); at >= 0; at = find(b, word, at + 4)) {
      for (let i = at + 4; i < at + 16; i++) {
        if ((b[i] === 0x49 && b[i + 1] === 0x49 && b[i + 2] === 42 && b[i + 3] === 0) || (b[i] === 0x4d && b[i + 1] === 0x4d && b[i + 2] === 0 && b[i + 3] === 42)) return i;
      }
    }
  }
  return -1;
}

export async function readPhoto(file: Blob): Promise<PhotoFacts> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let located = find(bytes, "GPSLatitude") >= 0; // the text form (XMP)
  const base = tiffStart(bytes);
  if (base < 0) return { place: null, located };
  try {
    const v = new DataView(bytes.buffer, base);
    const le = bytes[base] === 0x49;
    const dir = (at: number) => {
      const tags = new Map<number, { type: number; n: number; at: number }>();
      const n = v.getUint16(at, le);
      for (let i = 0; i < n; i++) {
        const e = at + 2 + i * 12;
        tags.set(v.getUint16(e, le), { type: v.getUint16(e + 2, le), n: v.getUint32(e + 4, le), at: e + 8 });
      }
      return tags;
    };
    const gpsAt = dir(v.getUint32(4, le)).get(0x8825);
    if (!gpsAt) return { place: null, located };
    const gps = dir(v.getUint32(gpsAt.at, le));
    if (gps.has(2) || gps.has(4)) located = true;
    const ratios = (tag: number) => {
      const e = gps.get(tag);
      if (!e || e.n < 3) return null;
      const p = v.getUint32(e.at, le);
      return [0, 1, 2].map((i) => v.getUint32(p + i * 8, le) / v.getUint32(p + i * 8 + 4, le));
    };
    const degrees = (tag: number, minus: string) => {
      const r = ratios(tag);
      const ref = gps.get(tag - 1);
      if (!r || !ref) return NaN;
      const d = r[0] + (r[1] || 0) / 60 + (r[2] || 0) / 3600;
      return String.fromCharCode(v.getUint8(ref.at)) === minus ? -d : d;
    };
    const lat = degrees(2, "S");
    const lng = degrees(4, "W");
    if (!(Math.abs(lat) <= 90 && Math.abs(lng) <= 180) || (lat === 0 && lng === 0)) return { place: null, located };
    let at: string | undefined;
    const time = ratios(7);
    const day = gps.get(29);
    if (time && day && day.n >= 10) {
      const p = v.getUint32(day.at, le);
      const d = String.fromCharCode(...new Uint8Array(bytes.buffer, base + p, 10)).replaceAll(":", "-");
      const x = new Date(`${d}T${time.slice(0, 3).map((n) => String(Math.floor(n)).padStart(2, "0")).join(":")}Z`);
      if (!Number.isNaN(x.getTime())) at = x.toISOString();
    }
    return { place: { lat, lng, at }, located: true };
  } catch {
    return { place: null, located }; // damaged details: the photo is still welcome
  }
}

/** A fresh copy of the picture alone: no position, no time, no phone model. Throws when the file is not a picture. */
export async function cleanPhoto(file: Blob): Promise<Blob> {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, 3000 / Math.max(bmp.width, bmp.height));
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * scale);
  c.height = Math.round(bmp.height * scale);
  const g = c.getContext("2d");
  if (!g) throw new Error("no canvas");
  g.fillStyle = "#fff"; // transparent pictures would turn black
  g.fillRect(0, 0, c.width, c.height);
  g.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close();
  const out = await new Promise<Blob | null>((r) => c.toBlob(r, "image/jpeg", 0.92));
  if (!out) throw new Error("not converted");
  return out;
}
