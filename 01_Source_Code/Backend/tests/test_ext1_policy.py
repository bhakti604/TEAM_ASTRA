"""Extension 1 + the policy ZIP: V2 -> V3 -> V4 while the system runs."""
import csv
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.db.models import (AuditLog, CaseEvent, Category, Grievance, HistoryCase, Notification, PolicyVersion, StatusHistory, WebhookEvent,
                           WorkOrder)
from app.db.session import SessionLocal
from app.services import policy
from app.services.policy_pack import PolicyError, build, evaluate_case, parse_files, read_folder
from app.utils import utcnow
from tests.conftest import own

pytestmark = pytest.mark.usefixtures("own_db")
ZIP = policy.SUPPLIED
VERSIONS = ["V2", "V3", "V4"]


def rows(version, name):
    with open(ZIP / version / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------- the engine against an independent reading of the README ----------
@pytest.mark.parametrize("version", VERSIONS)
def test_all_supplied_cases_match_an_independent_reading_of_the_files(version):
    pack = build(version, parse_files(read_folder(ZIP / version)))
    master = {r["category_id"]: r for r in rows(version, "grievance_category_master.csv")}
    local = {(r["category_id"], r["taluka"]): r for r in rows(version, "local_rules.csv")}
    defs = {r["field_id"]: r for r in rows(version, "fields.csv")}
    cases = rows(version, "policy_cases.csv")
    assert len(cases) == 8000
    local_used = invalid_seen = 0
    for c in cases:
        m, rule = master[c["category_id"]], local.get((c["category_id"], c["taluka"]))
        src = rule or {"department_id": m["responsible_department_id"], "sla_days": m["sla_days"], "require_review": "False"}
        local_used += rule is not None
        missing, invalid = [], []
        given = json.loads(c["answers_json"])
        for fid in m["required_fields"].split("|"):
            d, v = defs[fid], given.get(fid)
            if v is None or v == "":
                missing.append(fid)
                continue
            if d["type"] == "integer":
                lo, hi = (int(x) for x in d["constraint"].split(".."))
                good = type(v) is int and lo <= v <= hi
            else:
                good = {"text": lambda: isinstance(v, str) and v.strip() != "", "boolean": lambda: v is True or v is False,
                        "enum": lambda: v in d["constraint"].split("|")}[d["type"]]()
            if not good:
                invalid.append(fid)
        invalid_seen += bool(invalid)
        assert evaluate_case(pack, c) == {
            "department_id": src["department_id"],
            "due_date": (date.fromisoformat(c["submitted_on"]) + timedelta(days=int(src["sla_days"]))).isoformat(),
            "review_required": "True" in (m["sensitive"], m["identity_hiding"], src["require_review"]) or m["auto_resolution_allowed"] == "False",
            "protected": "True" in (m["sensitive"], m["identity_hiding"]), "missing": missing, "invalid": invalid,
            "evidence_mode": m.get("evidence_mode"), "escalation_hours": [int(x) for x in m.get("escalation_hours", "24|12").split("|")],
        }, c["test_id"]
    assert local_used > 100 and invalid_seen > 100  # the comparison really covered both


def _v3_with(column, value, row=0, file="categories"):
    raw = parse_files(read_folder(ZIP / "V3"))
    raw[file][row][column] = value
    return raw


@pytest.mark.parametrize("change,words", [
    (("sla_days", "0"), "above 0"), (("sla_days", "2.5"), "above 0"), (("sensitive", "yes"), "True or False"),
    (("evidence_mode", "photo"), "unknown evidence_mode"), (("default_priority", "URGENT"), "unknown priority"),
    (("taluka", "Pune", 0, "rules"), "unknown taluka"), (("category_id", "C999", 0, "rules"), "unknown category"),
    (("constraint", "9..1", 1, "fields"), "range"), (("type", "date", 0, "fields"), "unknown type"),
])
def test_other_faults_are_found_too(change, words):
    with pytest.raises(PolicyError) as e:
        build("V3", _v3_with(*change))
    assert any(words in x["message"] and x["row"] for x in e.value.errors)


# ---------- live: one story, in order, on one database ----------
S: dict = {}


def _case(client, category, taluka, *, confidence=0.95, urgency="medium", days_ago=0, **extra):
    r = client.post("/api/grievances", json={"raw_text": "Problem reported by a resident", "category_id": category, "confidence": confidence,
                                             "taluka": taluka, "locality": "Shivaji Nagar", "urgency": urgency, **extra})
    gid = r.json()["id"]
    own(gid)
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        g.created_at -= timedelta(days=days_ago)
        policy.stamp(db, g)
        db.commit()
    return gid


def _snap(gid):
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        db.expunge(g)
        return g


def _activate(client, version, **kw):
    return client.post("/api/policy/activate", json={"version": version, **kw})


def _count(model, *where):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def test_a_before_the_update(client):
    from app.agents.action import run_auto
    from app.services.llm import get_llm

    assert client.get("/api/policy").json()["active"] == "V1"
    S["road"] = _case(client, "C001", "Ardhapur", days_ago=3)          # D001, 5 days in V1; no local rule in V2
    with SessionLocal() as db:
        run_auto(db, get_llm(), db.get(Grievance, S["road"]), [])
    S["chosen"] = _case(client, "C001", "Ardhapur")
    client.patch(f"/api/grievances/{S['chosen']}/assign", json={"department_id": "D020", "actor": "HUMAN_OFFICER"})
    S["done"] = _case(client, "C001", "Ardhapur")
    client.patch(f"/api/grievances/{S['done']}/assign", json={"department_id": "D001", "actor": "HUMAN_OFFICER"})
    client.patch(f"/api/grievances/{S['done']}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Filled"})
    own(S["done"])
    client.post(f"/api/grievances/{S['done']}/confirm", json={})
    S["water"] = _case(client, "C005", "Ardhapur")                      # becomes sensitive in V2
    with SessionLocal() as db:
        run_auto(db, get_llm(), db.get(Grievance, S["water"]), [])
        S["wo"] = db.scalar(select(WorkOrder.id).where(WorkOrder.grievance_id == S["road"]))
    assert _snap(S["done"]).status == "CLOSED" and S["wo"]
    S["before"] = {k: _snap(S[k]) for k in ("road", "chosen", "done", "water")}
    S["history"] = _count(HistoryCase)
    assert S["history"] == 800


