"""Before / after photos: what matches, what looks wrong, what stays unknown.

The result is advice (PLAUSIBLE / NEEDS_REVIEW / MORE_EVIDENCE) with its reasons in plain words. A person accepts or
rejects the evidence; this code never confirms that a repair happened. Everything runs locally on pixels and on the time /
place written in the file by the camera. That metadata can be missing or edited, which is why it can only raise doubts
or support, never prove."""
import io
import math
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Lock

import numpy as np
from PIL import ExifTags, Image, ImageFilter, ImageOps
from scipy.fft import dct, irfft2, rfft2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Category, Grievance, Photo
from app.services.geo import TALUKA_COORDS
from app.services.privacy import hides_place
from app.utils import iso, utcnow

IST = timedelta(hours=5, minutes=30)
SAME_PLACE_M, OTHER_PLACE_M, FAR_FROM_TALUKA_KM = 150, 500, 60
MIN_SHARPNESS, MIN_SIDE = 25.0, 200
OLD_BEFORE = timedelta(days=60)
COMPARE_LIMIT = 60
COPY, CROP, NEAR = 0.985, 0.95, 0.75  # how alike two pictures must be; NEAR only decides whether it is worth looking closer


# ---------- what the file says about itself ----------
def _deg(v, ref: str) -> float:
    d, m, s = (float(x) for x in v)
    return (d + m / 60 + s / 3600) * (-1 if ref in ("S", "W") else 1)


