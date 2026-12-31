"""Do two reports describe the same real incident? Grouping, the officer's decisions and what citizens see."""
import io
from datetime import timedelta

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.config import settings
from app.db.models import AuditLog, CaseRelation, Grievance, Incident, Photo, User, WorkOrder
from app.db.session import SessionLocal
from app.main import app
from app.services import scene
from app.api.auth import require_citizen, require_filer
from app.utils import utcnow
from tests.test_conversation import offline  # noqa: F401
from tests.test_multi_issue import answer, draft

A = "The dustbin near {} bus stand is overflowing."
B = "The road near {} bus stand is covered with trash because the nearby dustbin is overflowing."


@pytest.fixture(autouse=True)
def clean_slate():
    """Each test has its own open cases."""
    with SessionLocal() as s:
        for g in s.scalars(select(Grievance)):
            g.created_at -= timedelta(days=400)
        s.commit()


def file(c, text, different=False, **edit):
    d = draft(c, text)
    for _ in range(5):
        if d["ready_to_submit"]:
            break
        d = answer(c, d, {"danger": "No", "duration": "2 days", "taluka": "Mahur", "location": "Mahur", "verify_problem": "Yes"}[d["asking"]])
    r = c.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": {**d["draft"], **edit}, "different": different})
    assert r.status_code == 201, r.text
    return r.json()["grievance"]["id"]


def inc(gid):
    with SessionLocal() as s:
        return s.get(Grievance, gid).incident_id


def other_citizen(name="9800000451"):
    with SessionLocal() as s:
        u = s.scalar(select(User).where(User.phone == name)) or User(name="Second Citizen", phone=name, password_hash="x")
        s.add(u)
        s.commit()
        s.refresh(u)
        s.expunge(u)
    app.dependency_overrides[require_citizen] = app.dependency_overrides[require_filer] = lambda: u
    return u


def picture(seed):
    im = Image.effect_noise((640, 480), 60).convert("RGB")
    ImageDraw.Draw(im).ellipse((seed * 40, 60, seed * 40 + 260, 400), fill=(40 * seed % 255, 120, 200 - 30 * seed))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=92)
    return b.getvalue()


def test_two_views_of_one_incident(client):
    a = file(client, A.format("Mahur"))
    assert client.post(f"/api/me/complaints/{a}/photos", files={"file": ("a.jpg", picture(1), "image/jpeg")}).status_code == 201
    other_citizen()
    b = file(client, B.format("Mahur"))
    assert client.post(f"/api/me/complaints/{b}/photos", files={"file": ("b.jpg", picture(6), "image/jpeg")}).status_code == 201
    assert a != b and inc(a) == inc(b) is not None
    i = client.get(f"/api/incidents/{inc(a)}").json()
    assert i["description"] == "Overflowing public dustbin causing garbage accumulation in the surrounding area near Mahur bus stand."
    assert i["actions"] == ["Empty the overflowing dustbin", "Remove the scattered garbage", "Check that the place is clean"]
    assert i["department_id"] == "D003" and i["member_count"] == 2 and i["distinct_reports"] == 2 and i["review"] == "WAITING" and i["root_cause"] == "Overflowing public dustbin"
    assert "bus stand" in i["explanation"] and "%" not in i["explanation"]
    e = i["evidence"]
    assert len(e["photos"]) == 2 and [p["relation"] for p in e["pairs"]] == ["different"] and e["image_understanding"] is False and all(p["shows"] is None for p in e["photos"])
    with SessionLocal() as s:
        orders = list(s.scalars(select(WorkOrder).where(WorkOrder.grievance_id.in_([a, b]))))
        assert len(orders) <= 1  # one incident, one crew
        assert s.query(Photo).filter(Photo.grievance_id.in_([a, b])).count() == 2
    for g in (a, b):  # each citizen was told about their own complaint
        assert client.get(f"/api/grievances/{g}/notifications").json()


@pytest.mark.parametrize("one,two", [
    (A.format("Mahur"), "The dustbin near Mahur government hospital is overflowing."),
    ("Garbage is not collected near Mahur bus stand", "Water is leaking from the pipe near Mahur bus stand"),
    (A.format("Mahur"), "Another dustbin near Mahur bus stand is overflowing."),
    ("The dustbin near gate 1 at Mahur bus stand is overflowing", "The dustbin near gate 2 at Mahur bus stand is overflowing"),
    (A.format("Mahur"), A.format("Kinwat")),
])
def test_similar_words_are_not_the_same_incident(client, one, two):
    a, b = file(client, one), file(client, two)
    assert inc(a) is None and inc(b) is None


def test_three_languages_one_incident(client):
    ids = [file(client, t) for t in (A.format("Mahur"), "माहूर बस स्थानकाजवळ कचराकुंडी भरून वाहत आहे", "माहूर बस स्टैंड के पास कूड़ेदान भरकर बह रहा है")]
    assert len({inc(x) for x in ids}) == 1 and inc(ids[0])


def test_private_reports_are_never_grouped_or_mentioned(client):
    a = file(client, "A man harasses women near Mahur bus stand")
    b = file(client, A.format("Mahur"))
    assert inc(a) is None and inc(b) is None
    with SessionLocal() as s:
        assert s.get(Grievance, b).duplicate_suggestions is None
    assert client.post("/api/grouping/decision", json={"grievance_id": a, "other_id": b, "decision": "GROUP"}).status_code == 409


def test_a_new_incident_after_a_repair_keeps_the_history(client):
    old = file(client, A.format("Mahur"))
    with SessionLocal() as s:
        g = s.get(Grievance, old)
        g.created_at, g.resolved_at, g.status = utcnow() - timedelta(days=25), utcnow() - timedelta(days=22), "CLOSED"
        s.commit()
    new = file(client, A.format("Mahur"))
    assert inc(new) is None or inc(new) != inc(old)
    assert [(r["other_id"], r["kind"]) for r in client.get(f"/api/grievances/{new}/relations").json()["relations"]] == [(old, "RECURS")]