def test_b_updates_go_in_order(client):
    assert _activate(client, "V3").status_code == 409
    assert _activate(client, "V9").status_code == 404
    assert client.get("/api/policy").json()["active"] == "V1"


def test_c_a_crash_in_the_middle_changes_nothing(client, monkeypatch):
    before = _count(Category), _count(PolicyVersion), _count(CaseEvent)
    real, calls = policy.reevaluate, []

    def crash(db, g, *a):
        calls.append(g.id)
        if len(calls) == 3:
            raise RuntimeError("power cut")
        return real(db, g, *a)

    monkeypatch.setattr(policy, "reevaluate", crash)
    with SessionLocal() as db, pytest.raises(RuntimeError):
        policy.activate(db, "V2", policy.supplied_files("V2"), "tester")
    assert (_count(Category), _count(PolicyVersion), _count(CaseEvent)) == before
    assert client.get("/api/policy").json()["active"] == "V1"
    g = _snap(S["road"])
    assert (g.assigned_dept, g.due_at) == (S["before"]["road"].assigned_dept, S["before"]["road"].due_at)


def test_d_v2_goes_live_without_restart(client):
    r = _activate(client, "V2")
    assert r.status_code == 200 and r.json()["result"] == "activated"
    assert client.get("/api/policy").json()["active"] == "V2"
    old, g = S["before"]["road"], _snap(S["road"])
    # new department, deadline from the ORIGINAL date (4 days instead of 5), a new question; same number, date and history
    assert (old.assigned_dept, g.assigned_dept, g.policy_version) == ("D001", "D021", "V2")
    assert g.created_at == old.created_at and g.due_at == old.created_at + timedelta(days=4)
    assert [p["field_id"] for p in g.pending_fields] == ["landmark"]
    # exactly one work order, handed over
    with SessionLocal() as db:
        wos = list(db.scalars(select(WorkOrder).where(WorkOrder.grievance_id == S["road"])))
        assert [(w.id, w.department_id, w.webhook_id) for w in wos] == [(S["wo"], "D021", wos[0].webhook_id)]
        events = [(e.webhook_id, e.payload["event"]) for e in db.scalars(select(WebhookEvent)) if e.payload.get("grievance_id") == S["road"]]
        assert events[-2][1] == "WORK_ORDER_WITHDRAWN" and events[-1] == (wos[0].webhook_id, "WORK_ORDER")
        kinds = list(db.scalars(select(Notification.event).where(Notification.grievance_id == S["road"], Notification.channel == "in_app")))
        assert kinds.count("policy_updated") == 1 and kinds.count("info_needed") == 1
    assert _count(StatusHistory, StatusHistory.grievance_id == S["road"]) >= 3  # nothing removed


