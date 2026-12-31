"""Live updates: only after a commit, only to people who may see the complaint, and ids only. Also sorting, limits and the scope shown."""
import time
from datetime import timedelta

import pytest
from starlette.websockets import WebSocketDisconnect

from app.db.models import Alert, Grievance, Incident, Officer
from app.db.session import SessionLocal
from app.services import live
from app.utils import utcnow
from tests.test_officers_and_scope import PW, c, case, login, make  # noqa: F401  (c is a fixture)

URL = "/api/live"


def hello(ws, headers, kind="officer"):
    ws.send_json({"kind": kind, "token": headers["Authorization"][7:]})
    assert ws.receive_json() == {"type": "ready"}


def until(ws, gid, key="ids"):
    """The next message that names this complaint."""
    for _ in range(12):
        m = ws.receive_json()
        if gid in m.get(key, ()):
            return m
    raise AssertionError(f"{gid} was not announced")


def assign(c, gid, dept):  # noqa: F811
    r = c.patch(f"/api/grievances/{gid}/assign", headers={"X-Officer-Token": "machine-token"}, json={"actor": "HUMAN_OFFICER", "department_id": dept})
    assert r.status_code == 200, r.text


def ids_seen(ws, c, headers):  # noqa: F811
    """Everything announced so far; a last visible change marks the end."""
    end, seen = case(c), set()
    while end not in seen:
        m = ws.receive_json()
        seen |= set(m.get("ids", ())) | set(m.get("gone", ()))
    return seen - {end}


def test_a_new_complaint_reaches_its_department_only(c):  # noqa: F811
    admin = login(c, "boss")
    d3, d5 = make(c, admin, "live.d003", "D003"), make(c, admin, "live.d005", "D005")
    with c.websocket_connect(URL) as a, c.websocket_connect(URL) as b, c.websocket_connect(URL) as w:
        hello(a, admin), hello(b, d3), hello(w, d5)
        gid = case(c)
        assert gid in until(a, gid)["ids"]
        m = until(b, gid, "arrived")
        assert set(m) == {"type", "topics", "ids", "arrived", "gone", "at"} and "Garbage" not in str(m)  # numbers only
        light = case(c, "C009")
        assert until(w, light, "arrived")["ids"] == [light]  # the other department heard nothing about the garbage case
        assert light not in ids_seen(b, c, d3)


def test_a_moved_complaint_leaves_one_list_and_enters_the_other(c):  # noqa: F811
    admin = login(c, "boss")
    d3, d5 = make(c, admin, "live.d003", "D003"), make(c, admin, "live.d005", "D005")
    gid = case(c)
    with c.websocket_connect(URL) as b, c.websocket_connect(URL) as w:
        hello(b, d3), hello(w, d5)
        assign(c, gid, "D005")
        assert until(b, gid, "gone")["arrived"] == []
        assert until(w, gid, "arrived")


def test_nothing_is_published_before_the_commit_or_after_a_rollback(monkeypatch):
    got = []
    monkeypatch.setattr(live, "publish", got.append)
    with SessionLocal() as s:
        s.add(Alert(type="SLA_RISK", message="test"))
        s.flush()
        assert not got
        s.rollback()
        s.commit()
        assert not got
        a = Alert(type="SLA_RISK", message="test")
        s.add(a)
        s.commit()
        assert [x.topics for x in got] == [{"alerts"}]
        s.delete(a)
        s.commit()


def test_a_fault_in_live_updates_never_stops_saving(monkeypatch):
    monkeypatch.setattr(live, "TOPICS", None)
    with SessionLocal() as s:
        a = Alert(type="SLA_RISK", message="kept")
        s.add(a)
        s.commit()
        assert s.get(Alert, a.id)
        s.delete(a)
        s.commit()


@pytest.mark.parametrize("first", ["nonsense", "{}", '{"kind": "officer", "token": "forged.token"}', '{"kind": "admin", "token": "x"}', '[1]'])
def test_no_connection_without_a_valid_sign_in(c, first):  # noqa: F811
    with c.websocket_connect(URL) as ws:
        ws.send_text(first)
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code in (4400, 4401)


def test_another_website_cannot_connect(c):  # noqa: F811
    with pytest.raises(WebSocketDisconnect), c.websocket_connect(URL, headers={"origin": "https://evil.example"}) as ws:
        ws.receive_json()