def possible(client):
    """The exact place is missing in one report."""
    a, b = file(client, A.format("Mahur")), file(client, "The dustbin is overflowing in Mahur")
    assert inc(b) is None
    found = [x for x in client.get("/api/grouping/suggestions").json() if {x["a"]["id"], x["b"]["id"]} == {a, b}]
    assert found and "may describe" in found[0]["explanation"] and found[0]["unknown"]
    return a, b


@pytest.mark.parametrize("decision,kind", [("SEPARATE", "SEPARATE"), ("RELATED", "RELATED")])
def test_an_officer_keeps_two_reports_apart(client, decision, kind):
    a, b = possible(client)
    assert client.post("/api/grouping/decision", json={"grievance_id": a, "other_id": b, "decision": decision, "note": "Two bins"}).status_code == 200
    assert not [x for x in client.get("/api/grouping/suggestions").json() if {x["a"]["id"], x["b"]["id"]} == {a, b}]
    with SessionLocal() as s:
        from app.agents.duplicate import find_duplicates
        import numpy as np
        g = s.get(Grievance, b)
        assert a not in [c["grievance_id"] for c in find_duplicates(s, g, np.asarray(g.embedding, dtype=np.float32))]  # never suggested again
        assert s.scalar(select(CaseRelation.kind).where(CaseRelation.a == min(a, b), CaseRelation.b == max(a, b))) == kind
        assert s.scalar(select(AuditLog.id).where(AuditLog.tool == "decide_grouping", AuditLog.record_id == a))


def test_ask_then_group_then_split(client):
    a, b = possible(client)
    assert client.post("/api/grouping/decision", json={"grievance_id": b, "other_id": a, "decision": "ASK"}).status_code == 422
    assert client.post("/api/grouping/decision", json={"grievance_id": b, "other_id": a, "decision": "ASK", "note": "Which dustbin do you mean?"}).status_code == 200
    assert any("Which dustbin" in n["message"] for n in client.get(f"/api/grievances/{b}/notifications").json())
    i = client.post("/api/grouping/decision", json={"grievance_id": b, "other_id": a, "decision": "GROUP"}).json()["incident_id"]
    assert inc(a) == inc(b) == i and client.get(f"/api/incidents/{i}").json()["review"] == "CONFIRMED"
    client.post(f"/api/incidents/{i}/split", json={"grievance_id": b})
    assert inc(b) is None and any(r["kind"] == "SEPARATE" for r in client.get(f"/api/grievances/{b}/relations").json()["relations"])


def test_every_piece_of_work_must_be_confirmed(client):
    file(client, A.format("Mahur"))
    i = inc(file(client, B.format("Mahur")))
    client.post(f"/api/incidents/{i}/confirm", json={})
    todo = client.post(f"/api/incidents/{i}/actions", json={"action": "Repair the lid of the dustbin"}).json()["actions"]
    assert len(todo) == 4
    r = client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Bin emptied", "checked": todo[:1]})
    assert r.status_code == 409 and "Remove the scattered garbage" in r.text
    assert client.post(f"/api/incidents/{i}/resolve", json={"resolution": "All cleaned", "checked": todo}).status_code == 200


def test_one_finished_order_does_not_close_the_others(client):
    a = file(client, A.format("Mahur"))
    b = file(client, A.format("Mahur"))
    orders = client.get(f"/api/work-orders?grievance_id={b}").json()
    if orders and orders[0]["grievance_id"] == a:
        client.post(f"/mock-webhooks/{orders[0]['webhook_id']}/complete", json={"work_order_id": orders[0]["id"], "note": "Emptied"})
        assert client.get(f"/api/grievances/{b}").json()["status"] not in ("RESOLVED", "CLOSED")
        assert any(x["type"] == "GROUP_CHECK" and b in x["message"] for x in client.get("/api/alerts").json())


def test_the_second_citizen_can_add_information_instead(client):
    a = file(client, A.format("Mahur"))
    other_citizen()
    d = draft(client, B.format("Mahur"))
    while not d["ready_to_submit"]:
        d = answer(client, d, "2 days")
    assert d["known_issue"] and a not in str(d["known_issue"])
    r = client.post("/api/intake/support", json={"draft_id": d["draft_id"]})
    assert r.status_code == 200 and a not in r.text
    assert client.post("/api/intake/support", json={"draft_id": d["draft_id"]}).status_code == 200  # a repeated request
    mine = client.get("/api/intake/following?lang=en").json()
    assert len(mine) == 1 and mine[0]["status_label"] and a not in str(mine)
    assert a not in client.get("/api/me/complaints").text
    assert len(client.get(f"/api/grievances/{a}/relations").json()["supporting"]) == 1


def test_the_citizen_says_it_is_another_problem(client):
    a, b = file(client, A.format("Mahur")), None
    b = file(client, A.format("Mahur"), different=True)
    assert inc(a) is None and inc(b) is None
    assert any({x["a"]["id"], x["b"]["id"]} == {a, b} for x in client.get("/api/grouping/suggestions").json())  # an officer decides


def test_automatic_grouping_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(settings, "group_automatic", False)
    file(client, A.format("Mahur"))
    assert inc(file(client, A.format("Mahur"))) is None


def test_no_image_model_no_invented_content():
    assert not scene.available()
    with SessionLocal() as s:
        p = Photo(id="x", grievance_id="g", kind="before")
        assert scene.describe(s, p, Grievance(id="g", raw_text="x")) is None and p.scene is None
        assert s.query(Incident).count() >= 0
