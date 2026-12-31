"""Extension 3: linked department tasks, dependencies and hand-off loops."""
import pytest
from sqlalchemy import select

from app.api.auth import require_officer
from app.db.models import Alert, AuditLog, CaseTask, Grievance, WebhookEvent
from app.db.session import SessionLocal
from app.main import app
from app.services import policy
from app.services.access import Who
from tests.conftest import own

pytestmark = pytest.mark.usefixtures("own_db")


def as_(dept, level=None, name=None):
    app.dependency_overrides[require_officer] = lambda: Who(username=name or f"off-{dept.lower()}", name=dept, department_id=dept, level=level)


def as_admin():
    app.dependency_overrides[require_officer] = lambda: Who(username="boss", name="Boss", role="ADMIN")


@pytest.fixture
def case(client):
    as_admin()
    gid = client.post("/api/grievances", json={"raw_text": "The water pipe burst, the road above it is broken and the streetlight there is off",
                                               "category_id": "C003", "confidence": 0.95, "taluka": "Nanded", "locality": "Itwara"}).json()["id"]
    own(gid)
    client.patch(f"/api/grievances/{gid}/assign", json={"department_id": "D002", "actor": "HUMAN_OFFICER"})
    return gid


def test_demo_check_pipe_then_road_with_the_light_in_parallel(client, case):
    plan = client.get(f"/api/grievances/{case}/tasks").json()["suggested"]
    assert [(p["title"], p["depends_on"]) for p in plan] == [("Repair the water pipe", []), ("Repair the road surface", [0]), ("Inspect and repair the streetlight", [])]
    assert len({p["department_id"] for p in plan}) == 3
    keys = ("title", "department_id", "depends_on", "mandatory", "due_days")
    r = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [{k: p[k] for k in keys} for p in plan]})
    assert r.status_code == 201
    pipe, road, light = r.json()
    assert [t["status"] for t in (pipe, road, light)] == ["READY", "WAITING", "READY"]
    assert road["waiting_for"] == [pipe["id"]] and all(t["owner"] and t["due_at"] for t in (pipe, road, light))
    assert client.post(f"/api/grievances/{case}/tasks", json={"tasks": [{k: plan[0][k] for k in keys}]}).status_code == 409  # no second copy

    r = client.patch(f"/api/tasks/{road['id']}", json={"action": "start"})
    assert r.status_code == 409 and pipe["id"] in r.json()["detail"]
    for t in (pipe, light):  # both run at the same time
        assert client.patch(f"/api/tasks/{t['id']}", json={"action": "start"}).json()["status"] == "IN_PROGRESS"

    # the grievance cannot be resolved while mandatory work is open, by anyone
    for actor in ({"actor": "HUMAN_OFFICER"},):
        r = client.patch(f"/api/grievances/{case}/status", json={"status": "RESOLVED", "note": "all done", **actor})
        assert r.status_code == 409 and road["id"] in r.json()["detail"]
    r = client.patch(f"/api/tasks/{pipe['id']}", json={"action": "complete", "note": "Pipe joint replaced"}).json()
    assert r["now_ready"] == [road["id"]]
    with SessionLocal() as db:
        ready = [e.payload for e in db.scalars(select(WebhookEvent)) if e.payload.get("task_id") == road["id"]]
        assert [p["event"] for p in ready] == ["TASK_WAITING", "TASK_READY"]
    for t in (light, road):
        client.patch(f"/api/tasks/{t['id']}", json={"action": "complete", "note": "Finished and checked"})
    assert client.get(f"/api/grievances/{case}/track").json()["steps"][0]["done"] is True
    assert client.patch(f"/api/grievances/{case}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "all done"}).status_code == 200


def _one(client, gid, dept="D001"):
    return client.post(f"/api/grievances/{gid}/tasks", json={"tasks": [{"title": "Inspect the site", "department_id": dept}]}).json()[0]["id"]


def _move(client, tid, to):
    return client.post(f"/api/tasks/{tid}/transfer", json={"department_id": to, "reason": "Not our work"})


def test_demo_check_a_b_a_is_stopped_and_a_senior_officer_decides(client, case):
    tid = _one(client, case)
    assert _move(client, tid, "D002").status_code == 200
    r = _move(client, tid, "D001")
    assert r.status_code == 409 and "D001 -> D002 -> D001" in r.json()["detail"]
    t = client.get(f"/api/grievances/{case}/tasks").json()["tasks"][0]
    assert t["loop_stopped"] and "Senior Officer" in t["owner"] and t["department_id"] == "D002"
    assert [(m["from"], m["to"], m["outcome"]) for m in t["transfers"]] == [("D001", "D002", "MOVED"), ("D002", "D001", "STOPPED")]
    with SessionLocal() as db:
        assert db.scalar(select(Alert.id).where(Alert.type == "HANDOFF_LOOP", Alert.grievance_id == case))
        assert db.scalar(select(AuditLog.id).where(AuditLog.record_id == case, AuditLog.tool == "transfer_task", AuditLog.outcome == "BLOCKED"))
        assert any(e.payload.get("event") == "HANDOFF_LOOP" and e.webhook_id.endswith("D020") for e in db.scalars(select(WebhookEvent)))
    as_("D002")
    assert _move(client, tid, "D009").status_code == 409                                              # still stopped for departments
    assert client.patch(f"/api/tasks/{tid}", json={"action": "start"}).status_code == 409
    as_("D020")                                                                                       # the coordination cell decides
    r = _move(client, tid, "D001").json()
    assert (r["department_id"], r["loop_stopped"], r["transfers"][-1]["outcome"]) == ("D001", False, "DECIDED")
    as_("D001")
    assert client.patch(f"/api/tasks/{tid}", json={"action": "start"}).status_code == 200
    assert _move(client, tid, "D002").status_code == 200  # after the decision the count starts again
    as_("D002")
    assert _move(client, tid, "D001").status_code == 409


def test_longer_loops_and_wandering_are_stopped_but_real_progress_resets(client, case):
    a = _one(client, case)
    assert [_move(client, a, d).status_code for d in ("D002", "D003", "D001")] == [200, 200, 409]
    b = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [{"title": "Second job", "department_id": "D001"}]}).json()[0]["id"]
    assert [_move(client, b, d).status_code for d in ("D002", "D003", "D004", "D005")] == [200, 200, 200, 409]
    c = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [{"title": "Third job", "department_id": "D001"}]}).json()[0]["id"]
    assert _move(client, c, "D002").status_code == 200
    client.patch(f"/api/tasks/{c}", json={"action": "start"})
    client.patch(f"/api/tasks/{c}", json={"action": "progress", "note": "Pipe repaired, road can follow"})
    assert _move(client, c, "D001").status_code == 200  # handing back finished work is not a loop


