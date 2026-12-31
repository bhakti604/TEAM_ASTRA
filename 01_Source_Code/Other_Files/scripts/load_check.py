"""Puts realistic work on a TEST server and looks for the data again after a restart. Never point it at a server with real complaints.

  python load_check.py load   http://127.0.0.1:8100 state.json [complaints]
  python load_check.py verify http://127.0.0.1:8100 state.json

`load`: many citizens at once file complaints with photos, while officers read the queue, the maps and the live stream.
Needs ADMIN_USERNAME=load-admin on that server; the test password comes from the variable LOAD_PASSWORD."""
import contextlib
import io
import json
import os
import random
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
from PIL import Image

PLACES = ["Kinwat", "Mahur", "Hadgaon", "Loha", "Bhokar", "Mukhed", "Biloli", "Degloor"]
WORDS = ["Garbage is not collected at {l} in {t} for 3 days", "The streetlight at {l} in {t} has not worked for ten days", "There is a very large pothole on the road at {l} in {t}",
         "The drain at {l} in {t} has been blocked for a week", "{t} येथील {l} मध्ये तीन दिवसांपासून कचरा उचलला नाही"]
AREAS = ["Shivaji Nagar", "Gandhi Chowk", "Bus Stand", "Main Market", "Ganesh Nagar", "Station Road", "Old Bridge", "Post Office"]
PASSWORD = os.environ.get("LOAD_PASSWORD", "")
took: dict[str, list[float]] = {}
errors: list[str] = []
lock = threading.Lock()
CITIZENS, OFFICERS = int(os.environ.get("CITIZENS", "10")), int(os.environ.get("OFFICERS", "4"))  # at the same time


class ServerGone(Exception):
    pass


def call(c, name, method, url, ok=(200, 201), **kw):
    t = time.perf_counter()
    try:
        r = c.request(method, url, **kw)
    except httpx.HTTPError as e:
        with lock:
            errors.append(f"{name}: no answer ({type(e).__name__})")
        raise ServerGone from None
    with lock:
        took.setdefault(name, []).append(time.perf_counter() - t)
        if r.status_code not in ok:
            errors.append(f"{name}: {r.status_code} {r.text[:160]}")
    return r


def picture(seed):
    """About the size of a phone picture: 12 million pixels."""
    rng = np.random.default_rng(seed)
    img = Image.fromarray(rng.integers(0, 255, (30, 40, 3), dtype=np.uint8)).resize((4000, 3000), Image.Resampling.BICUBIC)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


def citizen(base, n, each, photos, seed):
    rnd, made = random.Random(seed + n), []
    with httpx.Client(base_url=base, timeout=120) as c:
        r = call(c, "register", "POST", "/api/auth/register", json={"name": "Load Test", "phone": f"9{seed % 1000:03d}{n:06d}", "password": PASSWORD})
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        for i in range(each):
            text = rnd.choice(WORDS).format(l=rnd.choice(AREAS), t=rnd.choice(PLACES))
            d = call(c, "write a complaint", "POST", "/api/intake/draft", json={"text": text, **({"privacy": "CONFIDENTIAL"} if i % 10 == 9 else {})}).json()
            if not d.get("ready_to_submit"):
                d = call(c, "write a complaint", "POST", "/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "yes"}).json()
            if not d.get("ready_to_submit"):
                continue
            r = call(c, "send a complaint", "POST", "/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"], "different": True})
            if r.status_code != 201:
                continue
            gid = r.json()["grievance"]["id"]
            made.append(gid)
            if i % 4 == 0:
                call(c, "upload a 12 MP photo", "POST", f"/api/me/complaints/{gid}/photos", files={"file": ("a.jpg", rnd.choice(photos), "image/jpeg")})
            call(c, "track", "GET", "/api/me/complaints")
    return made


def admin(base):
    r = httpx.post(base + "/api/auth/officer/login", json={"username": "load-admin", "password": PASSWORD}, timeout=120)
    r.raise_for_status()
    return httpx.Client(base_url=base, timeout=120, headers={"Authorization": f"Bearer {r.json()['token']}"})


