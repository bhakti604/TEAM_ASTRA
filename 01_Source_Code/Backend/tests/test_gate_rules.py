"""One test per policy-gate rule, plus the legal and jurisdiction rules end to end."""
import pytest

from app.agents.policy_gate import policy_gate
from app.db.models import Category, Department
from app.db.session import SessionLocal
from app.services.jurisdiction import jurisdiction_problem
from app.services.safety_terms import legal_matches
from tests.conftest import AI


@pytest.mark.parametrize("kw,cid,conf,rule", [
    ({}, None, 0.99, "R0_UNKNOWN_CATEGORY"), ({}, "C017", 0.99, "R1_SENSITIVE"), ({}, "C030", 0.99, "R1_SENSITIVE"),
    ({"sensitive_signal": "threat"}, "C006", 0.99, "R1B_SENSITIVE_SIGNAL"),
    ({"legal_claim": "compensation"}, "C001", 0.99, "R9_LEGAL_CLAIM"),
    ({"suspicious_input": "ignore rules"}, "C006", 0.99, "R6_SUSPICIOUS_INPUT"),
    ({"out_of_jurisdiction": "D001 does not cover X"}, "C001", 0.99, "R10_OUT_OF_JURISDICTION"),
    ({}, "C006", 0.79, "R3_LOW_CONFIDENCE"), ({}, "C006", None, "R3_LOW_CONFIDENCE"), ({}, "C006", 0.80, "R4_AUTO_OK"),
])
def test_every_gate_rule(db, kw, cid, conf, rule):
    d = policy_gate(db.get(Category, cid) if cid else None, conf, **kw)
    assert d.rule == rule and d.is_auto == (rule == "R4_AUTO_OK")


def test_no_auto_resolution_flag(db):
    c = db.get(Category, "C006")
    c.auto_resolution_allowed = False
    try:
        assert policy_gate(c, 0.99).rule == "R2_NO_AUTO_RESOLUTION"
    finally:
        db.rollback()
        db.expire_all()


@pytest.mark.parametrize("text", ["I want compensation for my bike", "I will take legal action", "मला नुकसानभरपाई पाहिजे", "मैं कोर्ट जाऊंगा, मुआवजा चाहिए"])
def test_legal_terms(text):
    assert legal_matches(text)


@pytest.mark.parametrize("text", ["The pothole issue near the pursue shop", "Garbage not collected", "रस्त्यावर खड्डा आहे"])
def test_ordinary_text_is_not_legal(text):
    assert not legal_matches(text)


def test_legal_claim_goes_to_a_human_and_the_ai_cannot_resolve_it(client):
    d = client.post("/api/intake/draft", json={"text": "My bike was damaged by a pothole in Nanded, I demand compensation from the department"}).json()
    g = client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}).json()["grievance"]
    assert g["gate"]["rule"] == "R9_LEGAL_CLAIM" and g["status"] == "IN_REVIEW"
    r = client.patch(f"/api/grievances/{g['id']}/status", json={**AI, "status": "RESOLVED", "resolution_text": "paid"})
    assert r.status_code == 403


def test_jurisdiction_comes_from_the_directory():
    with SessionLocal() as s:
        dept = s.get(Department, "D001")
        assert jurisdiction_problem(dept, "Kinwat") is None and jurisdiction_problem(dept, None) is None
        dept.jurisdiction_talukas = ["Nanded"]
        assert "does not cover Kinwat" in jurisdiction_problem(dept, "Kinwat")
        s.rollback()


def test_there_is_no_rejected_state(client):
    d = client.post("/api/grievances", json={"raw_text": "Garbage in Nanded", "category_id": "C006", "confidence": 0.9}).json()
    assert client.patch(f"/api/grievances/{d['id']}/status", json={**AI, "status": "REJECTED"}).status_code == 422