def test_only_starting_a_task_does_not_hide_a_loop(client, case):
    tid = _one(client, case)
    _move(client, tid, "D002")
    client.patch(f"/api/tasks/{tid}", json={"action": "start"})
    assert _move(client, tid, "D001").status_code == 409


def test_who_may_do_what(client, case):
    tid = _one(client, case, "D009")
    as_("D009")  # sees the case because of its task, may work on it, may not decide the case
    assert client.get(f"/api/grievances/{case}").status_code == 200
    assert [t["id"] for t in client.get("/api/tasks").json() if t["grievance_id"] == case] == [tid]
    assert client.patch(f"/api/tasks/{tid}", json={"action": "start"}).status_code == 200
    assert client.patch(f"/api/grievances/{case}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "x"}).status_code == 403
    assert client.patch(f"/api/tasks/{tid}", json={"action": "cancel", "note": "not needed"}).status_code == 403
    as_("D002")  # leads the case, but the task belongs to D009
    assert client.patch(f"/api/tasks/{tid}", json={"action": "complete", "note": "done"}).status_code == 403
    assert client.patch(f"/api/tasks/{tid}", json={"action": "cancel", "note": "not needed after all"}).status_code == 200
    as_("D005")
    assert client.get(f"/api/grievances/{case}").status_code == 403


def test_bad_plans_change_nothing(client, case):
    for bad in ({"title": "Good one", "department_id": "D999"}, {"title": "Good one", "department_id": "D001", "depends_on": [0]},
                {"title": "Good one", "department_id": "D001", "depends_on": ["TSK-99999"]}):
        r = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [bad]})
        assert r.status_code == 422
    r = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [{"title": "Fine", "department_id": "D001"}, {"title": "Bad", "department_id": "D999"}]})
    assert r.status_code == 422
    with SessionLocal() as db:
        assert db.scalar(select(CaseTask.id).where(CaseTask.grievance_id == case)) is None


def test_the_ai_and_department_callbacks_cannot_skip_open_tasks(client):
    from app.agents.action import run_auto
    from app.services.llm import get_llm

    as_admin()
    gid = client.post("/api/grievances", json={"raw_text": "Pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Nanded"}).json()["id"]
    with SessionLocal() as db:
        wo = run_auto(db, get_llm(), db.get(Grievance, gid), [])["work_order_id"]
    _one(client, gid, "D002")
    r = client.post("/mock-webhooks/MOCK-WEBHOOK-D001/complete", json={"work_order_id": wo, "note": "Filled"}).json()
    assert r["outcome"] == "officer_must_verify" and r["status"] != "RESOLVED"