def person(c, phone):  # noqa: F811
    r = c.post("/api/auth/register", json={"name": "Live Person", "phone": phone, "password": "citizen-pass"})
    if r.status_code != 201:
        r = c.post("/api/auth/login", json={"phone": phone, "password": "citizen-pass"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_a_citizen_hears_only_about_their_own_complaint(c):  # noqa: F811
    from app.db.models import User

    one, two = person(c, "9822200001"), person(c, "9822200002")
    mine, other = case(c), case(c)
    with SessionLocal() as s:
        users = {u.phone: u.id for u in s.query(User).filter(User.phone.in_(["9822200001", "9822200002"]))}
        s.get(Grievance, mine).user_id, s.get(Grievance, other).user_id = users["9822200001"], users["9822200002"]
        s.commit()
    with c.websocket_connect(URL) as ws:
        hello(ws, one, "citizen")
        assign(c, other, "D003")
        assign(c, mine, "D003")
        m = ws.receive_json()
        assert m["ids"] == [mine] and set(m["topics"]) <= {"grievances", "messages", "photos", "tasks"}
    with c.websocket_connect(URL) as ws:  # a citizen's token does not open the officer stream, nor the other way round
        ws.send_json({"kind": "officer", "token": two["Authorization"][7:]})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_a_deactivated_officer_is_disconnected(c):  # noqa: F811
    admin = login(c, "boss")
    h = make(c, admin, "live.gone", "D003")
    try:
        with c.websocket_connect(URL) as ws:
            hello(ws, h)
            with SessionLocal() as s:
                s.query(Officer).filter(Officer.username == "live.gone").one().active = False
                s.commit()
            case(c)
            with pytest.raises(WebSocketDisconnect) as e:
                ws.receive_json()
            assert e.value.code == 4401
    finally:
        with SessionLocal() as s:
            s.query(Officer).filter(Officer.username == "live.gone").one().active = True
            s.commit()


def test_closed_pages_are_forgotten(c):  # noqa: F811
    before = live.connections()
    with c.websocket_connect(URL) as ws:
        hello(ws, login(c, "boss"))
        assert live.connections() == before + 1
    for _ in range(50):
        if live.connections() == before:
            break
        time.sleep(0.05)
    assert live.connections() == before


def test_a_group_change_is_announced(c):  # noqa: F811
    admin = login(c, "boss")
    gid = case(c)
    with SessionLocal() as s:
        s.add(Incident(id="INC-00901", category_id="C006", taluka="Nanded", member_count=1))
        s.flush()
        s.get(Grievance, gid).incident_id = "INC-00901"
        s.commit()
    with c.websocket_connect(URL) as ws:
        hello(ws, admin)
        assert c.post("/api/incidents/INC-00901/confirm", headers=admin, json={}).status_code == 200
        assert "incidents" in until(ws, gid)["topics"]
    row = next(i for i in c.get("/api/incidents", headers=admin).json() if i["id"] == "INC-00901")
    with SessionLocal() as s:
        assert row["priority"] == s.get(Grievance, gid).priority_score


# ---------- sorting, limits, scope ----------

def test_sorting_and_pages_hide_nothing(c):  # noqa: F811
    admin = login(c, "boss")
    made = [case(c, cid) for cid in ("C006", "C009", "C001", "C006", "C003")]
    with SessionLocal() as s:
        for n, gid in enumerate(made):
            g = s.get(Grievance, gid)
            g.created_at, g.due_at = utcnow() + timedelta(minutes=n), utcnow() + timedelta(days=-900 + 10 * ((n * 2) % 5))
        s.get(Grievance, made[0]).status = "CLOSED"
        s.commit()
        due = {g: s.get(Grievance, g).due_at for g in made[1:]}

    def ids(**p):
        r = c.get("/api/grievances", headers=admin, params={"limit": 500, **p})
        assert r.status_code == 200, r.text
        return [g["id"] for g in r.json()]

    assert ids(sort="newest")[:5] == made[::-1]
    assert ids(sort="oldest")[-5:] == made
    assert [i for i in ids(sort="deadline") if i in due] == sorted(due, key=due.get)
    assert ids(sort="deadline").index(made[0]) > max(ids(sort="deadline").index(i) for i in made[1:])  # finished: after all open ones
    assert ids() == ids(sort="priority")
    score = [g["priority_score"] or -1 for g in c.get("/api/grievances?limit=500", headers=admin).json()]
    assert score == sorted(score, reverse=True)
    assert made[0] not in ids(open_only=True) and set(made[1:]) <= set(ids(open_only=True))
    everything = ids()
    paged = [i for page in range(0, len(everything), 7) for i in ids(limit=7, offset=page)]
    assert paged == everything and len(set(paged)) == len(paged)
    assert c.get("/api/grievances?sort=anything", headers=admin).status_code == 422
    r = c.patch(f"/api/grievances/{made[1]}/assign", headers={"X-Officer-Token": "machine-token"}, json={"actor": "HUMAN_OFFICER", "department_id": "D005"})
    assert r.status_code == 200 and ids(sort="updated")[0] == made[1]


def test_the_department_filter_includes_cases_that_wait_for_a_person(c):  # noqa: F811
    admin = login(c, "boss")
    gid = case(c, conf=0.4)
    get = lambda **p: {g["id"] for g in c.get("/api/grievances", headers=admin, params={"limit": 500, **p}).json()}  # noqa: E731
    assert gid in get(department_id="D003") and gid in get(department_id="none") and gid not in get(department_id="D005")
    assign(c, gid, "D003")
    assert gid in get(department_id="D003") and gid not in get(department_id="none")


def test_the_dashboard_says_what_it_covers(c):  # noqa: F811
    admin = login(c, "boss")
    d3 = make(c, admin, "live.d003", "D003")
    s = c.get("/api/officer/summary", headers=d3).json()["scope"]
    assert (s["department_id"], s["district"], s["talukas"]) == ("D003", False, []) and "Sanitation" in s["department"]
    assert c.get("/api/officer/summary", headers=admin).json()["scope"]["district"] is True


def test_a_senior_officer_sees_an_escalated_case_whose_place_is_unknown(c):  # noqa: F811
    admin = login(c, "boss")
    h = make(c, admin, "live.senior", "D020", ["Kinwat"])
    gid = case(c, taluka=None)
    assert c.get(f"/api/grievances/{gid}", headers=h).status_code == 403
    with SessionLocal() as s:
        s.get(Grievance, gid).assigned_officer = "live.senior"
        s.commit()
    assert c.get(f"/api/grievances/{gid}", headers=h).status_code == 200
    assert login(c, "live.senior", PW)
