"""Acting on a duplicate group: the answer must say exactly what happened, and only citizens whose complaint changed hear of it."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.api.auth import require_officer
from app.main import app
from app.db.models import AuditLog, Notification
from app.db.session import SessionLocal
from app.services import incidents, policy
from tests.conftest import own
from tests.test_ext4_evidence import NOW, citizen, jpeg, officer, scene, who

pytestmark = pytest.mark.usefixtures("own_db")


@pytest.fixture(scope="module", autouse=True)
def v4(own_db):
    with SessionLocal() as db:
        for v in ("V2", "V3", "V4"):
            policy.activate(db, v, policy.supplied_files(v), "tester")


@pytest.fixture
def group(client):
    ids = []
    for _ in range(3):
        ids.append(client.post("/api/grievances", json={"raw_text": "Garbage not collected", "category_id": "C006", "confidence": 0.5, "taluka": "Loha", "locality": "Loha Town",
                                                        "contact": "9876500000"}).json()["id"])
        own(ids[-1])
    i = client.post("/api/incident-links", json={"grievance_id": ids[0], "other_id": ids[1]}).json()["id"]
    client.post("/api/incident-links", json={"grievance_id": ids[2], "other_id": ids[0]})
    return i, ids


_seed = iter(range(200, 400))


def prove(client, gid):
    s = next(_seed)
    citizen(client, gid, jpeg(scene(s, hole=True), at=NOW))
    assert officer(client, gid, jpeg(scene(s, shift=25), at=NOW + timedelta(hours=1)))["verdict"] == "PLAUSIBLE"
    before = app.dependency_overrides.get(require_officer)
    who("officer-a")  # only a signed-in person may decide about photos
    r = client.post(f"/api/grievances/{gid}/evidence/decision", json={"accept": True})
    if before:
        app.dependency_overrides[require_officer] = before
    else:
        del app.dependency_overrides[require_officer]
    assert r.json()["decision"] == "ACCEPTED"


def told(gid):
    with SessionLocal() as db:
        return list(db.scalars(select(Notification.event).where(Notification.grievance_id == gid, Notification.event == "resolved", Notification.channel == "in_app")))


def status(client, gid):
    return client.get(f"/api/grievances/{gid}").json()["status"]


def resolve(client, i):
    return client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Garbage lifted"}).json()


def test_zero_partial_and_full(client, group):
    i, ids = group
    was = [status(client, g) for g in ids]
    r = resolve(client, i)
    assert (r["done"], r["failed"], r["notified"], r["pending"], [s["id"] for s in r["skipped"]]) == ([], [], [], ids, ids)
    assert all("before and an after photo" in s["reason"] for s in r["skipped"]) and r["status"] == "CONFIRMED"
    assert [status(client, g) for g in ids] == was and not any(told(g) for g in ids)

    prove(client, ids[0])
    r = resolve(client, i)
    assert r["done"] == r["notified"] == [ids[0]] and r["pending"] == [s["id"] for s in r["skipped"]] == ids[1:] and r["status"] == "CONFIRMED"
    assert [len(told(g)) for g in ids] == [1, 0, 0]

    prove(client, ids[1])
    prove(client, ids[2])
    r = resolve(client, i)
    assert r["done"] == r["notified"] == ids[1:] and r["pending"] == [] and r["status"] == "RESOLVED"
    assert r["skipped"] == [{"id": ids[0], "reason": "already resolved"}]
    assert [len(told(g)) for g in ids] == [1, 1, 1]  # the first citizen is not told twice
    with SessionLocal() as db:
        rows = list(db.scalars(select(AuditLog.summary).where(AuditLog.record_id == i, AuditLog.tool == "incident_resolve").order_by(AuditLog.id)))
    assert ["0 done, 3 skipped, 0 failed, 3 still open, 0 citizens told" in rows[0], "1 done, 2 skipped" in rows[1], "2 done, 1 skipped, 0 failed, 0 still open, 2 citizens told" in rows[2]] == [True] * 3
    assert {client.get(f"/api/grievances/{g}/track").json()["id"] for g in ids} == set(ids)  # every number still exists


def test_everything_at_once(client, group):
    i, ids = group
    for g in ids:
        prove(client, g)
    r = resolve(client, i)
    assert r["done"] == r["notified"] == ids and r["skipped"] == r["failed"] == r["pending"] == []


def test_a_technical_error_is_reported_as_failed_and_the_others_go_on(client, group, monkeypatch):
    i, ids = group
    for g in ids:
        prove(client, g)
    real = incidents.set_status

    def broken(db, g, *a, **kw):
        if g.id == ids[1]:
            g.status = "RESOLVED"  # half-done work must not be saved
            raise RuntimeError("secret detail")
        return real(db, g, *a, **kw)

    monkeypatch.setattr(incidents, "set_status", broken)
    r = resolve(client, i)
    assert r["done"] == r["notified"] == [ids[0], ids[2]] and [f["id"] for f in r["failed"]] == r["pending"] == [ids[1]]
    assert "secret" not in str(r) and status(client, ids[1]) != "RESOLVED" and told(ids[1]) == [] and r["status"] == "CONFIRMED"


def test_resolved_but_the_message_broke(client, group, monkeypatch):
    from app.services import actions

    i, ids = group
    for g in ids:
        prove(client, g)
    real = actions.notify_citizen

    def broken(db, g, *a, **kw):
        if g.id == ids[2]:
            raise RuntimeError("no connection")
        return real(db, g, *a, **kw)

    monkeypatch.setattr(actions, "notify_citizen", broken)
    r = resolve(client, i)
    assert r["done"] == ids and r["notified"] == ids[:2] and r["failed"] == []  # honest: resolved, but this citizen was not told
    assert status(client, ids[2]) == "RESOLVED" and told(ids[2]) == []


def test_group_assignment_uses_the_same_answer(client, group):
    i, ids = group
    r = client.post(f"/api/incidents/{i}/assign", json={"department_id": "D003"}).json()
    assert r["action"] == "assign" and r["done"] == r["notified"] == r["pending"] == ids
    r = client.post(f"/api/incidents/{i}/assign", json={"department_id": "D999"}).json()
    assert r["done"] == r["notified"] == [] and len(r["skipped"]) == 3
