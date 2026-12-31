"""Individual officer accounts, identity from the session, and department / taluka limits. Real sign-ins only."""
import pytest

from app.config import settings
from app.db.models import AuditLog, Department, Grievance
from app.db.session import SessionLocal
from app.services import ratelimit
from app.services.passwords import hash_password

PW = "a-long-test-password"


@pytest.fixture
def c(anon_client, monkeypatch):
    monkeypatch.setattr(settings, "admin_username", "boss")
    monkeypatch.setattr(settings, "admin_password_hash", hash_password(PW))
    monkeypatch.setattr(settings, "officer_access_token", "machine-token")
    ratelimit.reset()
    return anon_client


def login(c, user, pw=PW):
    r = c.post("/api/auth/officer/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def make(c, admin, username, dept, talukas=(), role="OFFICER"):
    r = c.post("/api/officers", headers=admin, json={"username": username, "name": username.title(), "department_id": dept,
                                                      "talukas": list(talukas), "password": PW, "role": role})
    assert r.status_code in (201, 409), r.text
    return login(c, username)


def case(c, cid="C006", taluka="Nanded", conf=0.5):
    r = c.post("/api/grievances", headers={"X-Officer-Token": "machine-token"},
               json={"raw_text": "Garbage has not been collected here", "category_id": cid, "confidence": conf, "taluka": taluka})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_only_administrators_manage_accounts(c):
    admin = login(c, "boss")
    off = make(c, admin, "asha.d003", "D003")
    assert c.post("/api/officers", headers=off, json={"username": "x1234", "name": "Xx", "department_id": "D003", "password": PW}).status_code == 403
    assert c.post("/api/officers", headers=admin, json={"username": "nodept", "name": "No", "password": PW}).status_code == 422
    assert c.post("/api/officers", headers=admin, json={"username": "short", "name": "Sh", "department_id": "D003", "password": "tiny"}).status_code == 422
    assert c.post("/api/officers", headers=admin, json={"username": "boss", "name": "Fake", "department_id": "D003", "password": PW}).status_code == 409
    assert "password" not in c.get("/api/officers", headers=admin).text


def test_the_audit_log_names_the_signed_in_officer_not_what_the_request_claims(c):
    admin = login(c, "boss")
    off = make(c, admin, "asha.d003", "D003")
    gid = case(c)
    r = c.patch(f"/api/grievances/{gid}/assign", headers=off, json={"officer_id": "SOMEONE-ELSE", "actor": "HUMAN_OFFICER", "department_id": "D003"})
    assert r.status_code == 200
    with SessionLocal() as s:
        rows = s.query(AuditLog).filter(AuditLog.record_id == gid, AuditLog.actor == "HUMAN_OFFICER").all()
        assert rows and {x.agent for x in rows} == {"asha.d003"}
    ai = {"actor": "AI_SYSTEM", "model": "m", "confidence": 1, "reason": "r", "department_id": "D003"}
    assert c.patch(f"/api/grievances/{gid}/assign", headers=off, json=ai).status_code == 403
    assert c.patch(f"/api/grievances/{gid}/assign", headers=admin, json=ai).status_code == 403


def test_department_and_taluka_limits(c):
    admin = login(c, "boss")
    waste, water = make(c, admin, "asha.d003", "D003"), make(c, admin, "vijay.d002", "D002")
    kinwat = make(c, admin, "kiran.kinwat", "D003", ["Kinwat"])
    gid = case(c)
    assert gid in {g["id"] for g in c.get("/api/grievances?limit=500", headers=waste).json()}
    assert gid not in {g["id"] for g in c.get("/api/grievances?limit=500", headers=water).json()}
    for path in ("", "/why", "/notifications", "/photos"):
        assert c.get(f"/api/grievances/{gid}{path}", headers=waste).status_code == 200, path
        assert c.get(f"/api/grievances/{gid}{path}", headers=water).status_code == 403, path
        assert c.get(f"/api/grievances/{gid}{path}", headers=kinwat).status_code == 403, path
    assert c.get(f"/api/sla/grievances/{gid}", headers=water).status_code == 403
    for method, path, body in (("patch", "assign", {"department_id": "D002"}), ("patch", "status", {"status": "RESOLVED", "note": "x"}),
                               ("patch", "category", {"category_id": "C007", "reason": "why"}), ("post", "escalate", {"reason": "why"}),
                               ("post", "draft-reply", {}), ("post", "reply", {"message": "hello"})):
        assert getattr(c, method)(f"/api/grievances/{gid}/{path}", headers=water, json=body).status_code == 403, path
    assert c.post("/api/work-orders", headers=water, json={"grievance_id": gid, "details": "go there"}).status_code == 403
    assert c.get("/api/officer/summary", headers=water).json()["open"] < c.get("/api/officer/summary", headers=admin).json()["open"]


@pytest.mark.parametrize("method,path", [("get", "/api/audit-logs"), ("get", "/api/ledger"), ("post", "/api/ledger/demo-tamper"), ("post", "/api/kavach/run"),
                                         ("post", "/api/drill/start"), ("post", "/api/sla/run"), ("get", "/mock-webhooks/events"), ("post", "/api/ask")])
def test_district_and_admin_tools_are_closed_to_department_officers(c, method, path):
    off = make(c, login(c, "boss"), "asha.d003", "D003")
    r = getattr(c, method)(path, headers=off, **({"json": {"question": "How many complaints?"}} if method == "post" else {}))
    assert r.status_code == 403, (path, r.status_code)


def test_assigning_a_named_officer_checks_department_and_area(c):
    admin = login(c, "boss")
    make(c, admin, "asha.d003", "D003")
    make(c, admin, "vijay.d002", "D002")
    make(c, admin, "kiran.kinwat", "D003", ["Kinwat"])
    gid = case(c)
    url = f"/api/grievances/{gid}/assign"
    assert "does not work in" in c.patch(url, headers=admin, json={"department_id": "D003", "officer_username": "vijay.d002"}).json()["detail"]
    assert "does not cover Nanded" in c.patch(url, headers=admin, json={"department_id": "D003", "officer_username": "kiran.kinwat"}).json()["detail"]
    ok = c.patch(url, headers=admin, json={"department_id": "D003", "officer_username": "asha.d003"}).json()
    assert ok["assigned_officer"] == "asha.d003" and ok["assignee"] == "Asha.D003"
    mine = c.get("/api/grievances?mine=true", headers=login(c, "asha.d003")).json()
    assert gid in {g["id"] for g in mine}


def test_department_jurisdiction_is_enforced(c):
    admin = login(c, "boss")
    gid = case(c, taluka="Kinwat")
    with SessionLocal() as s:
        d = s.get(Department, "D001")
        keep, d.jurisdiction_talukas = d.jurisdiction_talukas, ["Nanded"]
        s.commit()
    try:
        r = c.patch(f"/api/grievances/{gid}/assign", headers=admin, json={"department_id": "D001"})
        assert r.status_code == 422 and "does not cover Kinwat" in r.json()["detail"]
        auto = case(c, cid="C001", taluka="Kinwat", conf=0.99)
        with SessionLocal() as s:
            assert s.get(Grievance, auto).gate_rule == "R10_OUT_OF_JURISDICTION"
    finally:
        with SessionLocal() as s:
            s.get(Department, "D001").jurisdiction_talukas = keep
            s.commit()


def test_deactivation_and_password_change_end_sessions_at_once(c):
    admin = login(c, "boss")
    off = make(c, admin, "temp.officer", "D003")
    assert c.get("/api/auth/officer/me", headers=off).status_code == 200
    assert c.patch("/api/officers/temp.officer", headers=admin, json={"password": "another-long-password"}).status_code == 200
    assert c.get("/api/auth/officer/me", headers=off).status_code == 401
    off = login(c, "temp.officer", "another-long-password")
    c.patch("/api/officers/temp.officer", headers=admin, json={"active": False})
    assert c.get("/api/auth/officer/me", headers=off).status_code == 401
    assert c.post("/api/auth/officer/login", json={"username": "temp.officer", "password": "another-long-password"}).status_code == 401


def test_a_stranger_cannot_lock_the_real_officer_out(c, monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    for _ in range(12):
        c.post("/api/auth/officer/login", headers={"X-Forwarded-For": "203.0.113.9"}, json={"username": "boss", "password": "guess"})
    blocked = c.post("/api/auth/officer/login", headers={"X-Forwarded-For": "203.0.113.9"}, json={"username": "boss", "password": PW})
    fine = c.post("/api/auth/officer/login", headers={"X-Forwarded-For": "198.51.100.7"}, json={"username": "boss", "password": PW})
    assert blocked.status_code == 429 and fine.status_code == 200


def test_forwarded_address_is_ignored_unless_behind_a_proxy(c):
    for i in range(9):
        r = c.post("/api/auth/officer/login", headers={"X-Forwarded-For": f"10.0.0.{i}"}, json={"username": "boss", "password": "guess"})
    assert r.status_code == 429  # changing the header does not dodge the limit


def test_request_limits(c, monkeypatch):
    monkeypatch.setattr(settings, "rate_limits_enabled", True)
    t = c.post("/api/auth/register", json={"name": "Busy Person", "phone": "9870000001", "password": "password-1"}).json()["token"]
    codes = [c.post("/api/intake/draft", headers={"Authorization": f"Bearer {t}"}, json={"text": "Garbage in Nanded"}).status_code for _ in range(31)]
    assert codes[:30] == [200] * 30 and codes[30] == 429


def test_a_local_officer_signs_in_by_id_or_email_and_stays_in_the_department(anon_client, monkeypatch):
    import pytest

    from app.db.local_officer import create, reset_password
    from app.db.models import Officer
    from app.db.session import SessionLocal

    pw = "only-for-this-test-1"
    assert create("LOCAL777", "Local777@Example.Local", "Local Officer", "D003", pw) == "local777"
    login = lambda u, p=pw: anon_client.post("/api/auth/officer/login", json={"username": u, "password": p})  # noqa: E731
    for name in ("LOCAL777", "local777", "local777@example.local"):
        r = login(name)
        assert r.status_code == 200 and r.json()["user"]["role"] == "OFFICER" and r.json()["user"]["department_id"] == "D003"
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert anon_client.get("/api/officer/summary", headers=h).status_code == 200
    assert anon_client.post("/api/officers", headers=h, json={"username": "x-new", "name": "New", "department_id": "D003", "password": pw}).status_code == 403
    assert login("LOCAL777", "wrong").status_code == 401 and login("nobody@example.local").status_code == 401
    with pytest.raises(SystemExit):  # an account that exists is never changed
        create("local777", None, "Other", "D001", "another-password-1")
    reset_password("LOCAL777", "a-second-password-1")
    assert login("local777").status_code == 401 and login("local777", "a-second-password-1").status_code == 200
    assert anon_client.get("/api/officer/summary", headers=h).status_code == 401  # old sessions end
    with SessionLocal() as db:
        db.add(Officer(username="by-admin", name="By Admin", role="OFFICER", department_id="D003", talukas=[], password_hash="x"))
        db.commit()
    for other in ("by-admin", "nobody"):
        with pytest.raises(SystemExit):
            reset_password(other, pw)
    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(SystemExit):
        create("local778", None, "Other", "D003", pw)
    with pytest.raises(SystemExit):
        reset_password("local777", pw)
