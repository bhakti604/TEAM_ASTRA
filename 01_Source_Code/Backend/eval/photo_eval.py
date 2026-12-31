"""How well does the photo check recognise reused and cropped pictures, and how often is it wrong?

    cd backend && python -m eval.photo_eval            # prints the table and writes eval/photo_check.json

DATASET (made here from fixed seeds, so everyone gets the same pictures; NO real photos are used)
  40 originals, 960 x 720, 10 of each kind: "street" (blocks and poles), "soft" (large smooth shapes, little detail), "rough"
  (natural-looking texture: strong large shapes, weak fine detail) and "rows" (repeating walls / paving, the hardest for a comparison).
  From each original, saved again as JPEG with quality 60-90 like a messenger app does:
    same file again, resized 50-90 %, cut left, cut right, cut both sides (20-55 % of the width removed, full height kept),
    slim side cut (6-12 % removed), cut top / bottom, ordinary crop (45-85 % of both sides), side cut AND resized
    very narrow side piece (62-75 % of the width removed)
  Changed copies the check was NOT built for (reported as they are, outside the totals): turned by 3 degrees, squeezed by 15 %
  Pairs that must NOT be reported:
    different scenes (every original with 12 others), different scenes with a different picture shape,
    honest repair: same spot, new sensor noise, the hole is gone; the camera moved a little / came closer / is a phone with a wider picture
SEEDS: the check was adjusted while looking at seed set A. Set B was made afterwards and only used to measure.
COMPARED WITH the check before the side-cut improvement (kept below as `previous`)."""
import io
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.services import evidence as ev

W, H, KINDS, EACH = 960, 720, ("street", "soft", "rough", "rows"), 10
NOT_BUILT_FOR = ("turned by 3 degrees", "squeezed by 15 %")