def read_metadata(data: bytes) -> dict:
    """Time (UTC) and position from EXIF. Call it before the picture is re-saved without metadata."""
    out: dict = {"taken_at": None, "lat": None, "lng": None}
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
        sub = exif.get_ifd(ExifTags.IFD.Exif)
        if raw := (sub.get(36867) or sub.get(36868)):
            t = datetime.strptime(str(raw).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
            off = sub.get(36881) or ""
            shift = IST  # cameras in the district write local time
            if len(off) == 6 and off[0] in "+-":
                shift = timedelta(hours=int(off[1:3]), minutes=int(off[4:6])) * (1 if off[0] == "+" else -1)
            out["taken_at"] = t - shift
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
        if gps.get(2) and gps.get(4):
            lat, lng = _deg(gps[2], gps.get(1, "N")), _deg(gps[4], gps.get(3, "E"))
            if -90 <= lat <= 90 and -180 <= lng <= 180 and (lat, lng) != (0.0, 0.0):
                out["lat"], out["lng"] = lat, lng
    except Exception:  # damaged metadata = no metadata
        pass
    return out


def _gray(img: Image.Image, width: int) -> np.ndarray:
    h = max(8, round(img.height * width / img.width))
    return np.asarray(img.convert("L").resize((width, h), Image.Resampling.LANCZOS), dtype=np.float32)


def measure(img: Image.Image) -> dict:
    a = np.asarray(img.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float32)
    low = dct(dct(a, axis=0, norm="ortho"), axis=1, norm="ortho")[:8, :8].flatten()
    bits = low > np.median(low[1:])
    g = _gray(img, 256)
    lap = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return {"phash": f"{int(''.join('1' if b else '0' for b in bits), 2):016x}", "sharpness": round(float(lap.var()), 1), "brightness": round(float(g.mean()), 1)}


def close_hash(a: str, b: str) -> bool:
    """One picture in two sizes."""
    return (int(a, 16) ^ int(b, 16)).bit_count() <= 6


# ---------- comparing pictures ----------
def _corr(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    d = math.sqrt(float((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 1e-6 else 0.0


def _square(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L").resize((96, 96), Image.Resampling.LANCZOS), dtype=np.float32)


class Look:
    """Everything the comparison needs from ONE picture. Making it is the slow part (blurring and scaling the picture 17 times), and a
    stored photo never changes, so it is made once and kept (see `look_at`). Comparing two Looks takes a few milliseconds."""

    def __init__(self, img: Image.Image):
        self.size, self.square = img.size, _square(img)
        W = self.whole = _gray(img.filter(ImageFilter.GaussianBlur(img.width / 160)), 128)
        self.spectrum = rfft2(W, _grid(W.shape[0]))
        # sums over any rectangle in one step
        self.sum1, self.sum2 = (np.pad(np.cumsum(np.cumsum(a, 0), 1), ((1, 0), (1, 0))) for a in (W.astype(np.float64), W.astype(np.float64) ** 2))
        grey, self.parts, scale = img.convert("L"), [], 0.88
        while scale > 0.33:
            w = round(128 * scale)
            h = round(img.height * w / img.width)
            if h >= 20 and (t := _unit(np.asarray(grey.filter(ImageFilter.GaussianBlur(img.width / w * 0.8)).resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32))) is not None:
                self.parts.append(t)
            scale *= 0.94
        self.small = grey.resize((256, max(16, round(img.height * 256 / img.width))), Image.Resampling.LANCZOS)  # enough for any size that is asked for later

    def at(self, w: int, h: int) -> np.ndarray | None:
        """This picture at one exact size, prepared like `parts`."""
        return _unit(np.asarray(self.small.filter(ImageFilter.GaussianBlur(256 / w * 0.8)).resize((w, h), Image.Resampling.LANCZOS), dtype=np.float32))


def _grid(rows: int) -> tuple[int, int]:
    return max(128, 2 ** math.ceil(math.log2(rows))), 128


def _unit(t: np.ndarray) -> np.ndarray | None:
    t = t - t.mean()
    tn = math.sqrt(float((t * t).sum()))
    return t / tn if tn / math.sqrt(t.size) > 10 else None  # a flat wall matches everything: not evidence


def _scores(whole: Look, parts: list[np.ndarray]) -> list[float]:
    """For each part (already scaled): its highest normalised correlation at any position inside `whole`."""
    if not parts:
        return []
    H = whole.whole.shape
    grid = _grid(H[0])
    stack = np.zeros((len(parts), *grid), dtype=np.float32)
    for k, t in enumerate(parts):
        stack[k, : t.shape[0], : t.shape[1]] = t
    out = []
    for t, hit in zip(parts, irfft2(whole.spectrum * np.conj(rfft2(stack)), grid)):
        h, w = t.shape
        s1, s2 = (a[h:, w:] - a[:-h, w:] - a[h:, :-w] + a[:-h, :-w] for a in (whole.sum1, whole.sum2))
        var = np.maximum(s2 - s1 * s1 / t.size, 1e-3)
        out.append(float((hit[: H[0] - h + 1, : H[1] - w + 1] / np.sqrt(var)).max()))
    return out


def _is_cut_from(whole: Look, part: Look) -> bool:
    """Is `part` a piece of `whole`? Three looks, all with the same limit (CROP):
    1. pieces cut on every side, at a fixed list of sizes;
    2. pieces cut only left / right (full height kept) or only top / bottom (full width kept): there the size follows from the
       shape of the two pictures, so it is computed and not searched;
    3. when 1 came close, the sizes in between, because a size that is 3 % wrong already hides a real match."""
    H, W = whole.whole.shape
    parts = [t for t in part.parts if t.shape[0] <= H]
    coarse = _scores(whole, parts)
    if max(coarse, default=0.0) >= CROP:
        return True
    share = (part.size[0] / part.size[1]) / (whole.size[0] / whole.size[1])
    exact = (round(W * share), H) if share < 1 else (W, round(H / share))
    kept = min(share, 1 / share)  # how much of the picture is left
    if 0.25 <= kept <= 0.985 and min(exact) >= 20 and (t := part.at(*exact)) is not None:
        # nearly the whole picture: two honest photos of one spot are also this alike, so the limit of a full copy applies
        if _scores(whole, [t])[0] >= (CROP if kept <= 0.9 else COPY):
            return True
    if max(coarse, default=0.0) < NEAR:
        return False
    w0, ratio = parts[int(np.argmax(coarse))].shape[1], part.size[1] / part.size[0]
    near = [(w, round(w * ratio)) for w in range(w0 - 4, w0 + 5) if w != w0 and w <= 0.9 * W]
    return max(_scores(whole, [t for w, h in near if 20 <= h <= H and (t := part.at(w, h)) is not None]), default=0.0) >= CROP


def same_picture(a: Image.Image | Look, b: Image.Image | Look, pa: str, pb: str) -> str | None:
    """'copy', 'crop' or None."""
    a, b = (x if isinstance(x, Look) else Look(x) for x in (a, b))
    if (int(pa, 16) ^ int(pb, 16)).bit_count() <= 14 and _corr(a.square, b.square) >= COPY:
        return "copy"
    return "crop" if _is_cut_from(a, b) or _is_cut_from(b, a) else None


def mirrored(pid: str) -> tuple[Look, str] | None:
    """The same photo seen in a mirror, with its fingerprint. Turning a picture round is the easiest way to pass off an old one."""
    path = settings.upload_dir / f"{pid}.jpg"
    if not path.is_file():
        return None
    with Image.open(path) as img:
        img = ImageOps.mirror(img.convert("RGB"))
        phash = measure(img)["phash"]
        img.thumbnail((640, 640))
        return Look(img), phash


def _alike(img: Look, phash: str, mirror: tuple[Look, str] | None, other: Look, other_hash: str) -> str | None:
    """'copy', 'crop', 'mirrored' or None."""
    return same_picture(img, other, phash, other_hash) or ("mirrored" if mirror and same_picture(mirror[0], other, mirror[1], other_hash) else None)


_looks: OrderedDict[str, Look] = OrderedDict()  # newest used last; about 0.7 MB each
_looks_lock = Lock()
KEEP_LOOKS = 2 * COMPARE_LIMIT


def look_at(pid: str) -> Look | None:
    """The Look of a stored photo, or None when its file is gone. Photo ids are random and a file is never rewritten."""
    path = settings.upload_dir / f"{pid}.jpg"
    if not path.is_file():
        return None
    with _looks_lock:
        if pid in _looks:
            _looks.move_to_end(pid)
            return _looks[pid]
    with Image.open(path) as img:
        img = img.convert("RGB")
        img.thumbnail((640, 640))
        look = Look(img)
    with _looks_lock:
        _looks[pid] = look
        while len(_looks) > KEEP_LOOKS:
            _looks.popitem(last=False)
    return look


def metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    la, lb = math.radians(a[0]), math.radians(b[0])
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def _change(before: Look, after: Look) -> str:
    a, b = before.square, after.square
    if _corr(a, b) < 0.25:
        return "The two pictures were taken from different angles, so the change cannot be measured"
    diff = np.abs((a - a.mean()) / (a.std() + 1) - (b - b.mean()) / (b.std() + 1))
    cells = diff.reshape(3, 32, 3, 32).mean(axis=(1, 3))
    r, c = divmod(int(cells.argmax()), 3)
    where = f"{('upper', 'middle', 'lower')[r]} {('left', 'centre', 'right')[c]}"
    return f"The view is similar and the {where} part of the picture changed most"


def reused(db: Session, p: Photo) -> str | None:
    """Is this picture the same as, or cut from, any other stored one? Used for the photos of a department's task."""
    img, mirror = look_at(p.id), mirrored(p.id)
    others = db.execute(select(Photo.id, Photo.phash, Photo.grievance_id).where(Photo.id != p.id, Photo.phash.is_not(None)).order_by(Photo.created_at.desc()).limit(COMPARE_LIMIT))
    for pid, phash, gid in others:
        if p.phash and (other := look_at(pid)) and _alike(img, p.phash, mirror, other, phash):
            return "The photo repeats a picture " + ("already in this case" if gid == p.grievance_id else "used in another complaint")
    return None


# ---------- the check ----------
def check(db: Session, g: Grievance) -> dict | None:
    """Compare the newest after photo with the newest before photo and with photos of other cases."""
    photos = list(db.scalars(select(Photo).where(Photo.grievance_id == g.id).order_by(Photo.created_at, Photo.id)))
    after = next((p for p in reversed(photos) if p.kind == "after"), None)
    before = next((p for p in reversed(photos) if p.kind == "before"), None)
    if after is None:
        return None
    matched, suspicious, uncertain, ask = [], [], [], []
    img = look_at(after.id)

    if (after.sharpness or 0) < MIN_SHARPNESS or min(img.size) < MIN_SIDE:
        ask.append("a sharper after photo: this one is too blurred or too small to judge")
    elif not 25 <= (after.brightness or 0) <= 238:
        ask.append("an after photo in better light: this one is too dark or too bright to judge")

    others = [p for p in photos if p.id != after.id]
    others += list(db.scalars(select(Photo).where(Photo.grievance_id != g.id, Photo.phash.is_not(None)).order_by(Photo.created_at.desc()).limit(COMPARE_LIMIT)))
    others = [p for p in others if p.phash is not None and after.phash is not None]
    # plain values for the threads: database rows stay in this one
    mirror = mirrored(after.id) if others else None
    with ThreadPoolExecutor(4) as pool:
        kinds = list(pool.map(lambda x: _alike(img, after.phash, mirror, other, x[1]) if (other := look_at(x[0])) else None, [(p.id, p.phash) for p in others]))
    for p, kind in zip(others, kinds):  # in the same order as always: this case first, then the newest photos
        if not kind:
            continue
        what = "is the same picture as" if kind == "copy" else "is a mirrored copy of" if kind == "mirrored" else "is a cut-out of, or contains,"
        whose = ("the before photo of this case" if p.kind == "before" else "an earlier after photo of this case") if p.grievance_id == g.id else "a photo already used in another complaint"
        suspicious.append(f"The after photo {what} {whose}")
        break

    if before is None:
        ask.append("a before photo of the problem: there is nothing to compare with")
    else:
        b = look_at(before.id)
        if b is not None and not suspicious:
            (uncertain if "different angles" in (text := _change(b, img)) else matched).append(text)
        # the before photo must belong to the complaint too
        if before.lat is not None and g.taluka in TALUKA_COORDS and (km := metres((before.lat, before.lng), TALUKA_COORDS[g.taluka]) / 1000) > FAR_FROM_TALUKA_KM:
            uncertain.append(f"The before photo was taken about {km:.0f} km from {g.taluka}, the place in the complaint")
            ask.append(f"a before photo taken at the reported place in {g.taluka}")
        if before.taken_at and before.taken_at < g.created_at - OLD_BEFORE:
            uncertain.append(f"The before photo was taken on {before.taken_at + IST:%d %b %Y}, long before the complaint was filed")
            ask.append("a recent before photo")
    # time
    if after.taken_at is None:
        uncertain.append("The after photo carries no time")
    elif after.taken_at > utcnow() + timedelta(days=1):
        suspicious.append("The camera time of the after photo is in the future")
    elif after.taken_at < g.created_at - timedelta(hours=1):
        suspicious.append(f"The after photo was taken on {after.taken_at + IST:%d %b %Y}, before the complaint was filed on {g.created_at + IST:%d %b %Y}")
    elif before is not None and before.taken_at and after.taken_at < before.taken_at:
        suspicious.append("The after photo is older than the before photo")
    else:
        matched.append(f"The after photo was taken on {after.taken_at + IST:%d %b %Y %H:%M}, after the complaint")
    # place
    from app.services.place import exact  # local import: place uses the distance above

    place, spot = (after.lat, after.lng) if after.lat is not None else None, exact(g)
    if place and g.taluka in TALUKA_COORDS and (km := metres(place, TALUKA_COORDS[g.taluka]) / 1000) > FAR_FROM_TALUKA_KM:
        suspicious.append(f"The after photo was taken about {km:.0f} km from {g.taluka}")
    elif place and before is not None and before.lat is not None:
        m = metres(place, (before.lat, before.lng))
        if m > OTHER_PLACE_M:
            suspicious.append(f"The two photos were taken about {m / 1000:.1f} km apart")
        elif m > SAME_PLACE_M:
            uncertain.append(f"The two photos were taken about {m:.0f} m apart")
        else:
            matched.append(f"Both photos were taken at the same place (within {max(m, 10):.0f} m)")
    elif place and spot:
        m = metres(place, spot[:2])
        if m - spot[2] > OTHER_PLACE_M:  # the citizen's phone can be wrong or somewhere else: a question, not an accusation
            uncertain.append(f"The after photo was taken about {m / 1000:.1f} km from the place the citizen confirmed: please check the location")
        elif m <= SAME_PLACE_M:
            matched.append(f"The after photo was taken at the place the citizen confirmed (within {max(m, 10):.0f} m)")
        else:
            uncertain.append(f"The after photo was taken about {m:.0f} m from the place the citizen confirmed")
    else:
        uncertain.append("The place cannot be compared: " + ("the after photo carries no position" if not place else "the before photo carries no position"))
    if after.taken_at is None and not any("same place" in m for m in matched) and not suspicious:
        ask.append("a photo taken with location and time switched on, or a second photo from the same spot as the before photo")

    cat = db.get(Category, g.category_id) if g.category_id else None
    hidden = hides_place(g, cat)
    place_words = ", ".join(x for x in (None if hidden else g.locality, g.taluka) if x) or "place not given"
    complaint = {"problem": cat.subcategory if cat else "not classified yet", "place": place_words, "filed_at": iso(g.created_at),
                 "question": f"Do the photos show this problem ({cat.subcategory if cat else 'see the complaint'}) at this place, and is it gone in the after photo? The check cannot see that: please compare them with the complaint."}
    verdict = "NEEDS_REVIEW" if suspicious else "MORE_EVIDENCE" if ask else "PLAUSIBLE"
    return {"verdict": verdict, "matched": matched, "suspicious": suspicious, "uncertain": uncertain, "ask_for": ask, "complaint": complaint, "before": before.id if before else None,
            "after": after.id, "uploaded_by": after.uploaded_by, "checked_at": iso(utcnow()), "decision": None,
            "note": "Automatic comparison. It cannot prove a repair: an officer decides, and the citizen confirms."}
