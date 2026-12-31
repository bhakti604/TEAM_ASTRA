"""Logins: citizens must sign in to file/track (and only see their own complaints); the admin console
needs the ADMIN_USERNAME / ADMIN_PASSWORD_HASH credentials. Uses `anon_client` = real access control."""
import pytest

from app.api import auth as auth_mod
from app.config import settings
from app.services import ratelimit
from app.services.passwords import hash_password, make_token, read_token, verify_password

ADMIN_USER, ADMIN_PW = "nanded-admin", "correct horse battery staple"
OFFICER_PATHS = [("get", "/api/grievances"), ("get", "/api/officer/summary"), ("get", "/api/alerts"),
                 ("get", "/api/audit-logs"), ("get", "/api/ledger"), ("post", "/api/kavach/run"),
                 ("get", "/api/drill/status"), ("get", "/api/sla/insights"), ("get", "/api/history"),
                 ("get", "/api/events/recent"), ("get", "/api/eval/latest"), ("get", "/api/incidents")]


@pytest.fixture(autouse=True)
def _admin(monkeypatch):
    monkeypatch.setattr(settings, "admin_username", ADMIN_USER)
    monkeypatch.setattr(settings, "admin_password_hash", hash_password(ADMIN_PW))
    ratelimit.reset()


def _register(c, phone, name="Asha Patil", pw="secret-pass-1"):
    r = c.post("/api/auth/register", json={"name": name, "phone": phone, "password": pw})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_password_hash_and_token_roundtrip():
    h = hash_password("abc12345")
    assert h.startswith("scrypt$") and verify_password("abc12345", h) and not verify_password("abc12346", h)
    t = make_token("7", "citizen", 1)
    assert read_token(t)["sub"] == "7" and read_token(t + "x") is None and read_token("junk") is None
    assert read_token(make_token("7", "citizen", -1)) is None  # expired


def test_admin_endpoints_always_need_admin_login(anon_client):
    for method, path in OFFICER_PATHS:
        r = getattr(anon_client, method)(path, **({"json": {}} if method == "post" else {}))
        assert r.status_code == 401, (path, r.status_code)
    assert anon_client.post("/api/auth/officer/login", json={"username": ADMIN_USER, "password": "nope"}).status_code == 401
    assert anon_client.post("/api/auth/officer/login", json={"username": "admin", "password": ADMIN_PW}).status_code == 401
    tok = anon_client.post("/api/auth/officer/login", json={"username": ADMIN_USER, "password": ADMIN_PW}).json()["token"]
    assert anon_client.get("/api/officer/summary", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    assert anon_client.get("/api/officer/summary", headers={"X-Officer-Token": tok}).status_code == 200
    assert anon_client.get(f"/api/events/recent?token={tok}").status_code == 200  # EventSource style
    assert anon_client.get("/api/auth/officer/me", headers={"Authorization": f"Bearer {tok}"}).json()["name"] == ADMIN_USER


def test_no_admin_credentials_means_nobody_gets_in(anon_client, monkeypatch):
    monkeypatch.setattr(settings, "admin_password_hash", "")
    assert anon_client.post("/api/auth/officer/login", json={"username": ADMIN_USER, "password": ""}).status_code == 422
    assert anon_client.post("/api/auth/officer/login", json={"username": ADMIN_USER, "password": ADMIN_PW}).status_code == 401
    assert anon_client.get("/api/officer/summary").status_code == 401


def test_citizen_token_never_opens_the_admin_console(anon_client):
    h = _register(anon_client, "9811111111")
    assert anon_client.get("/api/officer/summary", headers=h).status_code == 401
    assert anon_client.get("/api/grievances", headers=h).status_code == 401


def test_filing_needs_a_citizen_login(anon_client):
    assert anon_client.post("/api/intake/draft", json={"text": "Garbage not collected near Itwara, Nanded"}).status_code == 401
    assert anon_client.get("/api/me/complaints").status_code == 401
    assert anon_client.get("/api/health").status_code == 200
    assert anon_client.get("/api/categories").status_code == 200


def test_citizen_files_tracks_and_only_sees_own_complaints(anon_client):
    a = _register(anon_client, "9822222222", name="Asha")
    d = anon_client.post("/api/intake/draft", json={"text": "Household waste not collected near Itwara, Nanded"},
                         headers=a).json()
    s = anon_client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}, headers=a)
    assert s.status_code == 201
    gid = s.json()["grievance"]["id"]
    assert anon_client.get(f"/api/grievances/{gid}/track", headers=a).status_code == 200
    mine = anon_client.get("/api/me/complaints", headers=a).json()
    assert [m["id"] for m in mine] == [gid]

    b = _register(anon_client, "9833333333", name="Bharat")
    assert anon_client.get(f"/api/grievances/{gid}/track", headers=b).status_code == 404  # not B's complaint
    assert anon_client.post(f"/api/grievances/{gid}/dispute", json={"reason": "It is not fixed at all"}, headers=b).status_code == 404
    assert anon_client.get("/api/me/complaints", headers=b).json() == []
    # B cannot submit A's draft either
    d2 = anon_client.post("/api/intake/draft", json={"text": "Streetlight off near Vazirabad, Nanded"}, headers=a).json()
    assert anon_client.post("/api/intake/submit", json={"draft_id": d2["draft_id"], "draft": d2["draft"]},
                            headers=b).status_code == 404


def test_register_and_login_rules(anon_client):
    assert anon_client.post("/api/auth/register", json={"name": "X Y", "phone": "12345", "password": "longenough"}).status_code == 422
    assert anon_client.post("/api/auth/register", json={"name": "X Y", "phone": "9844444444", "password": "short"}).status_code == 422
    _register(anon_client, "+91 98444 44444", name="Chetan")
    dup = anon_client.post("/api/auth/register", json={"name": "Other", "phone": "9844444444", "password": "longenough"})
    assert dup.status_code == 409
    ok = anon_client.post("/api/auth/login", json={"phone": "9844444444", "password": "secret-pass-1"})
    assert ok.status_code == 200 and ok.json()["user"]["name"] == "Chetan"
    assert "9844444444" not in ok.text  # the number is only shown masked
    assert anon_client.post("/api/auth/login", json={"phone": "9844444444", "password": "wrong"}).status_code == 401


def test_too_many_failed_logins_are_blocked(anon_client):
    for _ in range(auth_mod.MAX_FAILS):
        assert anon_client.post("/api/auth/officer/login", json={"username": ADMIN_USER, "password": "guess"}).status_code == 401
    r = anon_client.post("/api/auth/officer/login", json={"username": ADMIN_USER, "password": ADMIN_PW})
    assert r.status_code == 429  # even the right password waits out the lock