def test_e_officer_choice_and_finished_cases_stay(client):
    assert _snap(S["chosen"]).assigned_dept == "D020"  # moved by an officer: the update does not overrule a person
    done, old = _snap(S["done"]), S["before"]["done"]
    assert (done.status, done.due_at, done.assigned_dept, done.policy_version) == ("CLOSED", old.due_at, old.assigned_dept, old.policy_version)
    assert _count(HistoryCase) == S["history"]


def test_f_new_protection_pulls_a_case_back_to_a_person(client):
    g = _snap(S["water"])
    assert (g.gate_decision, g.gate_rule, g.status) == ("HUMAN_REVIEW", "R1_SENSITIVE", "IN_REVIEW")
    v = client.get(f"/api/grievances/{g.id}").json()
    assert v["identity_masked"] and v["locality"] is None
    r = client.patch(f"/api/grievances/{g.id}/status", json={"status": "RESOLVED", "actor": "AI_SYSTEM", "agent": "ActionAgent", "model": "m", "confidence": 0.9, "reason": "test"})
    assert r.status_code == 403


def test_g_activating_again_does_nothing(client):
    before = [_count(m) for m in (WorkOrder, WebhookEvent, Notification, CaseEvent, PolicyVersion, StatusHistory)]
    for _ in range(2):
        r = _activate(client, "V2")
        assert r.status_code == 200 and r.json()["result"] == "already_active"
    assert [_count(m) for m in (WorkOrder, WebhookEvent, Notification, CaseEvent, PolicyVersion, StatusHistory)] == before


def test_h_citizen_answers_only_the_new_question(client):
    gid = S["road"]
    q = client.get(f"/api/grievances/{gid}/track", params={"lang": "mr"}).json()["questions"]
    assert [(x["field_id"], x["type"]) for x in q] == [("landmark", "text")] and "खूण" in q[0]["prompt"]
    r = client.post(f"/api/grievances/{gid}/answers", json={"answers": {"landmark": "   "}}).json()
    assert r["rejected"] == [{"field_id": "landmark", "problem": "missing"}] and r["questions"]
    r = client.post(f"/api/grievances/{gid}/answers", json={"answers": {"landmark": "Near the bus stand, call 9876543210", "admin": True}}).json()
    assert r["rejected"] == [] and r["questions"] == []
    g = _snap(gid)
    assert set(g.answers) == {"landmark"} and "9876543210" not in g.answers["landmark"]


def test_i_a_case_waiting_for_answers_gets_one_work_order_when_they_arrive(client):
    from app.agents.action import run_auto
    from app.services.llm import get_llm

    with SessionLocal() as db:
        pack = policy.active(db)
        cid = next(c.category_id for c in pack.categories.values() if not pack.effective(c.category_id, "Ardhapur").review_required
                   and c.default_priority != "CRITICAL" and c.required_fields == ("landmark",))
    gid = _case(client, cid, "Ardhapur")
    with SessionLocal() as db:
        out = run_auto(db, get_llm(), db.get(Grievance, gid), [])
    assert out["work_order_id"] is None and _snap(gid).status == "ASSIGNED"
    for _ in range(2):  # sent twice, e.g. a retry
        client.post(f"/api/grievances/{gid}/answers", json={"answers": {"landmark": "Old market"}})
    assert _count(WorkOrder, WorkOrder.grievance_id == gid) == 1
    urgent = _case(client, cid, "Ardhapur", urgency="high")
    with SessionLocal() as db:
        assert run_auto(db, get_llm(), db.get(Grievance, urgent), [])["work_order_id"]  # urgent work never waits for answers


BAD = {"duplicate_id.csv": (52, "C001", "duplicate"), "unknown_department.csv": (9, "C008", "D999"),
       "unknown_field.csv": (8, "C007", "floor_number"), "unsafe_closure.csv": (18, "C017", "closed automatically")}


