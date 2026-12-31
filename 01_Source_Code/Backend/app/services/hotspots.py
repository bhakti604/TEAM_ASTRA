"""Recurring problems, told apart from many reports of ONE problem.

Reports with the same category at the same place are put on a time line and grouped into episodes:
  same episode   linked as duplicates, or filed within 14 days of the last report, or while the earlier problem was not yet repaired
  new episode    filed after the earlier one was repaired, and at least 14 days after the last report
Two or more episodes in the window = a pattern. Its possible cause is a hypothesis with alternatives, and an officer
decides whether a preventive inspection is worth it. Sensitive and identity-hiding cases are never used."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Category, Department, Grievance, HistoryCase, Inspection
from app.services import policy
from app.services.actions import ActionError
from app.services.audit_chain import append_audit
from app.services.geo import TALUKA_COORDS
from app.services.privacy import is_protected
from app.services.webhooks import deliver
from app.utils import iso, utcnow

GAP = timedelta(days=14)
WINDOW_DAYS = 365

# category -> (possible cause, other explanations). Written by hand and reviewed; never presented as a finding.
CAUSES = {
    "C001": ("The road base may be weak, or water may be getting under the surface at this spot", ["Heavy traffic", "Each repair filled only the surface"]),
    "C003": ("The pipe may be worn out or the pressure too high in this section, so it breaks again after each repair", ["A weak joint from an earlier repair", "Digging work nearby", "Two different pipes in the same area"]),
    "C004": ("The supply line or valve timing for this area may not be enough", ["Seasonal shortage", "An illegal connection"]),
    "C006": ("The collection route or bin size may not fit this area", ["Missed trips on single days", "Waste brought from elsewhere"]),
    "C008": ("The drain may be too small or blocked further down the line", ["Waste thrown into the drain", "Heavy rain"]),
    "C009": ("The cable or control box of this street may be faulty, not only the lamp", ["Lamps at the end of their life", "Damage by weather"]),
}
# (categories, possible common cause): different problems at one place that may belong together
FAMILIES = [({"C003", "C001"}, "Leaking water may be washing out the road base: check the pipe before the road is repaired again"),
            ({"C008", "C001"}, "Water from the blocked drain may be damaging the road"),
            ({"C008", "C007"}, "Dumped waste may be blocking the drain"),
            ({"C003", "C004"}, "Water lost through the leak may explain the shortage")]


@dataclass
class Report:
    id: str
    category_id: str
    taluka: str
    locality: str
    at: datetime
    repaired_at: datetime | None
    incident_id: str | None = None
    live: bool = False


def _reports(db: Session, now: datetime, days: int) -> list[Report]:
    since = now - timedelta(days=days)
    out = [Report(h.grievance_id, h.category_id, h.taluka, h.locality, datetime.combine(h.submission_date, time()),
                  datetime.combine(h.resolution_date, time()) if h.resolution_date else None)
           for h in db.scalars(select(HistoryCase).where(HistoryCase.sensitive.is_(False), HistoryCase.identity_hiding.is_(False)))]
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    out += [Report(g.id, g.category_id, g.taluka, g.locality, g.created_at, g.resolved_at, g.incident_id, True)
            for g in db.scalars(select(Grievance).where(Grievance.category_id.is_not(None), Grievance.taluka.is_not(None), Grievance.locality.is_not(None)))
            if not is_protected(g, cats.get(g.category_id))]
    return [r for r in out if since <= r.at <= now and not ((c := cats.get(r.category_id)) is None or c.sensitive or c.identity_hiding)]


def episodes(reports: list[Report]) -> list[list[Report]]:
    out: list[list[Report]] = []
    for r in sorted(reports, key=lambda x: (x.at, x.id)):
        last = out[-1] if out else None
        if last is None:
            out.append([r])
            continue
        linked = r.incident_id is not None and any(m.incident_id == r.incident_id for m in last)
        repaired = all(m.repaired_at is not None and m.repaired_at <= r.at for m in last)
        if linked or not repaired or r.at - max(m.at for m in last) < GAP:
            last.append(r)
        else:
            out.append([r])
    return out


def _day(d: datetime) -> str:
    return f"{d.day} {d:%b %Y}"


def _evidence(eps: list[list[Report]], gaps: list[int], locality: str) -> list[str]:
    """The facts behind the pattern, each with its complaint numbers and dates."""
    out = []
    for n, e in enumerate(eps):
        ids = ", ".join(m.id for m in e[:4]) + (f" and {len(e) - 4} more" if len(e) > 4 else "")
        repaired = f"repaired {_day(max(m.repaired_at for m in e))}" if all(m.repaired_at for m in e) else "not repaired yet"
        out.append((f"{gaps[n - 1]} days after the last report it came back: " if n else "") + f"reported {_day(e[0].at)} in {locality} ({ids}), {repaired}")
    return out


def _confidence(eps: list[list[Report]], related: list[dict], finding: str | None) -> dict:
    """Two different questions: does it really keep coming back, and do we know why? The second is never 'high' without an inspection."""
    n, why = len(eps), []
    pattern = "high" if n >= 4 else "medium" if n == 3 else "low"
    why.append(f"{n} separate problems, each after a repair" if n > 2 else "Only 2 separate problems: this can be chance")
    if related:
        why.append("Another kind of problem at the same place fits the possible cause: " + ", ".join(r["category"] for r in related))
    why.append("An inspection found: " + finding if finding else "Nobody has inspected the place for this cause yet")
    why.append("Only the area name is known, not the exact spot")
    return {"pattern": pattern, "cause": "high" if finding else "medium" if related and n >= 3 else "low", "why": why}


def _groups(db: Session, now: datetime, days: int) -> dict[tuple, list[Report]]:
    groups: dict[tuple, list[Report]] = defaultdict(list)
    for r in _reports(db, now, days):
        groups[(r.category_id, r.taluka, r.locality.strip().lower())].append(r)
    return groups


def patterns(db: Session, now: datetime | None = None, days: int = WINDOW_DAYS, *, category_id: str | None = None, taluka: str | None = None) -> dict:
    now = now or utcnow()
    groups, pack = _groups(db, now, days), policy.active(db)
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    decided = {i.pattern_key: i for i in db.scalars(select(Inspection))}
    at_place: dict[tuple, dict[str, list[Report]]] = defaultdict(dict)
    for (cid, tal, loc), rs in groups.items():
        at_place[(tal, loc)][cid] = rs
    recurring, single = [], []
    for (cid, tal, loc), rs in groups.items():
        if (category_id and cid != category_id) or (taluka and tal != taluka):
            continue
        eps = episodes(rs)
        eff = pack.effective(cid, tal)
        base = {"category_id": cid, "category": cats[cid].subcategory, "taluka": tal, "locality": rs[0].locality, "days": days, "reports": len(rs), "separate_problems": len(eps),
                "department_id": eff.department_id, "department": pack.departments[eff.department_id],
                "episodes": [{"from": iso(e[0].at), "to": iso(max(m.at for m in e)), "reports": len(e), "ids": [m.id for m in e],
                              "repaired_at": iso(max(m.repaired_at for m in e)) if all(m.repaired_at for m in e) else None} for e in eps]}
        if len(eps) < 2:
            if len(rs) >= 3:
                single.append({**base, "why": f"{len(rs)} reports, but all while the first problem was still open or within {GAP.days} days: counted as one problem, not a recurring one"})
            continue
        gaps = [(b[0].at - max(m.at for m in a)).days for a, b in zip(eps, eps[1:])]
        cause, other = CAUSES.get(cid, ("The repairs may have treated the result and not the cause", ["Separate faults that happened by chance"]))
        related = []
        for family, text in FAMILIES:
            for c2 in family - {cid} if cid in family else ():
                if near := at_place[(tal, loc)].get(c2):
                    related.append({"category_id": c2, "category": cats[c2].subcategory, "ids": [r.id for r in near][:10], "dates": [iso(r.at) for r in near][:10], "possible_link": text})
        key = f"{cid}|{tal}|{loc}|{len(eps)}"
        insp = decided.get(key)
        # what an earlier inspection of the same place found still counts when the problem comes back once more
        found = next((i.finding for k, i in decided.items() if i.finding and k.rsplit("|", 1)[0] == key.rsplit("|", 1)[0]), None)
        recurring.append({**base, "key": key, "gaps_days": gaps, "live": any(r.live for r in rs), "strength": "strong" if len(eps) >= 4 else "medium" if len(eps) == 3 else "weak",
                          "evidence": _evidence(eps, gaps, rs[0].locality), "confidence": _confidence(eps, related, found),
                          "possible_cause": cause, "other_explanations": other, "related": related,
                          "uncertainty": f"Based on {len(eps)} separate problems with the same category and area name. The exact spot is not known, so they may be different places in {rs[0].locality}. "
                                         "This is a possibility to check, not a confirmed cause.",
                          "suggestion": f"Preventive inspection by {pack.departments[eff.department_id]}", "inspection": _view(insp) if insp else None})
    recurring.sort(key=lambda p: (-p["live"], -p["separate_problems"], p["key"]))
    single.sort(key=lambda p: -p["reports"])
    return {"as_of": iso(now), "days": days, "recurring": recurring, "areas": areas(recurring), "one_problem_many_reports": single,
            "rule": f"A new problem starts only after the earlier one was repaired and at least {GAP.days} days passed. Protected cases are left out."}


def areas(recurring: list[dict]) -> list[dict]:
    """Geographic view: places where things keep coming back, over all categories. The position is the taluka centre, not the spot."""
    out: dict[tuple, dict] = {}
    for p in recurring:
        a = out.setdefault((p["taluka"], p["locality"].lower()), {"taluka": p["taluka"], "locality": p["locality"], "patterns": 0, "separate_problems": 0, "reports": 0, "categories": [], "last": "",
                                                                  "lat": TALUKA_COORDS.get(p["taluka"], (None, None))[0], "lng": TALUKA_COORDS.get(p["taluka"], (None, None))[1]})
        a["patterns"] += 1
        a["separate_problems"] += p["separate_problems"]
        a["reports"] += p["reports"]
        a["categories"].append(p["category"])
        a["last"] = max(a["last"], p["episodes"][-1]["to"])
    return sorted(out.values(), key=lambda a: (-a["separate_problems"], -a["reports"], a["taluka"], a["locality"]))


def for_case(db: Session, g: Grievance, days: int = WINDOW_DAYS) -> dict:
    """Is this complaint a new problem after an earlier repair, or one more report of the same problem? With the earlier cases."""
    none = {"recurrence": False, "earlier": [], "same_problem": []}
    cat = db.get(Category, g.category_id) if g.category_id else None
    if cat is None or not g.taluka or not g.locality or is_protected(g, cat):
        return none
    rs = _groups(db, max(utcnow(), g.created_at), days).get((g.category_id, g.taluka, g.locality.strip().lower()), [])
    eps = episodes(rs)
    mine = next((i for i, e in enumerate(eps) if any(m.id == g.id for m in e)), None)
    if mine is None:
        return none
    earlier = [{"from": iso(e[0].at), "to": iso(max(m.at for m in e)), "ids": [m.id for m in e], "repaired_at": iso(max(m.repaired_at for m in e))} for e in eps[:mine]]
    return {"recurrence": mine > 0, "number": mine + 1, "earlier": earlier, "same_problem": [m.id for m in eps[mine] if m.id != g.id],
            "days_since_repair": (eps[mine][0].at - max(m.repaired_at for m in eps[mine - 1])).days if mine else None,
            "note": "Same kind of problem in the same area, after an earlier repair. The exact spot is not known, so it may be another place nearby."}


def _view(i: Inspection) -> dict:
    return {"id": i.id, "status": i.status, "note": i.note, "finding": i.finding, "decided_by": i.decided_by, "due_at": iso(i.due_at), "at": iso(i.created_at),
            "department_id": i.department_id, "taluka": i.taluka, "locality": i.locality, "hypothesis": i.hypothesis, "case_ids": i.case_ids}


def decide(db: Session, key: str, approve: bool, note: str, by: str, allowed_dept: str | None) -> dict:
    """An officer approves or rejects the inspection. Nothing is sent before that."""
    p = next((p for p in patterns(db)["recurring"] if p["key"] == key), None)
    if p is None:
        raise ActionError(404, "This pattern has changed or no longer exists. Please reload")
    if allowed_dept and p["department_id"] != allowed_dept:
        raise ActionError(403, f"This pattern belongs to {p['department']}")
    if p["inspection"]:
        raise ActionError(409, f"Already {p['inspection']['status'].lower()} by {p['inspection']['decided_by']}")
    ids = [i for e in p["episodes"] for i in e["ids"]]
    insp = Inspection(pattern_key=key, department_id=p["department_id"], taluka=p["taluka"], locality=p["locality"], hypothesis=p["possible_cause"], case_ids=ids,
                      status="APPROVED" if approve else "REJECTED", note=note or None, decided_by=by, due_at=utcnow() + timedelta(days=7) if approve else None)
    db.add(insp)
    db.flush()
    if approve:
        deliver(db, db.get(Department, p["department_id"]).mock_webhook_id, {
            "event": "PREVENTIVE_INSPECTION", "inspection_id": insp.id, "category_id": p["category_id"], "taluka": p["taluka"], "locality": p["locality"], "due_at": iso(insp.due_at),
            "message": f"Please inspect: {p['separate_problems']} separate problems here. Possible cause, not confirmed: {p['possible_cause']}", "related_grievances": ids[:30]})
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="decide_inspection", record_id=f"INSP-{insp.id}",
                 summary=f"{insp.status}: preventive inspection for {p['category']} in {p['locality']}, {p['taluka']}. {note}"[:500])
    return _view(insp)
