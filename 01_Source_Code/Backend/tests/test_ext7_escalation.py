"""Extension 7: disputes and missed deadlines, on a simulated clock."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.db.models import Alert, CaseEvent, Grievance, Notification, Officer
from app.db.session import SessionLocal
from app.services import policy
from app.services.passwords import hash_password
from tests.conftest import own

pytestmark = pytest.mark.usefixtures("own_db")


def _file(client, category="C001"):
    gid = client.post("/api/grievances", json={"raw_text": "Large pothole", "category_id": category, "confidence": 0.95, "taluka": "Nanded"}).json()["id"]
    own(gid)
    client.patch(f"/api/grievances/{gid}/assign", json={"department_id": "D001", "actor": "HUMAN_OFFICER"})
    return gid


def _g(gid):
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        db.expunge(g)
        return g


def _run(client, gid, at):
    return client.post("/api/sla/run", params={"as_of": at.isoformat(), "grievance_id": gid}).json()


def _n(model, *w):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*w))


def test_demo_check_dispute_then_missed_supervisor_deadline(client):
    gid = _file(client)
    filed, original = _g(gid).created_at, _g(gid).due_at
    client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Filled"})
    r = client.post(f"/api/grievances/{gid}/dispute", json={"reason": "The pothole is still there"})
    assert r.status_code == 200 and r.json()["id"] == gid and r.json()["status"] == "REOPENED"
    g = _g(gid)
    assert g.escalation_level == 1 and "Supervisor" in g.assignee
    assert abs(g.escalation_due_at - datetime.utcnow() - timedelta(hours=24)) < timedelta(minutes=2)  # V1-V3 default 24|12

    late = g.escalation_due_at + timedelta(minutes=1)
    assert _run(client, gid, late)["escalations"] == 1
    for _ in range(3):  # the job runs again and again
        assert _run(client, gid, late)["escalations"] == 0
    g = _g(gid)
    assert g.escalation_level == 2 and "Senior" in g.assignee and g.escalation_due_at == late + timedelta(hours=12)

    later = g.escalation_due_at + timedelta(minutes=1)
    assert _run(client, gid, later)["interventions"] == 1 and _run(client, gid, later + timedelta(days=2))["interventions"] == 0
    g = _g(gid)
    assert g.needs_intervention and (g.created_at, g.due_at) == (filed, original)

    t = client.get(f"/api/grievances/{gid}/timeline").json()
    ev = [i for i in t["items"] if i["kind"] in ("ESCALATION", "INTERVENTION")]
    assert [(i["kind"], i["data"]["trigger"]) for i in ev] == [("ESCALATION", "dispute"), ("ESCALATION", "deadline"), ("INTERVENTION", "deadline")]
    assert ev[1]["data"]["previous_deadline"] == ev[0]["data"]["next_deadline"] and ev[2]["data"]["previous_deadline"] == ev[1]["data"]["next_deadline"]
    assert all(i["data"]["original_deadline"] and i["data"]["filed_at"] and i["data"]["reason"] for i in ev)
    assert t["filed_at"] and t["needs_intervention"] and any("Disputed" in i["text"] for i in t["items"])
    assert _n(Alert, Alert.grievance_id == gid, Alert.type == "ESCALATED") == 2 and _n(Alert, Alert.grievance_id == gid, Alert.type == "HUMAN_INTERVENTION") == 1
    assert _n(Notification, Notification.grievance_id == gid, Notification.event == "escalated", Notification.channel == "in_app") == 2

    r = client.post(f"/api/grievances/{gid}/take-over", json={"note": "I will visit tomorrow", "hours": 48}).json()
    assert r["escalation"]["needs_intervention"] is False and r["escalation"]["original_deadline"] == t["original_deadline"]
    assert client.get(f"/api/grievances/{gid}/timeline").json()["items"][-1]["kind"] in ("TAKEN_OVER", "INTERVENTION")


def test_a_missed_first_deadline_goes_to_the_named_supervisor(client):
    with SessionLocal() as db:
        db.add(Officer(username="sup-road", name="Supervisor Road", role="OFFICER", department_id="D001", talukas=["Nanded"], level="SUPERVISOR",
                       password_hash=hash_password("x" * 12)))
        db.commit()
    gid = _file(client)
    due = _g(gid).due_at
    assert _run(client, gid, due - timedelta(minutes=1))["escalations"] == 0
    _run(client, gid, due)
    g = _g(gid)
    assert (g.escalation_level, g.assigned_officer, g.assignee) == (1, "sup-road", "Supervisor Road")


def test_a_resolved_case_does_not_escalate_and_one_run_moves_one_level(client):
    gid = _file(client)
    client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Filled"})
    assert _run(client, gid, _g(gid).due_at + timedelta(days=30))["escalations"] == 0
    other = _file(client)
    _run(client, other, _g(other).due_at + timedelta(days=30))
    assert _g(other).escalation_level == 1


def test_a_crash_before_the_messages_is_caught_up_once(client, monkeypatch):
    from app.jobs.sla_watcher import run_sla_check
    from app.services import escalation

    gid = _file(client)
    at = _g(gid).due_at + timedelta(hours=1)
    real = escalation.run_effects
    monkeypatch.setattr(escalation, "run_effects", lambda db: 1 / 0)
    with SessionLocal() as db, pytest.raises(ZeroDivisionError):
        run_sla_check(db, at, gid)
    monkeypatch.setattr(escalation, "run_effects", real)
    assert _g(gid).escalation_level == 1 and _n(Alert, Alert.grievance_id == gid, Alert.type == "ESCALATED") == 0
    for _ in range(2):
        with SessionLocal() as db:
            run_sla_check(db, at, gid)
    assert _n(Alert, Alert.grievance_id == gid, Alert.type == "ESCALATED") == 1
    assert _n(CaseEvent, CaseEvent.grievance_id == gid, CaseEvent.kind == "ESCALATION") == 1


def test_two_processes_cannot_escalate_the_same_deadline_twice(client):
    from concurrent.futures import ThreadPoolExecutor

    from app.jobs.sla_watcher import run_sla_check

    gid = _file(client)
    at = _g(gid).due_at + timedelta(hours=1)

    def go(_):
        with SessionLocal() as db:
            try:
                run_sla_check(db, at, gid)
            except Exception as e:  # "database is locked" = this run gave up; the next one continues
                return type(e).__name__

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(go, range(3)))
    assert _n(CaseEvent, CaseEvent.grievance_id == gid, CaseEvent.kind == "ESCALATION") == 1 and _g(gid).escalation_level == 1


def _resolved(client):
    gid = _file(client)
    client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Filled with gravel"})
    return gid


def test_reopening_keeps_the_reason_the_status_before_and_the_dates(client):
    gid = _resolved(client)
    old = _g(gid)
    client.post(f"/api/grievances/{gid}/dispute", json={"reason": "The gravel is washed away"})
    r = client.get(f"/api/grievances/{gid}").json()["reopening"]
    assert r["count"] == 1 and r["explanation"] == "The gravel is washed away" and r["previous_status"] == "RESOLVED" and r["previous_resolution"] == "Filled with gravel" and r["resolved_at"]
    g = _g(gid)
    assert (g.created_at, g.due_at) == (old.created_at, old.due_at)
    ev = [i for i in client.get(f"/api/grievances/{gid}/timeline").json()["items"] if i["kind"] == "REOPENED"]
    assert len(ev) == 1 and ev[0]["by"] == "CITIZEN" and ev[0]["data"]["deadline_before"] and ev[0]["data"]["filed_at"]


def test_a_double_click_disputes_once(client):
    from concurrent.futures import ThreadPoolExecutor

    from app.db.models import WebhookEvent

    gid, n = _resolved(client), _n(Grievance)
    with ThreadPoolExecutor(4) as ex:
        codes = sorted(r.status_code for r in ex.map(lambda _: client.post(f"/api/grievances/{gid}/dispute", json={"reason": "Still broken"}), range(4)))
    assert codes == [200, 409, 409, 409]
    g = _g(gid)
    assert (g.dispute_count, g.escalation_level) == (1, 1) and _n(Grievance) == n  # the same complaint, one level, no new one
    assert _n(CaseEvent, CaseEvent.grievance_id == gid, CaseEvent.kind == "ESCALATION") == 1
    assert _n(Notification, Notification.grievance_id == gid, Notification.event == "reopened", Notification.channel == "in_app") == 1
    with SessionLocal() as db:
        told = [e.payload["event"] for e in db.scalars(select(WebhookEvent)) if gid in str(e.payload)]
    assert told.count("ESCALATED_TO_YOU") == 1 and told.count("DISPUTE") == 1


def test_every_dispute_moves_one_level_and_the_last_calls_a_person(client):
    gid = _file(client)
    for n, (level, flag) in enumerate([(1, False), (2, False), (2, True)], 1):
        client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": f"Repair {n}"})
        assert client.post(f"/api/grievances/{gid}/dispute", json={"reason": "Not fixed"}).status_code == 200
        g = _g(gid)
        assert (g.dispute_count, g.escalation_level, bool(g.needs_intervention)) == (n, level, flag)
    assert _n(Alert, Alert.grievance_id == gid, Alert.type == "HUMAN_INTERVENTION") == 1


def test_v4_hours_come_from_the_policy(client):
    with SessionLocal() as db:
        for v in ("V2", "V3", "V4"):
            policy.activate(db, v, policy.supplied_files(v), "tester")
        pack = policy.active(db)
        a = next(c for c, x in pack.categories.items() if x.escalation_hours == (12, 6))
        b = next(c for c, x in pack.categories.items() if x.escalation_hours == (48, 24))
    for cid, (h1, h2) in ((a, (12, 6)), (b, (48, 24))):
        gid = client.post("/api/grievances", json={"raw_text": "A problem", "category_id": cid, "confidence": 0.9, "taluka": "Nanded"}).json()["id"]
        at = _g(gid).due_at + timedelta(minutes=5)
        _run(client, gid, at)
        assert _g(gid).escalation_due_at == at + timedelta(hours=h1)
        at2 = _g(gid).escalation_due_at + timedelta(minutes=5)
        _run(client, gid, at2)
        assert _g(gid).escalation_due_at == at2 + timedelta(hours=h2)
