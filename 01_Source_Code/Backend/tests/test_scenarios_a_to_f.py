"""The six integrated scenarios of the brief, through the public API, under policy V4. test_ext8_together.py runs one complaint through everything."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import Alert, AuditLog, Grievance
from app.db.session import SessionLocal
from app.services import policy, reminders
from app.services.audit_chain import verify_chain
from tests.conftest import own
from tests.test_ext4_evidence import KINWAT, NOW, citizen, jpeg, officer, scene, who
from tests.test_ext6_hotspots import leak

pytestmark = pytest.mark.usefixtures("own_db")


@pytest.fixture(scope="module", autouse=True)
def v4(own_db):
    with SessionLocal() as db:
        for v in ("V2", "V3", "V4"):
            policy.activate(db, v, policy.supplied_files(v), "tester")


@pytest.fixture(autouse=True)
def signed_in(client):
    who("officer-a")
    yield
    with SessionLocal() as db:
        assert verify_chain(db)["ok"]  # whatever a scenario did, the audit chain stays whole


def new(client, text="Large pothole on the road", cat="C001", taluka="Kinwat", dept="D001", **kw):
    gid = client.post("/api/grievances", json={"raw_text": text, "category_id": cat, "confidence": 0.95, "taluka": taluka, **kw}).json()["id"]
    own(gid)
    client.patch(f"/api/grievances/{gid}/assign", json={"department_id": dept, "actor": "HUMAN_OFFICER"})
    return gid


def get(client, gid):
    return client.get(f"/api/grievances/{gid}").json()


def resolve(client, gid):
    return client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Work finished"})


def prove(client, gid, seed):
    citizen(client, gid, jpeg(scene(seed, hole=True), at=NOW, gps=KINWAT))
    officer(client, gid, jpeg(scene(seed, shift=25), at=NOW + timedelta(hours=1), gps=KINWAT))
    assert client.post(f"/api/grievances/{gid}/evidence/decision", json={"decision": "ACCEPT"}).json()["decision"] == "ACCEPTED"


def test_a_two_departments_a_prerequisite_and_a_loop(client):
    gid = new(client)
    prove(client, gid, 701)
    pipe, road = client.post(f"/api/grievances/{gid}/tasks", json={"tasks": [{"title": "Repair the pipe", "department_id": "D002"}, {"title": "Repair the road", "department_id": "D001", "depends_on": [0]}]}).json()
    assert (pipe["state"], road["state"]) == ("READY", "BLOCKED") and client.patch(f"/api/tasks/{road['id']}", json={"action": "start"}).status_code == 409
    client.patch(f"/api/tasks/{pipe['id']}", json={"action": "complete", "note": "Pipe closed"})
    move = lambda to: client.post(f"/api/tasks/{road['id']}/transfer", json={"department_id": to, "reason": "Not our work"}).status_code  # noqa: E731
    assert (move("D021"), move("D001")) == (200, 409)
    r = resolve(client, gid)
    assert r.status_code == 409 and road["id"] in r.json()["detail"]  # photos accepted, but the work is not done
    with SessionLocal() as db:
        assert db.scalar(select(Alert.id).where(Alert.grievance_id == gid, Alert.type == "HANDOFF_LOOP"))
    assert move("D001") == 200  # the senior officer decides
    client.patch(f"/api/tasks/{road['id']}", json={"action": "complete", "note": "Road closed"})
    assert resolve(client, gid).status_code == 200


def test_b_a_side_cut_photo_from_another_case_is_not_accepted(client):
    other, gid = new(client), new(client)
    used = scene(720)
    officer(client, other, jpeg(used, at=NOW))
    citizen(client, gid, jpeg(scene(721, hole=True), at=NOW, gps=KINWAT))
    ev = officer(client, gid, jpeg(used.crop((300, 0, 960, 720)), at=NOW + timedelta(hours=1), gps=KINWAT))
    assert ev["verdict"] == "NEEDS_REVIEW" and "another complaint" in ev["suspicious"][0]
    assert get(client, gid)["gate"]["rule"] == "R12_EVIDENCE" and resolve(client, gid).status_code == 409
    who("officer-b")
    assert client.post(f"/api/grievances/{gid}/evidence/decision", json={"decision": "REJECT", "note": "Photo of another road"}).json()["decision"] == "REJECTED"
    assert resolve(client, gid).status_code == 409


def test_c_a_bad_connection_gives_one_number(client):
    text = {"text": "Garbage has not been collected near the temple in Mukhed for 5 days", "client_id": "scenario-c-1"}
    d = [client.post("/api/intake/draft", json=text).json() for _ in range(2)]
    assert d[0]["draft_id"] == d[1]["draft_id"]
    ids = {client.post("/api/intake/submit", json={"draft_id": d[0]["draft_id"], "draft": d[0]["draft"], "attempts": n}).json()["grievance"]["id"] for n in (1, 2, 3)}
    assert len(ids) == 1
    with SessionLocal() as db:
        assert len(db.scalars(select(Grievance.id).where(Grievance.submission_key == d[0]["draft_id"])).all()) == 1


def test_d_many_reports_of_one_leak_and_a_leak_that_came_back(client):
    one = [leak(client, d, place="Ekthikan") for d in (3, 2, 1)]
    old, again = leak(client, 90, 4, place="Dusrathikan"), leak(client, 2, place="Dusrathikan")
    r = client.get("/api/recurring", params={"taluka": "Loha", "category_id": "C003"}).json()
    single = next(p for p in r["one_problem_many_reports"] if p["locality"] == "Ekthikan")
    rec = next(p for p in r["recurring"] if p["locality"] == "Dusrathikan")
    assert set(single["episodes"][0]["ids"]) == set(one) and [e["ids"] for e in rec["episodes"]] == [[old], [again]]
    assert "Preventive inspection" in rec["suggestion"] and rec["inspection"] is None
    assert client.get(f"/api/recurring/case/{again}").json()["earlier"][0]["ids"] == [old] and not client.get(f"/api/recurring/case/{one[-1]}").json()["recurrence"]


def test_e_a_dispute_and_missed_deadlines_under_one_number(client):
    gid = new(client)
    prove(client, gid, 740)
    assert resolve(client, gid).status_code == 200
    filed = get(client, gid)["created_at"]
    assert client.post(f"/api/grievances/{gid}/dispute", json={"reason": "The hole is back"}).json()["id"] == gid
    levels = []
    for _ in range(3):
        at = get(client, gid)["escalation"]["deadline"].rstrip("Z")[:19]
        for _ in range(2):  # every trigger counts once
            client.post("/api/sla/run", params={"as_of": at, "grievance_id": gid})
            client.post("/api/sla/run", params={"as_of": at[:17] + "59", "grievance_id": gid})
        e = get(client, gid)["escalation"]
        levels.append((e["level"], e["needs_intervention"]))
    assert levels[0] == (2, False) and levels[-1] == (2, True)
    assert get(client, gid)["created_at"] == filed and get(client, gid)["status"] == "REOPENED"
    kinds = [i["kind"] for i in client.get(f"/api/grievances/{gid}/timeline").json()["items"]]
    assert (kinds.count("REOPENED"), kinds.count("ESCALATION"), kinds.count("INTERVENTION")) == (1, 2, 1)
    assert resolve(client, gid).status_code == 409  # the old photos do not prove the new repair


def test_f_an_urgent_case_without_an_answer_reaches_a_person(client):
    gid = client.post("/api/grievances", json={"raw_text": "Deep pothole, people are falling", "category_id": "C001", "confidence": 0.95, "taluka": "Nanded", "urgency": "high"}).json()["id"]
    g = get(client, gid)
    assert g["questions"]
    with SessionLocal() as db:
        start = db.get(Grievance, gid).created_at
        out = [reminders.run(db, start + timedelta(hours=h), gid) for h in (1, 2, 4, 4, 3000)]
    assert [(o["reminders"], o["flagged"]) for o in out] == [(0, 0), (1, 0), (0, 1), (0, 0), (0, 0)]
    g = get(client, gid)
    assert g["status"] not in ("RESOLVED", "CLOSED", "REJECTED") and g["gate"]["decision"] == "HUMAN_REVIEW" and g["citizen_confirmed"] is not True
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.record_id == gid, AuditLog.tool == "flag_no_reply", AuditLog.actor == "SYSTEM"))