def test_the_suggested_plan_reads_whole_words(client):
    from app.services.tasks import suggest_plan

    with SessionLocal() as db:
        policy.activate(db, "V2", policy.supplied_files("V2"), "tester")  # V2 adds a category for fallen trees
        g = Grievance(id="X", raw_text="The streetlight abroad is off and wastewater smells", taluka="Nanded")
        assert suggest_plan(db, g) == []
        g.raw_text = "A tree fell on the road"
        assert [p["title"] for p in suggest_plan(db, g)] == ["Repair the road surface", "Remove the tree or branch"]


def _account(username, name, dept, level, talukas=()):
    from app.db.models import Officer

    with SessionLocal() as db:
        if not db.scalar(select(Officer.id).where(Officer.username == username)):
            db.add(Officer(username=username, name=name, role="OFFICER", department_id=dept, talukas=list(talukas), level=level, password_hash="x"))
            db.commit()


def _task(client, gid, tid):
    return next(t for t in client.get(f"/api/grievances/{gid}/tasks").json()["tasks"] if t["id"] == tid)


def test_a_task_shows_its_real_officer_its_state_and_its_times(client, case):
    _account("duty-road", "Duty Road", "D001", "DUTY", ["Nanded"])
    _account("duty-far", "Duty Far", "D006", "DUTY", ["Kinwat"])  # does not cover Nanded
    first, second = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [
        {"title": "Inspect the site", "department_id": "D001"}, {"title": "Check the lamp", "department_id": "D006", "depends_on": [0]}]}).json()
    assert (first["owner"], first["assigned_officer"], first["state"]) == ("Duty Road", "duty-road", "READY")
    assert second["assigned_officer"] is None and "Demo" in second["owner"] and second["state"] == "BLOCKED" and second["waiting_for"] == [first["id"]]
    assert first["grievance_id"] == case and first["created_at"] and first["updated_at"]
    as_("D001", name="worker-2")  # a colleague starts the work and becomes responsible
    t = client.patch(f"/api/tasks/{first['id']}", json={"action": "start"}).json()
    assert t["assigned_officer"] == "worker-2" and t["updated_at"] >= first["updated_at"]
    as_admin()
    client.patch(f"/api/tasks/{first['id']}", json={"action": "complete", "note": "Site inspected"})
    assert _task(client, case, second["id"])["state"] == "READY"


def test_the_same_click_twice_does_nothing_twice(client, case):
    a, b = client.post(f"/api/grievances/{case}/tasks", json={"tasks": [
        {"title": "Inspect the site", "department_id": "D001"}, {"title": "Check the lamp", "department_id": "D006", "depends_on": [0]}]}).json()
    url, done = f"/api/tasks/{a['id']}", {"action": "complete", "note": "Site inspected"}
    assert client.patch(url, json={"action": "start"}).status_code == 200 and client.patch(url, json={"action": "start"}).status_code == 409
    assert client.patch(url, json=done).json()["now_ready"] == [b["id"]] and client.patch(url, json=done).status_code == 409
    assert _move(client, a["id"], "D002").status_code == 409  # finished work cannot be handed on
    with SessionLocal() as db:
        ready = [e for e in db.scalars(select(WebhookEvent)) if e.payload.get("task_id") == b["id"] and e.payload["event"] == "TASK_READY"]
        assert len(ready) == 1
        assert len(db.scalars(select(AuditLog.id).where(AuditLog.record_id == case, AuditLog.tool == "task_complete")).all()) == 1


def test_a_stopped_loop_goes_to_the_named_senior_officer(client, case):
    _account("senior-1", "Senior One", "D020", "SENIOR")
    tid = _one(client, case)
    assert _move(client, tid, "D002").status_code == 200 and _move(client, tid, "D001").status_code == 409
    t = _task(client, case, tid)
    assert t["state"] == "STOPPED" and t["assigned_officer"] == "senior-1" and "Senior One" in t["owner"]
    assert [m["outcome"] for m in t["transfers"]] == ["MOVED", "STOPPED"]
    r = client.patch(f"/api/grievances/{case}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "all done"})
    assert r.status_code == 409 and client.get(f"/api/grievances/{case}").json()["status"] not in ("RESOLVED", "CLOSED")