def officer(base, stop):
    with contextlib.suppress(ServerGone), admin(base) as c:
        while not stop.is_set():
            for u in ("/api/grievances?limit=100", "/api/officer/summary", "/api/incidents", "/api/map/hotspots", "/api/alerts", "/api/recurring"):
                call(c, "officer reads " + u.split("?")[0], "GET", u)
            stop.wait(2)


def load(base, state, total):
    seed, photos, stop = int(time.time()), [picture(i) for i in range(12)], threading.Event()
    with admin(base) as a:
        for v in ("V2", "V3", "V4"):
            call(a, "activate a policy", "POST", "/api/policy/activate", json={"version": v})
        readers = [threading.Thread(target=officer, args=(base, stop), daemon=True) for _ in range(OFFICERS)]
        for t in readers:
            t.start()
        began, people = time.perf_counter(), max(1, total // 10)
        with ThreadPoolExecutor(CITIZENS) as pool:
            made = [g for x in pool.map(lambda n: citizen(base, n, 10, photos, seed), range(people)) for g in x]
        seconds = time.perf_counter() - began
        # officers add the photo of the finished work: each is compared with the newest others, also mirrored
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda x: call(a, "compare a photo", "POST", f"/api/grievances/{x[1]}/photos", files={"file": ("b.jpg", photos[x[0] % 12], "image/jpeg")}, data={"kind": "after"}), enumerate(made[:12])))
        call(a, "deadline check", "POST", "/api/sla/run")
        stop.set()
        for t in readers:
            t.join()
        g = made[0]
        shots = a.get(f"/api/grievances/{g}/photos").json()
        out = {"complaints": len(made), "example": g, "photo": shots[0]["id"], "photo_bytes": len(a.get(f"/api/grievances/{g}/photos/{shots[0]['id']}").content),
               "listed": len(a.get("/api/grievances?limit=500").json()), "chain": a.get("/api/audit-logs/verify").json()}
    json.dump(out, open(state, "w", encoding="utf-8"))
    print(f"{len(made)} complaints in {seconds:.0f} s by {CITIZENS} citizens at a time, with {OFFICERS} officers reading; {len(errors)} errors")
    for k, v in sorted(took.items(), key=lambda x: -statistics.median(x[1])):
        print(f"  {k:38} {len(v):5} times   middle {statistics.median(v):6.2f} s   slowest {max(v):6.2f} s")
    for e in errors[:10]:
        print("  ERROR", e)
    return 1 if errors or not made else 0


def verify(base, state):
    was = json.load(open(state, encoding="utf-8"))
    with admin(base) as a:
        health = a.get("/api/health").json()
        now = {"example": a.get(f"/api/grievances/{was['example']}").json()["id"], "photo_bytes": len(a.get(f"/api/grievances/{was['example']}/photos/{was['photo']}").content),
               "listed": len(a.get("/api/grievances?limit=500").json()), "chain": a.get("/api/audit-logs/verify").json()["ok"], "policy": a.get("/api/policy").json().get("active")}
        tamper = a.post("/api/ledger/demo-tamper").status_code
        jump = a.post("/api/sla/run?as_of=2030-01-01T00:00:00").status_code
    print("after the restart:", now, "| demo tools:", health.get("demo"), tamper, jump, "| disk attached:", health.get("disk_attached"))
    ok = now["example"] == was["example"] and now["photo_bytes"] == was["photo_bytes"] > 0 and now["listed"] == was["listed"] and now["chain"] and tamper == jump == 403
    return 0 if ok else 1


if __name__ == "__main__":
    what, base, state = sys.argv[1:4]
    try:
        code = load(base, state, int(sys.argv[4]) if len(sys.argv) > 4 else 300) if what == "load" else verify(base, state)
    except (ServerGone, httpx.HTTPError):
        print(f"THE SERVER STOPPED ANSWERING after {len(took.get('send a complaint', []))} complaints. First error: {errors[0] if errors else 'none'}")
        code = 1
    sys.stdout.flush()
    os._exit(code)  # do not wait for the reading threads
