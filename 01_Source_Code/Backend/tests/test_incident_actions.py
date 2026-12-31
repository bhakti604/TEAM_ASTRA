"""Group actions on an incident, work orders, photos, the learning loop and name masking."""
import io

import pytest
from PIL import Image

from app.db.models import Grievance, Incident
from app.db.session import SessionLocal
from app.services.pii import mask_pii


def _case(client, cid="C008", taluka="Loha", conf=0.5):
    from tests.conftest import own

    g = client.post("/api/grievances", json={"raw_text": "Drain blocked near the market", "category_id": cid, "confidence": conf, "taluka": taluka,
                                             "locality": "Loha Town", "contact": "9876500000"}).json()
    own(g["id"])
    return g["id"]


@pytest.fixture
def group(client):
    a, b, c = _case(client), _case(client), _case(client)
    i = client.post("/api/incident-links", json={"grievance_id": a, "other_id": b}).json()["id"]
    assert client.post("/api/incident-links", json={"grievance_id": c, "other_id": a}).json() == {"id": i, "status": "CONFIRMED", "member_count": 3}
    return i, [a, b, c]


def _status(client, ids):
    return [client.get(f"/api/grievances/{g}").json()["status"] for g in ids]


def test_group_assign_and_resolve_informs_every_citizen(client, group):
    i, ids = group
    assert client.post(f"/api/incidents/{i}/assign", json={"department_id": "D003"}).json()["done"] == ids
    r = client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Drain cleaned"}).json()
    assert r["done"] == ids and r["status"] == "RESOLVED" and _status(client, ids) == ["RESOLVED"] * 3
    for g in ids:
        events = [n["event"] for n in client.get(f"/api/grievances/{g}/notifications").json() if n["channel"] == "in_app"]
        assert events[-2:] == ["assigned", "resolved"]
        assert client.get(f"/api/grievances/{g}/track").json()["can_confirm"]  # nobody's case is closed for them


def test_one_citizen_disputes_only_their_case_reopens(client, group):
    i, ids = group
    client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Drain cleaned"})
    client.post(f"/api/grievances/{ids[0]}/confirm", json={})
    client.post(f"/api/grievances/{ids[1]}/dispute", json={"reason": "Still overflowing"})
    assert _status(client, ids) == ["CLOSED", "REOPENED", "RESOLVED"]
    assert client.get(f"/api/incidents/{i}").json()["status"] == "CONFIRMED"  # open again
    r = client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Cleaned again"}).json()
    assert r["done"] == [ids[1]] and {s["id"] for s in r["skipped"]} == {ids[0], ids[2]}
    assert _status(client, ids)[0] == "CLOSED"


def test_group_must_be_confirmed_and_sensitive_members_are_skipped(client, group):
    i, ids = group
    with SessionLocal() as s:
        s.get(Incident, i).confirmed_by_officer = False
        s.get(Grievance, ids[2]).sensitive_signal = True
        s.commit()
    assert client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Done"}).status_code == 409
    client.post(f"/api/incidents/{i}/confirm", json={})
    r = client.post(f"/api/incidents/{i}/resolve", json={"resolution": "Done"}).json()
    assert r["done"] == ids[:2] and "sensitive" in r["skipped"][0]["reason"] and r["status"] == "CONFIRMED"


def test_linking_rules(client):
    a, b, s = _case(client), _case(client, cid="C006"), _case(client, cid="C017")
    assert client.post("/api/incident-links", json={"grievance_id": a, "other_id": b}).status_code == 409
    assert client.post("/api/incident-links", json={"grievance_id": s, "other_id": s}).status_code == 409


def test_officer_work_order_from_creation_to_closure(client):
    g = _case(client)
    client.patch(f"/api/grievances/{g}/assign", json={"department_id": "D003"})
    w = client.post("/api/work-orders", json={"grievance_id": g, "details": "Clean the drain", "title": "Drain", "checklist": ["Cleaned"]}).json()
    assert w["status"] == "SENT" and w["response"]["delivery"] == "SIMULATED" and w["checklist"] == ["Cleaned"]
    assert client.post("/api/work-orders", json={"grievance_id": g, "details": "Again"}).status_code == 409
    assert w["id"] in {x["id"] for x in client.get("/api/work-orders?open_only=true").json()}
    assert client.patch(f"/api/work-orders/{w['id']}", json={"status": "ACCEPTED"}).json()["status"] == "ACCEPTED"
    assert client.patch(f"/api/work-orders/{w['id']}", json={"status": "COMPLETED"}).status_code == 422  # must say what was done
    done = client.patch(f"/api/work-orders/{w['id']}", json={"status": "COMPLETED", "note": "Drain cleaned"}).json()
    assert done["outcome"] == "resolved_awaiting_citizen" and done["completed_by"] == "test-admin"
    v = client.get(f"/api/grievances/{g}").json()
    assert v["status"] == "RESOLVED" and v["resolution_actor"] == "HUMAN_OFFICER"
    assert client.patch(f"/api/work-orders/{w['id']}", json={"status": "FAILED", "note": "no"}).status_code == 409
    assert client.post(f"/api/grievances/{g}/confirm", json={}).json()["status"] == "CLOSED"


