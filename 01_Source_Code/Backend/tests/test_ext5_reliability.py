"""Extension 5: drafts, retries on a poor connection, and citizens who never reply."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.api import intake as intake_api
from app.api.auth import require_filer
from app.db.models import Alert, Grievance, Notification, SavedDraft, User, WorkOrder
from app.db.session import SessionLocal
from app.main import app
from app.services import policy, reminders

pytestmark = pytest.mark.usefixtures("own_db")
TEXT = "Garbage has not been collected near the temple in Taroda, Nanded for 5 days"


def _draft(client, text=TEXT, **kw):
    r = client.post("/api/intake/draft", json={"text": text, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def _body(d):
    return {"draft_id": d["draft_id"], "draft": d["draft"]}


def _count(model, *w):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*w))


def _get(gid):
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        db.expunge(g)
        return g


def test_demo_check_lost_reply_then_retry_gives_one_case(client):
    key = str(uuid.uuid4())
    d = _draft(client, client_id=key)
    assert _draft(client, client_id=key)["draft_id"] == d["draft_id"]  # the draft request is repeatable too
    n, w = _count(Grievance), _count(WorkOrder)
    ids = {client.post("/api/intake/submit", json=_body(d)).json()["grievance"]["id"] for _ in range(4)}
    assert len(ids) == 1 and _count(Grievance) == n + 1 and _count(WorkOrder) <= w + 1
    r = client.post("/api/intake/draft", json={"text": TEXT, "client_id": key})
    assert r.status_code == 409 and r.json()["detail"]["id"] in ids


def test_several_retries_at_the_same_moment_give_one_case(client):
    d, n = _draft(client), _count(Grievance)
    with ThreadPoolExecutor(5) as ex:
        out = list(ex.map(lambda _: client.post("/api/intake/submit", json=_body(d)), range(5)))
    assert {r.status_code for r in out} == {201} and len({r.json()["grievance"]["id"] for r in out}) == 1
    assert _count(Grievance) == n + 1


@pytest.mark.parametrize("who_continues", ["the citizen retries", "the background job"])
def test_a_server_stop_after_saving_is_continued(client, monkeypatch, who_continues):
    d, n = _draft(client), _count(Grievance)
    real = intake_api.run_pipeline

    def stop(*a, **k):
        raise KeyboardInterrupt  # not an Exception: nothing in the app may "handle" it

    monkeypatch.setattr(intake_api, "run_pipeline", stop)
    with SessionLocal() as db, pytest.raises(KeyboardInterrupt):
        user = db.scalar(select(User).where(User.id == db.get(SavedDraft, d["draft_id"]).user_id))
        intake_api._submit(intake_api.SubmitIn(**_body(d)), db, user or type("U", (), {"id": db.get(SavedDraft, d["draft_id"]).user_id, "phone": None})())
    monkeypatch.setattr(intake_api, "run_pipeline", real)
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.submission_key == d["draft_id"]))
        gid, gate = g.id, g.gate_decision
    assert gate is None and _count(Grievance) == n + 1
    if who_continues == "the citizen retries":
        assert client.post("/api/intake/submit", json=_body(d)).json()["grievance"]["id"] == gid
    else:
        with SessionLocal() as db:
            db.get(SavedDraft, d["draft_id"]).updated_at -= timedelta(minutes=11)
            db.commit()
            assert intake_api.finish_interrupted(db) == 1 and intake_api.finish_interrupted(db) == 0
    assert _get(gid).gate_decision in ("AUTO_ROUTE", "HUMAN_REVIEW") and _count(Grievance) == n + 1


def test_an_unfinished_draft_can_be_resumed_edited_and_deleted(client):
    d = _draft(client, "The streetlight is off")
    assert d["follow_up_question"]
    mine = client.get("/api/intake/drafts").json()
    assert mine[0]["id"] == d["draft_id"] and mine[0]["needs_answer"]
    assert client.get(f"/api/intake/drafts/{d['draft_id']}").json()["follow_up_question"] == d["follow_up_question"]
    a = client.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "Loha taluka"}).json()
    b = client.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "Loha taluka"}).json()  # sent again
    assert a["draft"] == b["draft"]
    with SessionLocal() as db:
        assert db.get(SavedDraft, d["draft_id"]).data["text"].count("Loha") == 1
    edited = {**a["draft"], "description_original": "Both streetlights are off", "sensitive_hint": False}
    assert client.put(f"/api/intake/drafts/{d['draft_id']}", json={"draft": edited}).status_code == 200
    assert client.get(f"/api/intake/drafts/{d['draft_id']}").json()["draft"]["description_original"] == "Both streetlights are off"
    assert client.delete(f"/api/intake/drafts/{d['draft_id']}").status_code == 204
    assert client.get(f"/api/intake/drafts/{d['draft_id']}").status_code == 404


def test_editing_cannot_remove_a_safety_finding(client):
    d = _draft(client, "My neighbour threatens to kill me in Loha")
    assert d["safe_mode"]
    client.put(f"/api/intake/drafts/{d['draft_id']}", json={"draft": {**d["draft"], "sensitive_hint": False}})
    assert client.get(f"/api/intake/drafts/{d['draft_id']}").json()["safe_mode"]


def test_a_draft_belongs_to_one_citizen(client):
    d = _draft(client)
    before = app.dependency_overrides[require_filer]
    app.dependency_overrides[require_filer] = lambda: User(id=987654, phone="x", name="Other", phone_verified=True)
    try:
        url = f"/api/intake/drafts/{d['draft_id']}"
        assert client.get(url).status_code == client.put(url, json={"draft": d["draft"]}).status_code == 404
        assert client.post("/api/intake/submit", json=_body(d)).status_code == 404
        client.delete(url)
        assert d["draft_id"] not in str(client.get("/api/intake/drafts").json())
    finally:
        app.dependency_overrides[require_filer] = before
    assert client.get(f"/api/intake/drafts/{d['draft_id']}").status_code == 200


def _run(gid, now):
    with SessionLocal() as db:
        return reminders.run(db, now, gid)


def test_demo_check_a_citizen_who_never_replies(client):
    with SessionLocal() as db:
        policy.activate(db, "V2", policy.supplied_files("V2"), "tester")
    gid = client.post("/api/intake/submit", json=_body(_draft(client, "Large pothole on the road in Kinwat"))).json()["grievance"]["id"]
    g = _get(gid)
    if not g.pending_fields:  # the offline classifier chose a category without questions: set it as an officer would
        client.patch(f"/api/grievances/{gid}/category", json={"category_id": "C001", "actor": "HUMAN_OFFICER"})
        g = _get(gid)
    assert g.pending_fields
    start, status = g.created_at, g.status
    assert _run(gid, start + timedelta(hours=1))["reminders"] == 0
    urgent = g.urgency == "high"
    t1, t2 = (2, 4) if urgent else (24, 48)
    assert _run(gid, start + timedelta(hours=t1))["reminders"] == 1
    assert _run(gid, start + timedelta(hours=t1))["reminders"] == 0
    r = [_run(gid, start + timedelta(hours=t2))["flagged"] for _ in range(3)]
    assert r == [1, 0, 0]
    _run(gid, start + timedelta(days=200))
    g = _get(gid)
    assert g.status not in ("RESOLVED", "CLOSED", "REJECTED") and g.pending_fields  # still open, still asking
    assert _count(Notification, Notification.grievance_id == gid, Notification.event == "reminder_answers", Notification.channel == "in_app") == 1
    assert _count(Alert, Alert.grievance_id == gid, Alert.type == "NO_REPLY") == 1
    assert status


def test_silence_after_a_repair_is_never_agreement(client):
    gid = client.post("/api/grievances", json={"raw_text": "Garbage", "category_id": "C006", "confidence": 0.95, "taluka": "Nanded"}).json()["id"]
    client.patch(f"/api/grievances/{gid}/assign", json={"department_id": "D003", "actor": "HUMAN_OFFICER"})
    client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Collected"})
    at = _get(gid).resolved_at
    assert [_run(gid, at + timedelta(days=d))["reminders"] for d in (2, 3, 4, 365)] == [0, 1, 0, 0]
    assert _get(gid).status == "RESOLVED"
    assert _count(Alert, Alert.grievance_id == gid, Alert.type == "NO_REPLY") == 1


def test_urgent_cases_and_drafts_reach_a_person_sooner(client):
    gid = client.post("/api/grievances", json={"raw_text": "Pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Nanded", "urgency": "high"}).json()["id"]
    g = _get(gid)
    assert g.pending_fields and _run(gid, g.created_at + timedelta(hours=4))["flagged"] == 1
    d = _draft(client, "An exposed live wire is hanging near the school in Loha")
    with SessionLocal() as db:
        at = db.get(SavedDraft, d["draft_id"]).updated_at
        reminders.run(db, at + timedelta(hours=1))
        reminders.run(db, at + timedelta(hours=2))
    assert _count(Alert, Alert.key == f"DRAFT:{d['draft_id']}") == 1


def test_old_drafts_are_removed_but_filed_cases_stay(client):
    d, filed = _draft(client), _draft(client, TEXT + " again")
    gid = client.post("/api/intake/submit", json=_body(filed)).json()["grievance"]["id"]
    with SessionLocal() as db:
        assert TEXT not in str(db.get(SavedDraft, filed["draft_id"]).data)  # the text is not kept twice
        for i in (d["draft_id"], filed["draft_id"]):
            db.get(SavedDraft, i).updated_at -= timedelta(days=31)
        db.commit()
        reminders.run(db)
        assert db.get(SavedDraft, d["draft_id"]) is None
    assert _get(gid).id == gid


def _steps(gid=None, draft_id=None):
    from app.services import draft_log

    with SessionLocal() as db:
        return [(e["kind"], e["times"]) for e in draft_log.history(db, gid=gid, draft_id=draft_id)]


def test_the_history_shows_saving_sending_and_sending_again(client):
    d = _draft(client, "The streetlight is off near the school")
    client.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "Loha taluka"})
    d = client.get(f"/api/intake/drafts/{d['draft_id']}").json()
    while not d["ready_to_submit"]:
        d = client.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "It has been off for three days"}).json()
    body = {**_body(d), "attempts": 4}
    gid = client.post("/api/intake/submit", json=body).json()["grievance"]["id"]
    for _ in range(3):
        assert client.post("/api/intake/submit", json=body).json()["grievance"]["id"] == gid
    kinds = _steps(gid=gid)
    assert [k for k, _ in kinds][0] == "DRAFT_SAVED" and ("DRAFT_RESUMED", 1) in kinds
    assert kinds[-2:] == [("SUBMITTED", 1), ("RETRY", 3)]
    items = client.get(f"/api/grievances/{gid}/timeline").json()["items"]
    assert any("attempt 4" in i["text"] for i in items) and not any("streetlight" in i["text"].lower() for i in items if i["kind"].startswith(("DRAFT", "SUBMIT", "RETRY")))
    assert [e["kind"] for e in client.get(f"/api/intake/drafts/{d['draft_id']}/history").json()] == [k for k, _ in kinds]


def test_sending_again_never_repeats_a_message_or_a_work_order(client):
    d = _draft(client, TEXT + " and again")
    gid = client.post("/api/intake/submit", json=_body(d)).json()["grievance"]["id"]
    n, w = _count(Notification, Notification.grievance_id == gid), _count(WorkOrder, WorkOrder.grievance_id == gid)
    for _ in range(3):
        client.post("/api/intake/submit", json=_body(d))
    assert (_count(Notification, Notification.grievance_id == gid), _count(WorkOrder, WorkOrder.grievance_id == gid)) == (n, w)


def test_an_unsent_draft_gets_one_reminder_until_it_is_continued(client):
    d = _draft(client, "The streetlight is off")
    with SessionLocal() as db:
        at = db.get(SavedDraft, d["draft_id"]).updated_at
        for h in (23, 24, 30, 48):
            reminders.run(db, at + timedelta(hours=h))
    assert ("DRAFT_REMINDER", 1) in _steps(draft_id=d["draft_id"])
    mine = lambda: next(x for x in client.get("/api/intake/drafts").json() if x["id"] == d["draft_id"])  # noqa: E731
    assert mine()["reminder"]
    client.get(f"/api/intake/drafts/{d['draft_id']}")
    assert not mine()["reminder"]
    client.delete(f"/api/intake/drafts/{d['draft_id']}")
    assert _steps(draft_id=d["draft_id"])[-1][0] == "DISCARDED"


def test_a_draft_survives_signing_out_and_in_again(anon_client):
    c = anon_client
    who = {"name": "Asha", "phone": "9833300777", "password": "long-enough-1"}
    assert c.post("/api/auth/register", json=who).status_code in (200, 201)
    login = lambda: {"Authorization": "Bearer " + c.post("/api/auth/login", json={"phone": who["phone"], "password": who["password"]}).json()["token"]}  # noqa: E731
    d = c.post("/api/intake/draft", json={"text": "The streetlight is off"}, headers=login()).json()
    again = login()
    assert [x["id"] for x in c.get("/api/intake/drafts", headers=again).json()] == [d["draft_id"]]
    assert c.get(f"/api/intake/drafts/{d['draft_id']}", headers=again).json()["draft"] == d["draft"]


def test_an_urgent_silent_case_is_sent_to_the_coordination_cell_once(client):
    from app.db.models import WebhookEvent

    gid = client.post("/api/grievances", json={"raw_text": "Pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Nanded", "urgency": "high"}).json()["id"]
    at = _get(gid).created_at
    for h in (4, 5, 400):
        _run(gid, at + timedelta(hours=h))
    with SessionLocal() as db:
        sent = [e for e in db.scalars(select(WebhookEvent)) if e.payload.get("event") == "URGENT_NO_REPLY" and gid in str(e.payload)]
    assert len(sent) == 1 and _get(gid).status not in ("RESOLVED", "CLOSED", "REJECTED")
