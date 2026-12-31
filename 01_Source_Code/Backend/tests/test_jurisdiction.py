"""Complaints are registered only within Nanded district, whichever way they arrive."""
import pytest

from app.db.models import Grievance, Incident, WorkOrder
from app.db.session import SessionLocal
from app.services.geo import TALUKA_COORDS
from tests.test_conversation import offline  # noqa: F401
from tests.test_multi_issue import answer, draft, finish


def counts():
    with SessionLocal() as s:
        return tuple(s.query(m).count() for m in (Grievance, Incident, WorkOrder))


@pytest.mark.parametrize("taluka", sorted(TALUKA_COORDS))
def test_every_taluka_is_accepted(client, taluka):
    d = draft(client, f"Garbage is not collected near the market in {taluka}")
    assert d["outside"] is None and d["draft"]["taluka"] == taluka


@pytest.mark.parametrize("text", [
    "Garbage is not collected in Amravati city.", "The road is damaged in Pune", "Streetlight not working in Nagpur", "No water supply in Mumbai since 3 days", "Garbage not collected in Hyderabad",
    "Drain is blocked in Delhi", "अमरावती शहरात कचरा उचलला जात नाही", "पुण्यात रस्ता खराब झाला आहे", "मुंबई में पानी नहीं आ रहा है", "Amravati madhe kachra uchalala jat nahi",
    "I am from Nanded but the garbage problem is in Amravati.",
])
def test_other_districts_are_recognised_and_nothing_is_created(client, text):
    before = counts()
    d = draft(client, text)
    assert d["asking"] == "outside" and not d["ready_to_submit"]
    o = d["outside"]
    assert (o["code"], o["supported_district"], o["registration_allowed"], o["can_correct_location"]) == ("OUTSIDE_JURISDICTION", "Nanded", False, True)
    r = client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "OUTSIDE_JURISDICTION" and r.json()["detail"]["draft"]["draft_id"] == d["draft_id"]
    assert counts() == before


@pytest.mark.parametrize("text,taluka", [
    ("I live in Amravati, but the road near Mahur bus stand is damaged.", "Mahur"), ("मी पुण्यात राहतो पण माहूर येथे रस्ता खराब आहे", "Mahur"), ("The road to Pune is damaged at Loha", "Loha"),
    ("माहूर में कचरा पड़ा है", "Mahur"), ("kinwat madhe rasta kharab ahe", "Kinwat")])
def test_the_place_of_the_problem_counts_not_the_home(client, text, taluka):
    d = draft(client, text)
    assert d["outside"] is None and d["draft"]["taluka"] == taluka


def test_words_and_actions_in_three_languages(client):
    d = draft(client, "Garbage is not collected in Amravati city.")
    assert "Amravati is outside our service area" in d["follow_up_question"] and [c["label"] for c in d["choices"]][:3] == ["Correct location", "Start another complaint", "Cancel"]
    d = answer(client, d, "Find the right service")
    assert all(x["url"].startswith("https://") and x["url"].endswith(".gov.in") for x in d["outside"]["services"]) and d["outside"]["services"]
    d = answer(client, d, "Correct location")
    assert d["asking"] == "location"
    d = answer(client, d, "Itwara, Nanded")
    assert d["outside"] is None and "Amravati" not in d["draft"]["description_original"]
    assert finish(client, d)["id"]
    assert "नांदेड जिल्ह्यातील" in draft(client, "अमरावती शहरात कचरा उचलला जात नाही", language_hint="mr")["follow_up_question"]
    assert "नांदेड़ जिले" in draft(client, "मुंबई में पानी नहीं आ रहा है", language_hint="hi")["follow_up_question"]


def test_a_name_that_exists_in_many_places_is_asked(client):
    d = draft(client, "Garbage is not collected in Ram Nagar.")
    assert d["asking"] == "taluka" and "Is this Ram Nagar in Nanded district?" in d["follow_up_question"]
    d = answer(client, d, "Nanded")
    assert d["draft"]["taluka"] == "Nanded" and d["draft"]["locality"] == "Ram Nagar"


def test_an_unknown_village_is_neither_refused_nor_assumed(client):
    d = answer(client, draft(client, "Water is not coming"), "Zirpatwadi village")
    assert d["outside"] is None and d["asking"] == "taluka" and d["draft"]["taluka"] is None


def test_an_edited_ticket_cannot_leave_the_district(client):
    d = answer(client, draft(client, "Garbage is not collected near Itwara, Nanded"))
    before = counts()
    for change in ({"locality": "Amravati"}, {"taluka": "Pune"}, {"description_original": "Garbage is not collected in Nagpur city"}):
        r = client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": {**d["draft"], **change}})
        assert r.status_code == 422 and r.json()["detail"]["code"] == "OUTSIDE_JURISDICTION", change
    assert counts() == before
    again = client.get(f"/api/intake/drafts/{d['draft_id']}").json()  # resumed later: still not possible
    assert again["asking"] == "outside"


def test_direct_and_anonymous_and_replayed_requests(client, anon_client):
    before = counts()
    r = anon_client.post("/api/grievances", json={"raw_text": "Garbage in Pune", "taluka": "Nanded", "locality": "Pune"})
    assert r.status_code in (401, 403)
    h = {"X-Private-Code": anon_client.post("/api/private/start").json()["code"]}
    d = anon_client.post("/api/intake/draft", json={"text": "An officer in Pune asks for a bribe"}, headers=h).json()
    first = anon_client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}, headers=h)
    again = anon_client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"], "attempts": 7}, headers=h)
    assert first.status_code == again.status_code == 422 and again.json()["detail"]["code"] == "OUTSIDE_JURISDICTION"
    assert counts() == before


def test_the_officer_api_refuses_it_too(client):
    before = counts()
    r = client.post("/api/grievances", json={"raw_text": "Garbage heap", "category_id": "C006", "confidence": 0.9, "taluka": "Nanded", "locality": "Amravati"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "OUTSIDE_JURISDICTION" and counts() == before


def test_danger_is_answered_everywhere(client):
    d = draft(client, "A live electric wire has fallen on the road in Pune and people are hurt")
    assert d["asking"] == "outside" and (d["emergency"] or "112" in " ".join(d["notes"]))
