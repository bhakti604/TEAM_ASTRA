"""Measure the three improvements on labelled, invented messages: splitting, jurisdiction, grouping.

    python -m eval.scenario_eval            # offline rules (no key needed)
    python -m eval.scenario_eval --live     # refuses to run without GOOGLE_API_KEY: offline results are never shown as live ones

Everything goes through the citizen's own API on a throwaway database. The labels are in eval/scenario_cases.json. `null` means that a person could
not decide either: the right answer is a question (places) or a suggestion to an officer (pairs), never an automatic decision."""
import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--cases", default="scenario_cases.json", help="a file in eval/")
    args = ap.parse_args()
    live = args.live
    tmp = Path(tempfile.mkdtemp(prefix="pratisaad-eval-"))
    os.environ.update(DATABASE_URL=f"sqlite:///{(tmp / 'e.db').as_posix()}", UPLOAD_DIR=str(tmp / "up"), RATE_LIMITS_ENABLED="false", SLA_WATCHER_ENABLED="false", LANGFUSE_ENABLED="false", SLA_MODEL_DIR=str(tmp / "ml"), IDENTITY_KEY="eval")
    if not live:
        os.environ["GOOGLE_API_KEY"] = ""
    from datetime import timedelta

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db.models import Grievance
    from app.db.session import SessionLocal
    from app.main import app
    from app.services.llm import gemini_key_missing

    if live and gemini_key_missing():
        print("GOOGLE_API_KEY is not set: there is nothing live to measure.", file=sys.stderr)
        return 2
    cases, ms, misses = json.loads((HERE / args.cases).read_text(encoding="utf-8")), [], []
    with TestClient(app) as c:
        def citizen(n):
            return {"Authorization": "Bearer " + c.post("/api/auth/register", json={"name": "Eval Person", "phone": f"98000001{n:02d}", "password": "eval-only-password"}).json()["token"]}

        one, two = citizen(1), citizen(2)

        def send(h, **body):
            t = time.perf_counter()
            r = c.post("/api/intake/draft", json=body, headers=h).json()
            ms.append((time.perf_counter() - t) * 1000)
            return r

        def drop(h, d):
            if d.get("draft_id"):
                c.delete(f"/api/intake/drafts/{d['draft_id']}", headers=h)

        # 1 several problems in one message
        ok = routed = routes = leaks = 0
        for x in cases["issues"]:
            d = send(one, text=x["t"])
            view = d.get("issues")
            got = (view or {}).get("relationship") if view else d.get("relationship")
            good = got in x["r"]
            ok += good
            if not good:
                misses.append(("issues", x["t"], x["r"], got))
            if x["d"]:
                have = [i["department_id"] for i in (view or {"issues": []})["issues"]]
                for want in filter(None, x["d"]):
                    routes += 1
                    routed += want in have
                    if want not in have:
                        misses.append(("routing", x["t"], want, have))
            if view and got == "mixed":
                secret = [w for i in view["issues"] if i["sensitive"] for w in i["description"].lower().split() if len(w) > 4]
                kept = cases_words(x["t"])
                for i in view["issues"]:
                    if not i["sensitive"] and (kept & set(i["description"].lower().split())):
                        leaks += 1
                        misses.append(("PRIVACY", x["t"], secret, i["description"]))
            drop(one, d)
        n = len(cases["issues"])
        out = {"mode": "live" if live else "offline", "issues": {"cases": n, "relationship_right": ok, "accuracy": round(ok / n, 3), "departments_right": routed, "departments": routes, "privacy_leaks": leaks}}

        # 2 the district
        table = {True: [0, 0], False: [0, 0], None: [0, 0]}
        for x in cases["places"]:
            d = send(one, text=x["t"])
            got = False if d.get("outside") else True if (d.get("draft") or {}).get("taluka") else None
            table[x["in"]][1] += 1
            table[x["in"]][0] += got is x["in"]
            if got is not x["in"]:
                misses.append(("place", x["t"], x["in"], got))
            drop(one, d)
        out["jurisdiction"] = {k: f"{a}/{b}" for k, (a, b) in zip(("inside_accepted", "outside_refused", "unclear_asked"), table.values())}

        # 3 one incident or two
        def file(h, text):
            d = send(h, text=text)
            for _ in range(5):
                if d["ready_to_submit"] or not d.get("asking"):
                    break
                d = send(h, draft_id=d["draft_id"], answer={"danger": "No", "duration": "2 days", "taluka": "I don't know", "location": "I don't know", "problem": "Not collected"}.get(d["asking"], "Yes"))
            r = c.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}, headers=h)
            return r.json()["grievance"]["id"] if r.status_code == 201 else None

        tp = fp = fn = tn = asked = undecided = unfiled = 0
        for x in cases["pairs"]:
            a, b = file(one, x["a"]), file(two, x["b"])
            if not a or not b:
                unfiled += 1
                misses.append(("pair not filed", x["a"], x["b"], None))
                continue
            with SessionLocal() as s:
                ga, gb = s.get(Grievance, a), s.get(Grievance, b)
                joined = bool(ga.incident_id and ga.incident_id == gb.incident_id)
                hint = any(y["grievance_id"] == a for y in gb.duplicate_suggestions or [])
                for g in s.scalars(select(Grievance)):  # the next pair starts with nothing open
                    g.created_at -= timedelta(days=400)
                s.commit()
            if x["same"] is None:
                undecided += 1
                asked += hint and not joined
                if not hint or joined:
                    misses.append(("pair unclear", x["a"], x["b"], "joined" if joined else "nothing"))
                continue
            tp, fp, fn, tn = tp + (joined and x["same"]), fp + (joined and not x["same"]), fn + (not joined and x["same"]), tn + (not joined and not x["same"])
            if joined != x["same"]:
                misses.append(("pair", x["a"], x["b"], "joined" if joined else "suggested" if hint else "separate"))
        out["grouping"] = {"pairs": tp + fp + fn + tn, "right_merges": tp, "wrong_merges": fp, "missed_matches": fn, "right_separate": tn, "precision": round(tp / (tp + fp), 3) if tp + fp else None, "recall": round(tp / (tp + fn), 3) if tp + fn else None,
                           "unclear_sent_to_officer": f"{asked}/{undecided}", "not_filed": unfiled}
    ms.sort()
    out["reply_ms"] = {"messages": len(ms), "median": round(statistics.median(ms)), "p95": round(ms[int(len(ms) * 0.95) - 1])}
    print(json.dumps(out, indent=1))
    for m in misses:
        print("MISS", m)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"{Path(args.cases).stem}_{out['mode']}.json").write_text(json.dumps({**out, "misses": misses}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


def cases_words(text: str) -> set[str]:
    """Words of the private matter that may never appear in the ordinary part."""
    words = {"beats", "wife", "girls", "teasing", "follows", "man", "bribe", "clerk", "demanded", "लड़कियों", "छेड़छाड़", "आदमी", "मुलींची", "छेड", "माणूस", "ladkiyon", "chhedta", "aadmi", "neighbour", "boys"}
    return words & {w.strip(".,").lower() for w in text.split()}


if __name__ == "__main__":
    raise SystemExit(main())