def test_failed_work_order_returns_to_an_officer(client):
    g = _case(client)
    w = client.post("/api/work-orders", json={"grievance_id": g, "details": "Clean the drain"}).json()
    r = client.patch(f"/api/work-orders/{w['id']}", json={"status": "FAILED", "note": "Machine broken"}).json()
    assert r["outcome"] == "sent_to_officer"
    assert client.get(f"/api/grievances/{g}").json()["gate"]["rule"] == "R7_WORK_ORDER_FAILED"


def _jpeg(exif=True):
    img = Image.new("RGB", (2400, 1200), "green")
    e = Image.Exif()
    e[0x010F] = "SecretCameraMaker"
    b = io.BytesIO()
    img.save(b, "JPEG", exif=e if exif else None)
    return b.getvalue()




def test_photo_upload_rules(client):
    g = _case(client)
    up = lambda data, mime="image/jpeg": client.post(f"/api/me/complaints/{g}/photos", files={"file": ("../../x.php", data, mime)})  # noqa: E731
    assert b"SecretCameraMaker" in _jpeg()
    r = up(_jpeg())
    assert r.status_code == 201, r.text
    img = client.get(f"/api/grievances/{g}/photos/{r.json()['id']}")
    assert img.headers["content-type"] == "image/jpeg" and b"SecretCameraMaker" not in img.content
    assert max(Image.open(io.BytesIO(img.content)).size) == 1600
    assert up(b"<?php evil(); ?>").status_code == 415 and up(b"<svg onload=alert(1)>", "image/svg+xml").status_code == 415
    assert up(b"\xff\xd8\xff" + b"0" * (6 * 1024 * 1024)).status_code == 413
    other = _case(client)
    assert client.get(f"/api/grievances/{other}/photos/{r.json()['id']}").status_code == 404
    assert client.post(f"/api/grievances/{g}/photos", files={"file": ("a.jpg", _jpeg(), "image/jpeg")}).json()["kind"] == "after"
    assert [p["kind"] for p in client.get(f"/api/me/complaints/{g}/photos").json()] == ["before", "after"]


def test_learning_loop_is_measurable(client, monkeypatch):
    from app.api import stats
    from app.services.offline_ai import OfflineRulesLLM

    monkeypatch.setattr(stats, "get_llm", OfflineRulesLLM)
    ids = []
    for text in ("Two stray buffalo block the lane near the market in Loha", "Stray buffalo and cattle block the lane in Loha market"):
        d = client.post("/api/intake/draft", json={"text": text}).json()
        ids.append(client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}).json()["grievance"]["id"])
    for g in ids:
        assert client.patch(f"/api/grievances/{g}/category", json={"category_id": "C016", "reason": "Public space, not veterinary"}).status_code == 200
    r = client.post("/api/stats/learning/replay").json()
    mine = [c for c in r["cases"] if c["grievance_id"] in ids]
    assert [c["without_learning"] for c in mine] == ["C024", "C024"]
    assert [c["with_learning"] for c in mine] == ["C016", "C016"]  # each learnt from the OTHER correction
    s = client.get("/api/stats/learning").json()
    assert s["corrections"] >= 2 and 0 <= s["agreement_rate"] <= 1


@pytest.mark.parametrize("text,leak", [
    ("my name is ramesh patil and the road is bad", "ramesh"), ("Contact Suresh Deshmukh at house 12", "Suresh"),
    ("Complaint by Smt. Asha More about water", "Asha"), ("Sunita Jadhav told me the drain is blocked", "Sunita"),
    ("mera naam ravi kumar hai", "ravi"), ("सुनील जाधव यांनी सांगितले की गटार तुंबले आहे", "सुनील"), ("माझे नाव रमेश पाटील आहे", "रमेश"),
])
def test_names_are_masked(text, leak):
    out, found = mask_pii(text)
    assert leak not in out and "NAME" in found, out


@pytest.mark.parametrize("text", [
    "Drain blocked near Patil Nagar", "Pothole at Shivaji Chowk, Nanded", "My son fell in the pothole", "Contact the water department",
    "The road near Jadhav hospital is bad", "I am scared to go out", "शिवाजी नगर मध्ये कचरा आहे", "My neighbour has no water", "Dirty water from the tap",
])
def test_ordinary_text_is_not_masked(text):
    assert mask_pii(text)[0] == text
