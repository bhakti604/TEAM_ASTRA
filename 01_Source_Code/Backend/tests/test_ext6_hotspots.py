"""Extension 6: one incident with many reports is not a recurring problem."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.api.auth import require_officer
from app.db.models import Alert, Grievance, WebhookEvent
from app.db.session import SessionLocal
from app.main import app
from app.services import hotspots
from app.services.access import Who
from app.utils import utcnow

pytestmark = pytest.mark.usefixtures("own_db")


def leak(client, days_ago, repaired_after=None, *, place="Testnagar", cat="C003", taluka="Loha", incident=None):
    gid = client.post("/api/grievances", json={"raw_text": "Water leak", "category_id": cat, "confidence": 0.95, "taluka": taluka, "locality": place}).json()["id"]
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        g.created_at = utcnow() - timedelta(days=days_ago)
        if repaired_after is not None:
            g.resolved_at, g.status = g.created_at + timedelta(days=repaired_after), "CLOSED"
        db.commit()
    return gid


def at(client, place, cat="C003"):
    r = client.get("/api/recurring", params={"taluka": "Loha", "category_id": cat}).json()
    f = lambda k: next((p for p in r[k] if p["locality"].lower() == place.lower()), None)
    return f("recurring"), f("one_problem_many_reports")


def test_demo_check_one_leak_reported_often_vs_leaks_months_apart(client):
    one = [leak(client, d, place="Ekganj") for d in (6, 5, 5, 3, 1)]
    rec, single = at(client, "Ekganj")
    assert rec is None and single["reports"] == 5 and single["separate_problems"] == 1 and set(single["episodes"][0]["ids"]) == set(one)

    many = [leak(client, 300, 4, place="Tinganj"), leak(client, 180, 5, place="Tinganj"), leak(client, 2, place="Tinganj")]
    rec, single = at(client, "Tinganj")
    assert single is None and rec["separate_problems"] == 3
    assert [e["ids"] for e in rec["episodes"]] == [[i] for i in many]
    assert all(e["from"] for e in rec["episodes"]) and rec["gaps_days"] == [120, 178] and rec["locality"] == "Tinganj"
    assert "not a confirmed cause" in rec["uncertainty"] and rec["other_explanations"] and " may " in rec["possible_cause"]
    assert "Preventive inspection" in rec["suggestion"] and rec["inspection"] is None


def test_unrepaired_or_soon_after_is_the_same_problem(client):
    leak(client, 200, place="Openganj")  # never repaired
    leak(client, 5, place="Openganj")
    leak(client, 40, 2, place="Soonganj")  # repaired, reported again within 14 days
    leak(client, 30, 2, place="Soonganj")
    assert at(client, "Openganj")[0] is None and at(client, "Soonganj")[0] is None


def test_related_problems_at_the_same_place_are_shown_as_a_possibility(client):
    leak(client, 100, 3, place="Jodganj")
    leak(client, 5, place="Jodganj")
    road = leak(client, 50, 3, place="Jodganj", cat="C001")
    rel = at(client, "Jodganj")[0]["related"]
    assert rel[0]["category_id"] == "C001" and rel[0]["ids"] == [road] and rel[0]["dates"] and " may " in rel[0]["possible_link"]


def test_an_officer_decides_about_the_inspection(client):
    leak(client, 100, 3, place="Karganj")
    leak(client, 5, place="Karganj")
    p = at(client, "Karganj")[0]

    def sent():
        with SessionLocal() as db:
            return [e for e in db.scalars(select(WebhookEvent)) if e.payload.get("event") == "PREVENTIVE_INSPECTION" and e.payload["locality"] == "Karganj"]

    assert not sent()  # a suggestion alone sends nothing
    old = app.dependency_overrides[require_officer]
    app.dependency_overrides[require_officer] = lambda: Who(username="other", name="Other", department_id="D009")
    assert client.post("/api/recurring/decision", json={"key": p["key"], "approve": True}).status_code == 403
    app.dependency_overrides[require_officer] = old
    assert client.post("/api/recurring/decision", json={"key": p["key"], "approve": False}).status_code == 422
    i = client.post("/api/recurring/decision", json={"key": p["key"], "approve": True, "note": "Check the main valve"}).json()
    assert i["status"] == "APPROVED" and i["due_at"] and len(sent()) == 1
    assert client.post("/api/recurring/decision", json={"key": p["key"], "approve": True}).status_code == 409 and len(sent()) == 1
    f = client.post(f"/api/recurring/inspections/{i['id']}/finding", json={"finding": "Old joint replaced"}).json()
    assert f["status"] == "DONE" and at(client, "Karganj")[0]["inspection"]["finding"] == "Old joint replaced"
    leak(client, 1, place="Karganj")
    assert at(client, "Karganj")[0]["inspection"]["status"] == "DONE"  # another report of the open problem: same pattern


def test_protected_cases_are_never_used(client):
    with SessionLocal() as db:
        from app.db.models import Category
        cid = db.scalar(select(Category.category_id).where(Category.sensitive.is_(True)))
    leak(client, 100, 3, place="Guptganj", cat=cid)
    leak(client, 5, place="Guptganj", cat=cid)
    a, b = leak(client, 100, 3, place="Lapganj"), leak(client, 5, place="Lapganj")
    with SessionLocal() as db:
        db.get(Grievance, b).sensitive_signal = True
        db.commit()
    out = str(client.get("/api/recurring", params={"taluka": "Loha"}).json())
    assert "Guptganj" not in out and b not in out and a


def test_the_alert_needs_separate_problems_and_fires_once(client):
    leak(client, 300, 4, place="Alarmganj")
    leak(client, 180, 5, place="Alarmganj")
    gid = leak(client, 2, place="Alarmganj")

    def alerts():
        with SessionLocal() as db:
            return [a.message for a in db.scalars(select(Alert).where(Alert.type == "RECURRING")) if "Alarmganj" in a.message]

    client.post("/api/sla/run")
    client.post("/api/sla/run")
    assert len(alerts()) == 1 and "3 separate problems" in alerts()[0] and "C029" in alerts()[0] and gid


def test_the_800_history_records_are_used_with_their_ids(client):
    with SessionLocal() as db:
        out = hotspots.patterns(db, days=1095)
    ids = [i for p in out["recurring"] for e in p["episodes"] for i in e["ids"]]
    assert ids and len(ids) == len(set(ids))
    print(len(out["recurring"]), "patterns")


def test_the_explanation_gives_its_evidence_and_says_how_sure_it_is(client):
    ids = [leak(client, 300, 4, place="Saboganj"), leak(client, 180, 5, place="Saboganj"), leak(client, 2, place="Saboganj")]
    p = at(client, "Saboganj")[0]
    assert len(p["evidence"]) == 3 and all(i in line and "Saboganj" in line for i, line in zip(ids, p["evidence"]))
    assert "came back" in p["evidence"][1] and "120 days" in p["evidence"][1] and "not repaired yet" in p["evidence"][2]
    c = p["confidence"]
    assert (c["pattern"], c["cause"]) == ("medium", "low") and any("Nobody has inspected" in w for w in c["why"]) and any("exact spot" in w for w in c["why"])
    road = leak(client, 90, 3, place="Saboganj", cat="C001")
    p = at(client, "Saboganj")[0]
    assert p["confidence"]["cause"] == "medium" and p["related"][0]["ids"] == [road]  # never "high" without an inspection
    key = client.post("/api/recurring/decision", json={"key": p["key"], "approve": True}).json()["id"]
    client.post(f"/api/recurring/inspections/{key}/finding", json={"finding": "The old iron pipe is cracked"})
    c = at(client, "Saboganj")[0]["confidence"]
    assert c["cause"] == "high" and any("cracked" in w for w in c["why"])


def test_a_new_case_is_linked_to_the_earlier_repairs(client):
    a, b = leak(client, 200, 5, place="Judaganj"), leak(client, 100, 5, place="Judaganj")
    new, same = leak(client, 3, place="Judaganj"), leak(client, 1, place="Judaganj")
    r = client.get(f"/api/recurring/case/{new}").json()
    assert r["recurrence"] and r["number"] == 3 and [e["ids"] for e in r["earlier"]] == [[a], [b]] and r["same_problem"] == [same] and r["days_since_repair"] == 92
    first = client.get(f"/api/recurring/case/{a}").json()
    assert not first["recurrence"] and first["earlier"] == []
    with SessionLocal() as db:  # four separate complaints: grouping changes no number
        assert all(db.get(Grievance, i) for i in (a, b, new, same))


def test_areas_add_up_the_problems_of_one_place(client):
    for cat in ("C003", "C001"):
        leak(client, 200, 5, place="Kshetraganj", cat=cat)
        leak(client, 3, place="Kshetraganj", cat=cat)
    a = next(x for x in client.get("/api/recurring", params={"taluka": "Loha"}).json()["areas"] if x["locality"] == "Kshetraganj")
    assert (a["patterns"], a["separate_problems"], a["reports"], len(a["categories"])) == (2, 4, 4, 2) and a["lat"] and a["last"]


def test_looking_at_recommendations_starts_no_work(client):
    from sqlalchemy import func

    from app.db.models import Inspection, WorkOrder

    leak(client, 200, 5, place="Shantganj")
    gid = leak(client, 3, place="Shantganj")
    with SessionLocal() as db:
        n = [db.scalar(select(func.count()).select_from(m)) for m in (WorkOrder, Inspection, WebhookEvent)]
    client.get("/api/recurring")
    client.get(f"/api/recurring/case/{gid}")
    with SessionLocal() as db:
        assert n == [db.scalar(select(func.count()).select_from(m)) for m in (WorkOrder, Inspection, WebhookEvent)]