def original(kind: str, seed: int, hole: bool = False, shift: int = 0) -> Image.Image:
    rng = np.random.default_rng(seed)
    big = (W + 80, H)
    if kind == "rough":
        f = np.fft.rfft2(rng.normal(size=(H, W + 80)))
        fy, fx = np.fft.fftfreq(H)[:, None], np.fft.rfftfreq(W + 80)[None]
        a = np.fft.irfft2(f / np.maximum(np.hypot(fy, fx), 1 / W) ** 1.3, (H, W + 80))
        a = (a - a.min()) / (a.max() - a.min()) * 255
        img = Image.fromarray(np.stack([a, a * 0.9, a * 0.75], 2).astype(np.uint8))
    elif kind == "soft":
        img = Image.fromarray(rng.integers(30, 225, (5, 7, 3), dtype=np.uint8)).resize(big, Image.Resampling.BICUBIC)
    else:
        img = Image.fromarray(rng.integers(0, 255, (24, 32, 3), dtype=np.uint8) if kind == "street" else rng.integers(90, 200, (6, 8, 3), dtype=np.uint8)).resize(big, Image.Resampling.BICUBIC)
        d = ImageDraw.Draw(img)
        if kind == "street":
            for x in rng.integers(0, W, 14):
                d.rectangle([int(x), 40, int(x) + 18, 300], fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
        else:
            step, c = int(rng.integers(50, 90)), tuple(int(v) for v in rng.integers(0, 80, 3))
            for y in range(0, H, step):
                d.line([0, y, big[0], y], fill=c, width=6)
                for x in range((y // step % 2) * step // 2, big[0], step):
                    d.line([x, y, x, y + step], fill=c, width=6)
    if hole:
        x, y, r = (int(rng.integers(a, b)) for a, b in ((300, 600), (300, 520), (60, 140)))
        ImageDraw.Draw(img).ellipse([x - r, y - r * 0.7, x + r, y + r * 0.7], fill=(18, 14, 12))
    a = np.asarray(img.crop((shift, 0, W + shift, H)), dtype=np.float32) + np.random.default_rng(seed * 7 + shift + hole).normal(0, 6, (H, W, 3))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def saved(img: Image.Image, quality: int) -> Image.Image:
    """What the server works with: a JPEG, reduced to at most 640 pixels for the comparison."""
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality)
    img = Image.open(io.BytesIO(out.getvalue())).convert("RGB")
    img.thumbnail((640, 640))
    return img


def copies(img: Image.Image, rng) -> dict[str, Image.Image]:
    cut = lambda a, b: int(W * rng.uniform(a, b))  # noqa: E731
    f, g, c = rng.uniform(0.45, 0.85), rng.uniform(0.5, 0.9), cut(0.2, 0.55)
    w, h, both, top = int(W * f), int(H * f), cut(0.2, 0.55), int(H * rng.uniform(0.2, 0.5))
    x, y, l = int(rng.integers(0, W - w)), int(rng.integers(0, H - h)), int(both * rng.uniform(0.3, 0.7))
    side = img.crop((c, 0, W, H))
    return {"same file again": img, "resized": img.resize((int(W * g), int(H * g))), "cut on the left": side, "cut on the right": img.crop((0, 0, W - cut(0.2, 0.55), H)),
            "cut on both sides": img.crop((l, 0, W - both + l, H)), "slim side cut": img.crop((cut(0.06, 0.12), 0, W, H)),
            "cut top or bottom": img.crop((0, top, W, H) if rng.random() < 0.5 else (0, 0, W, H - top)), "ordinary crop": img.crop((x, y, x + w, y + h)),
            "very narrow side piece": img.crop((cut(0.62, 0.75), 0, W, H)), "mirrored": img.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
            "turned by 3 degrees": img.rotate(3, Image.Resampling.BICUBIC).crop((40, 40, W - 40, H - 40)), "squeezed by 15 %": img.resize((int(W * 0.85), H)),
            "side cut and resized": side.resize((int(side.width * g), int(H * g)))}


def previous(a: ev.Look, b: ev.Look, pa: str, pb: str) -> str | None:
    """The check as it was: a fixed list of sizes, and pieces with the full height were skipped."""
    if (int(pa, 16) ^ int(pb, 16)).bit_count() <= 14 and ev._corr(a.square, b.square) >= 0.985:
        return "copy"
    best = max(max(ev._scores(x, [t for t in y.parts if t.shape[0] < x.whole.shape[0]]), default=0.0) for x, y in ((a, b), (b, a)))
    return "crop" if best >= 0.95 else None


def one(job: tuple) -> tuple:
    """All pictures that belong to one original. Runs in its own process."""
    kind, seed = job
    rng, prep = np.random.default_rng(seed + 5), []

    def look(img, q=None):
        img = saved(img, q or int(rng.integers(60, 91)))
        t = time.perf_counter()
        turned = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        out = ev.Look(img), ev.measure(img)["phash"], (ev.Look(turned), ev.measure(turned)["phash"])
        prep.append(time.perf_counter() - t)
        return out

    img = original(kind, seed, hole=True)
    base, cs = look(img, 88), copies(img, rng)
    rows = [(name, *judge(base, look(c))) for name, c in cs.items()]
    after = original(kind, seed, shift=int(rng.integers(12, 60)))
    z = rng.uniform(0.03, 0.12)
    for name, pic in (("moved a little", after), ("came closer", after.crop((int(W * z), int(H * z), int(W * (1 - z)), int(H * (1 - z))))), ("wider phone picture", after.crop((0, 90, W, 630)))):
        rows.append((f"honest repair, {name}", *judge(base, look(pic))))
    return kind, base, look(cs["cut on the left"]), rows, prep


def judge(x, y) -> tuple:
    t0 = time.perf_counter()
    old = previous(x[0], y[0], x[1], y[1]) is not None
    t1 = time.perf_counter()
    new = ev._alike(y[0], y[1], y[2], x[0], x[1]) is not None  # y is the new photo, as in evidence.check
    return old, new, t1 - t0, time.perf_counter() - t1


def measure_set(first_seed: int) -> dict:
    with ProcessPoolExecutor(4) as pool:
        made = list(pool.map(one, [(kind, first_seed + 1000 * k + i) for k, kind in enumerate(KINDS) for i in range(EACH)], chunksize=5))
    rng, rows = np.random.default_rng(first_seed), [(k, *r) for k, _, _, rs, _ in made for r in rs]
    for i, m in enumerate(made):
        others = [x for x in range(len(made)) if x != i]
        rows += [(m[0], "different scene", *judge(m[1], made[j][1])) for j in rng.choice(others, 8, replace=False)]
        rows.append((m[0], "different scene, other shape", *judge(m[1], made[rng.choice(others)][2])))
    table: dict[str, dict] = {}
    for kind, name, old, new, _, _ in rows:
        r = table.setdefault(name, {"expect": "not built for" if name in NOT_BUILT_FOR else "nothing" if name.startswith(("honest", "different")) else "found", "pairs": 0, "previous": 0, "now": 0, "now_by_kind": {}})
        r["pairs"], r["previous"], r["now"] = r["pairs"] + 1, r["previous"] + old, r["now"] + new
        r["now_by_kind"][kind] = r["now_by_kind"].get(kind, 0) + new
    prep = [t for m in made for t in m[4]]
    return {"images": len(prep), "pairs": len(rows), "table": table,
            **{f"{lab}_{what}": sum((r["pairs"] - r[lab]) if exp == "found" else r[lab] for r in table.values() if r["expect"] == exp)
               for lab in ("previous", "now") for what, exp in (("false_negatives", "found"), ("false_positives", "nothing"))},
            "prepare_ms_per_photo": round(1000 * float(np.median(prep)), 1),
            "compare_ms_per_pair": {"previous": round(1000 * float(np.mean([r[4] for r in rows])), 2), "now": round(1000 * float(np.mean([r[5] for r in rows])), 2)}}


def main() -> dict:
    out = {"sets": {"A (used while adjusting)": measure_set(1000), "B (made afterwards)": measure_set(700_000)}, "note": "Generated pictures, no real photos."}
    for label, s in out["sets"].items():
        print(f"\nSet {label}: {s['images']} images, {s['pairs']} pairs\n{'':34}{'pairs':>6}{'before':>8}{'now':>6}   expected")
        for name, r in s["table"].items():
            print(f"{name:34}{r['pairs']:>6}{r['previous']:>8}{r['now']:>6}   {r['expect']:14}{'' if r['now'] in (0, r['pairs']) else r['now_by_kind']}")
        print({k: v for k, v in s.items() if k != "table"})
    # not in results/: the Eval page shows the newest file there
    (Path(__file__).parent / "photo_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    main()
