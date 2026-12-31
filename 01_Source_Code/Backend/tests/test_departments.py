"""Every category of the active policy reaches the department it names, and only that department (and the coordination cell) sees it."""
import csv

import pytest

from app.agents import classifier
from app.agents.classifier import Classification
from app.config import BACKEND_DIR
from app.db.models import Category, Department
from app.db.session import SessionLocal
from app.services.llm import LLMResult
from tests.test_privacy import citizen, login, officer, switch_off

ROWS = [(r["category_id"], r["responsible_department_id"]) for r in csv.DictReader(open(BACKEND_DIR / "data" / "grievance_category_master.csv", encoding="utf-8-sig"))]
ALL = [f"D{i:03d}" for i in range(1, 21)]


def _file(c):
    h, _ = citizen(c)
    d = c.post("/api/intake/draft", json={"text": "There is a deep pothole on the road near the bank in Kinwat since 3 days"}, headers=h).json()
    return c.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}, headers=h).json()["grievance"]["id"]


@pytest.fixture
def desks(anon_client):
    officer("dr.admin", None, None, False, "ADMIN")
    for d in ALL:
        officer(f"dr.{d.lower()}", d)
    yield {d: login(anon_client, f"dr.{d.lower()}") for d in ALL} | {"ADMIN": login(anon_client, "dr.admin")}
    switch_off("dr.")


def _who_sees(c, desks, gid):
    return {d for d, h in desks.items() if any(g["id"] == gid for g in c.get("/api/grievances?limit=500&sort=newest", headers=h).json())}


def test_categories_reach_their_department_only(anon_client, desks, monkeypatch):
    """The classifier's answer is given here, one per category; policy gate, assignment and visibility are the real ones."""
    c, boss, real, now = anon_client, desks["ADMIN"], classifier.classify, {}

    class Says:
        def generate(self, **_):
            return LLMResult(Classification(category_id=now["cat"], score=0.99, alternates=[], rationale="routing test"), "m", 1)

    monkeypatch.setattr("app.agents.graph.classify", lambda llm, db, **kw: real(Says(), db, **kw))
    for cat, dept in ROWS:
        now["cat"] = cat
        gid = _file(c)
        g = c.get(f"/api/grievances/{gid}", headers=boss).json()
        assert g["category_id"] == cat and (g["assigned_dept"] or g["policy_dept"]) == dept, (cat, g["assigned_dept"], g["policy_dept"])
        assert _who_sees(c, desks, gid) == {dept, "D020", "ADMIN"}, cat
        other = "D003" if dept != "D003" else "D002"
        assert c.get(f"/api/grievances/{gid}", headers=desks[other]).status_code in (403, 404)


def test_departments_without_a_category_get_cases_by_hand(anon_client, desks):
    with SessionLocal() as db:
        assert {d.department_id for d in db.query(Department)} >= set(ALL) and db.query(Category).count() >= 30
    without = sorted(set(ALL) - {d for _, d in ROWS})
    assert without == ["D009"]  # the policy file gives this department no category of its own
    gid = _file(anon_client)
    r = anon_client.patch(f"/api/grievances/{gid}/assign", json={"department_id": "D009", "note": "Belongs there"}, headers=desks["ADMIN"])
    assert r.status_code == 200, r.text
    assert _who_sees(anon_client, desks, gid) == {"D009", "D020", "ADMIN"}