@pytest.mark.parametrize("name", sorted(BAD))
def test_j_each_faulty_v3_is_refused_and_v2_stays(client, name):
    row, cid, words = BAD[name]
    due, rejected = _snap(S["road"]).due_at, _count(PolicyVersion, PolicyVersion.status == "REJECTED")
    r = _activate(client, "V3", bad_master=name)
    assert r.status_code == 422
    d = r.json()["detail"]
    assert d["active"] == "V2" and len(d["errors"]) == 1
    e = d["errors"][0]
    assert e["file"] == "grievance_category_master.csv" and e["row"] == row and cid in e["message"] and words in e["message"]
    assert client.get("/api/policy").json()["active"] == "V2"
    assert _snap(S["road"]).due_at == due and _count(Category) == 40
    assert _count(PolicyVersion, PolicyVersion.status == "REJECTED") == rejected + 1
    assert _count(AuditLog, AuditLog.tool == "activate_policy", AuditLog.outcome == "BLOCKED") >= 1


def test_k_the_good_v3_then_works_and_keeps_the_answers(client):
    assert _activate(client, "V3", dry_run=True).json()["result"] == "valid"
    assert client.get("/api/policy").json()["active"] == "V2"
    assert _activate(client, "V3").json()["result"] == "activated"
    g = _snap(S["road"])
    rule = next(r for r in rows("V3", "local_rules.csv") if (r["category_id"], r["taluka"]) == ("C001", "Ardhapur"))
    assert g.assigned_dept == rule["department_id"] and g.due_at == g.created_at + timedelta(days=int(rule["sla_days"])) and g.due_at < utcnow()  # now overdue, still the original date
    assert [p["field_id"] for p in g.pending_fields] == ["access_blocked"]  # landmark is not asked again
    assert client.get(f"/api/grievances/{g.id}").json()["policy"]["evidence_mode"] == "before_after"
    assert _count(WorkOrder, WorkOrder.grievance_id == S["road"]) == 1


def test_l_v4_and_the_new_categories_work_live(client):
    assert _activate(client, "V4").json()["result"] == "activated"
    assert _activate(client, "V3").status_code == 409  # no way back
    assert [p["field_id"] for p in _snap(S["road"]).pending_fields] == ["access_blocked", "days_seen"]
    assert len(client.get("/api/categories").json()) == 60
    d = client.post("/api/intake/draft", json={"text": "A fallen tree blocks the main lane in Itwara, Nanded", "language_hint": "en"}).json()
    r = client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]})
    assert r.status_code == 201 and r.json()["grievance"]["status"] == "IN_REVIEW"  # no history for it yet: a person decides


def test_m_a_local_rule_can_add_review_but_never_remove_it(client):
    with SessionLocal() as db:
        pack = policy.active(db)
        add = next(k for k, v in pack.rules.items() if v[2] and pack.effective(*k).local_review)
        keep = next(k for k, v in pack.rules.items() if not v[2] and pack.categories[k[0]].sensitive)
    g = _snap(_case(client, *add))
    assert (g.gate_decision, g.gate_rule) == ("HUMAN_REVIEW", "R11_LOCAL_RULE_REVIEW")
    assert _snap(_case(client, *keep)).gate_rule == "R1_SENSITIVE"


def test_n_test_cases_never_become_grievances_or_history(client):
    n = _count(Grievance)
    r = client.get("/api/policy/cases", params={"version": "V4", "limit": 5}).json()
    assert r["total"] == 8000 and len(r["rows"]) == 5
    assert client.get("/api/policy/cases", params={"version": "V2", "fmt": "csv"}).text.count("\n") == 8001
    assert _count(Grievance) == n and _count(HistoryCase) == 800


def test_o_only_an_administrator_may_change_the_policy(client):
    from app.api.auth import require_officer
    from app.main import app
    from app.services.access import Who

    app.dependency_overrides[require_officer] = lambda: Who(username="o1", name="O", department_id="D001")
    assert _activate(client, "V4").status_code == 403
    assert client.get("/api/policy").status_code == 200


def test_p_upload_checks_files_from_the_browser(client):
    files = {k: (n, (ZIP / "V4" / n).read_bytes(), "text/csv") for k, n in policy.FILES.items()}
    r = client.post("/api/policy/upload", data={"version": "V5", "dry_run": "true"}, files=files)
    assert r.status_code == 200 and r.json()["result"] == "valid"
    files["rules"] = ("local_rules.csv", b"category_id,taluka\nC001,Nanded\n", "text/csv")
    r = client.post("/api/policy/upload", data={"version": "V5", "dry_run": "false"}, files=files)
    assert r.status_code == 422 and "missing the column" in r.json()["detail"]["errors"][0]["message"]
    assert client.get("/api/policy").json()["active"] == "V4"


def test_q_audit_chain_still_verifies():
    from app.services.audit_chain import verify_chain

    with SessionLocal() as db:
        assert verify_chain(db)["ok"]
