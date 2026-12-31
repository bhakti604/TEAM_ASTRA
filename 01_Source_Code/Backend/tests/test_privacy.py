"""Judges' concern 1: confidential and anonymous reporting. Real logins, no overrides."""
import io
import json
import uuid
from datetime import timedelta

import pytest
from PIL import Image
from sqlalchemy import select, text

from app.db.models import AnonymousAccess, AuditLog, CaseMessage, Grievance, IdentityAccess, Notification, Officer, ProtectedIdentity, SavedDraft, User
from app.db.session import SessionLocal
from app.services import privacy, reminders, vault
from app.services.pii import mask_buildings, mask_pii
from app.services.passwords import hash_password
from app.services.safety_terms import sensitive_matches
from app.utils import utcnow

PW = "Test-password-2026"
HARASS = "A man named Suresh follows women every evening near the bus stop in Kinwat. My name is Kavita Deshmukh, call 9876501234"
SECRETS = ("Suresh", "Kavita", "Deshmukh", "9876501234")


def officer(name, dept, level="DUTY", identity=False, role="OFFICER"):
    with SessionLocal() as db:
        o = db.scalar(select(Officer).where(Officer.username == name))
        if o is not None and not o.active and not name.endswith(".off"):
            o.active = True
            db.commit()
        if o is None:
            db.add(Officer(username=name, name=f"Account {name}", role=role, department_id=dept, talukas=[], level=level, password_hash=hash_password(PW), can_view_identity=identity))
            db.commit()


def switch_off(prefix):
    """Accounts of one test file must not get the work of the next one."""
    with SessionLocal() as db:
        for o in db.scalars(select(Officer).where(Officer.username.startswith(prefix))):
            o.active = False
        db.commit()


def login(c, name):
    r = c.post("/api/auth/officer/login", json={"username": name, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def c(anon_client):
    for a in (("pt.women", "D017", "SENIOR", True), ("pt.women.duty", "D017"), ("pt.waste", "D003"), ("pt.coord", "D020", "SENIOR"), ("pt.admin", None, None, False, "ADMIN")):
        officer(*a)
    return anon_client


def citizen(c):
    phone = "9" + str(uuid.uuid4().int)[:9]
    r = c.post("/api/auth/register", json={"name": "Kavita Deshmukh", "phone": phone, "password": PW})
    return {"Authorization": f"Bearer {r.json()['token']}"}, phone


def anon(c):
    r = c.post("/api/private/start")
    assert r.status_code == 201
    return {"X-Private-Code": r.json()["code"]}


def file_it(c, h, words=HARASS, **extra):
    d = c.post("/api/intake/draft", json={"text": words, **extra}, headers=h).json()
    if d["asking"] == "danger":  # an open cable: the assistant asks whether somebody can touch it
        d = c.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "yes, children walk there"}, headers=h).json()
    assert d["ready_to_submit"], (d["asking"], d["follow_up_question"])
    r = c.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"]}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["grievance"]["id"], d


def everything_in(gid) -> str:
    """All stored rows that mention the case, except the encrypted vault."""
    out = []
    with SessionLocal() as db:
        for (t,) in db.execute(text("select name from sqlite_master where type='table'")).all():
            for row in db.execute(text(f"select * from {t}")).mappings():
                s = json.dumps(dict(row), default=str, ensure_ascii=False)
                if gid in s:
                    out.append(s)
    return "\n".join(out)


# ---------- anonymous ----------
def test_anonymous_complaint_needs_no_account_and_stores_no_identity(c):
    h = anon(c)
    gid, d = file_it(c, h)
    assert d["privacy"]["mode"] == "ANONYMOUS"
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        assert (g.user_id, g.contact, g.privacy_mode, g.gate_decision) == (None, None, "ANONYMOUS", "HUMAN_REVIEW")
        row = db.scalar(select(AnonymousAccess).where(AnonymousAccess.grievance_id == gid))
        assert row.verifier == vault.verifier(h["X-Private-Code"])
    stored = everything_in(gid)
    assert not any(s in stored for s in SECRETS)
    code = h["X-Private-Code"]
    assert code not in stored and code.replace("-", "") not in stored


def test_a_signed_in_account_is_not_connected_to_an_anonymous_complaint(c):
    acc, phone = citizen(c)
    h = {**acc, **anon(c)}  # both headers: the code wins and the account is ignored
    gid, _ = file_it(c, h)
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.phone == phone))
        assert db.get(Grievance, gid).user_id is None
        assert not db.scalars(select(SavedDraft).where((SavedDraft.user_id == uid) | (SavedDraft.owner_key == vault.owner_key(uid)))).all()
    assert gid not in str(c.get("/api/me/complaints", headers=acc).json())
    assert c.get(f"/api/grievances/{gid}/track", headers=acc).status_code == 404


def test_two_anonymous_complaints_cannot_be_linked(c):
    a, b = file_it(c, anon(c))[0], file_it(c, anon(c))[0]
    with SessionLocal() as db:
        ga, gb = db.get(Grievance, a), db.get(Grievance, b)
        assert ga.citizen_ref != gb.citizen_ref and ga.submission_key != gb.submission_key and ga.incident_id is None


def test_the_number_alone_opens_nothing(c):
    h = anon(c)
    gid, _ = file_it(c, h)
    assert c.get(f"/api/grievances/{gid}/track").status_code == 401
    assert c.get(f"/api/grievances/{gid}/track", headers=anon(c)).status_code == 404  # somebody else's code
    bad = c.get(f"/api/grievances/{gid}/track", headers={"X-Private-Code": vault.new_code()})
    assert bad.status_code == 401 and bad.json() == c.get("/api/private/case", headers={"X-Private-Code": "x"}).json()
    t = c.get(f"/api/grievances/{gid}/track", headers=h)
    assert t.status_code == 200 and t.json()["privacy"]["mode"] == "ANONYMOUS"
    assert c.get("/api/private/case", headers={"X-Private-Code": h["X-Private-Code"].lower().replace("-", " ")}).json() == {"id": gid}
    assert c.get(f"/api/grievances/{gid}/track?code={h['X-Private-Code']}").status_code == 401  # never through the address


def test_one_code_one_complaint(c):
    h = anon(c)
    gid, _ = file_it(c, h)
    r = c.post("/api/intake/draft", json={"text": "Garbage is not collected in Kinwat for 3 days"}, headers=h)
    assert r.status_code == 409 and r.json()["detail"]["id"] == gid


def test_wrong_codes_are_limited(c, monkeypatch):
    from app.config import settings
    from app.services import ratelimit
    monkeypatch.setattr(settings, "rate_limits_enabled", True)
    try:
        codes = [c.get("/api/private/case", headers={"X-Private-Code": vault.new_code()}).status_code for _ in range(10)]
    finally:
        ratelimit._hits.clear()
    assert codes[0] == 401 and codes[-1] == 429


def test_the_code_has_enough_randomness():
    codes = {vault.new_code() for _ in range(500)}
    assert len(codes) == 500 and all(len(x.replace("-", "")) == 30 for x in codes)  # 32^30 = 150 bits


def test_mailbox_works_in_both_directions(c):
    h = anon(c)
    gid, _ = file_it(c, h)
    r = c.post(f"/api/me/complaints/{gid}/messages", json={"text": "He was there again today. My number is 9876501234"}, headers=h)
    assert r.status_code == 201 and "9876501234" not in r.text
    w = login(c, "pt.women")
    box = c.get(f"/api/grievances/{gid}/mailbox", headers=w).json()
    assert [m["from"] for m in box] == ["citizen"] and "[PHONE]" in box[0]["text"]
    assert c.post(f"/api/grievances/{gid}/reply", json={"message": "Thank you. At what time does he come?"}, headers=w).status_code == 200
    assert [m["from"] for m in c.get(f"/api/me/complaints/{gid}/messages", headers=h).json()] == ["citizen", "office"]
    for other in (login(c, "pt.waste"), {}):
        assert c.get(f"/api/grievances/{gid}/mailbox", headers=other).status_code in (401, 403)
    assert c.post(f"/api/me/complaints/{gid}/messages", json={"text": "hello"}, headers=anon(c)).status_code == 404


def _jpeg():
    im = Image.effect_noise((640, 480), 60).convert("RGB")
    ex = Image.Exif()
    ex[0x0110], ex[0x0132] = "MyPhone 12", "2026:12:01 10:00:00"
    out = io.BytesIO()
    im.save(out, "JPEG", exif=ex)
    return out.getvalue()


def test_anonymous_photo_keeps_no_metadata(c):
    from app.config import settings
    from app.db.models import Photo
    h = anon(c)
    gid, _ = file_it(c, h)
    r = c.post(f"/api/me/complaints/{gid}/photos", files={"file": ("a.jpg", _jpeg(), "image/jpeg")}, headers=h)
    assert r.status_code == 201
    pid = r.json()["id"]
    with SessionLocal() as db:
        p = db.get(Photo, pid)
        assert (p.user_id, p.taken_at, p.lat, p.lng) == (None,) * 4
    assert not (settings.upload_dir / f"{pid}.orig").exists()
    seen = c.get(f"/api/grievances/{gid}/photos/{pid}", headers=login(c, "pt.women"))
    assert seen.status_code == 200 and not Image.open(io.BytesIO(seen.content)).getexif()


def test_anonymous_citizen_can_confirm_and_reopen(c):
    h = anon(c)
    h2 = anon(c)
    ids = [file_it(c, x)[0] for x in (h, h2)]
    with SessionLocal() as db:
        for i in ids:
            db.get(Grievance, i).status = "RESOLVED"
            db.get(Grievance, i).resolved_at = utcnow()
        db.commit()
    assert c.post(f"/api/grievances/{ids[0]}/confirm", json={}, headers=h).json()["status"] == "CLOSED"
    r = c.post(f"/api/grievances/{ids[1]}/dispute", json={"reason": "He is still there every evening"}, headers=h2)
    assert r.status_code == 200 and r.json()["dispute_count"] == 1
    assert c.post(f"/api/grievances/{ids[1]}/confirm", json={}, headers=h).status_code == 404


def test_unsent_anonymous_draft_and_unused_code_disappear(c):
    h = anon(c)
    c.post("/api/intake/draft", json={"text": HARASS}, headers=h)
    v = vault.verifier(h["X-Private-Code"])
    with SessionLocal() as db:
        d = db.scalar(select(SavedDraft).where(SavedDraft.owner_key == v))
        assert "sealed" in d.data and not any(s in json.dumps(d.data) for s in SECRETS)
        reminders.run(db, utcnow() + timedelta(hours=3))
        db.expire_all()
        assert db.scalar(select(SavedDraft.flagged_at).where(SavedDraft.owner_key == v)) is None  # no officer hears about it
        reminders.run(db, utcnow() + timedelta(hours=25))
        assert db.scalar(select(SavedDraft).where(SavedDraft.owner_key == v)) is None and db.get(AnonymousAccess, v) is None


# ---------- confidential ----------
def test_a_sensitive_draft_is_protected_at_once(c):
    acc, phone = citizen(c)
    d = c.post("/api/intake/draft", json={"text": HARASS}, headers=acc).json()
    assert d["privacy"] == {"mode": "CONFIDENTIAL", "auto": True, "topics": ["harassment"]}
    with SessionLocal() as db:
        row = db.get(SavedDraft, d["draft_id"])
        assert row.user_id == 0 and "sealed" in row.data
    assert c.put(f"/api/intake/drafts/{d['draft_id']}/privacy", json={"mode": "NORMAL"}, headers=acc).status_code == 409
    listed = next(x for x in c.get("/api/intake/drafts", headers=acc).json() if x["id"] == d["draft_id"])
    assert listed["text"] is None and listed["private"]
    assert c.get(f"/api/intake/drafts/{d['draft_id']}", headers=citizen(c)[0]).status_code == 404


def test_protection_starts_in_the_middle_of_a_conversation(c):
    acc, _ = citizen(c)
    d = c.post("/api/intake/draft", json={"text": "The streetlight is off in Kinwat"}, headers=acc).json()
    assert d["privacy"]["mode"] == "NORMAL"
    d = c.post("/api/intake/draft", json={"draft_id": d["draft_id"], "answer": "and a man harasses girls there in the dark"}, headers=acc).json()
    assert d["privacy"]["mode"] == "CONFIDENTIAL" and d["privacy"]["auto"]


def test_a_confidential_case_does_not_name_the_account(c):
    acc, phone = citizen(c)
    gid, _ = file_it(c, acc)
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        assert (g.user_id, g.contact, g.privacy_mode) == (None, None, "CONFIDENTIAL")
        p = db.get(ProtectedIdentity, gid)
        assert phone not in p.sealed and vault.unseal(p.sealed)["phone"] == phone
        assert [n.channel for n in db.scalars(select(Notification).where(Notification.grievance_id == gid))] == ["in_app"]
    stored = everything_in(gid)
    assert phone not in stored and not any(s in stored for s in SECRETS)
    assert gid in str(c.get("/api/me/complaints", headers=acc).json())
    assert c.get(f"/api/grievances/{gid}/track", headers=acc).status_code == 200
    assert c.get(f"/api/grievances/{gid}/track", headers=citizen(c)[0]).status_code == 404


def test_confidential_can_be_chosen_for_an_ordinary_complaint(c):
    acc, _ = citizen(c)
    gid, d = file_it(c, acc, "Garbage is not collected at Shivaji Nagar in Kinwat for 3 days", privacy="CONFIDENTIAL")
    assert d["privacy"]["mode"] == "CONFIDENTIAL" and not d["privacy"]["auto"]
    g = c.get(f"/api/grievances/{gid}", headers=login(c, "pt.waste")).json()
    assert g["privacy"] == "CONFIDENTIAL" and g["locality"] and g["gate"]["rule"].startswith("R1C")  # the work is still possible


def test_only_the_right_person_with_a_reason_can_open_an_identity(c):
    acc, phone = citizen(c)
    gid, _ = file_it(c, acc)
    body, url = {"purpose": "INVESTIGATION", "reason": "Statement needed for the enquiry"}, f"/api/grievances/{gid}/identity"
    for name in ("pt.women.duty", "pt.waste", "pt.coord", "pt.admin"):
        r = c.post(url, json=body, headers=login(c, name))
        assert r.status_code == 403 and phone not in r.text, name
    w = login(c, "pt.women")
    assert c.post(url, json={"purpose": "INVESTIGATION", "reason": "x"}, headers=w).status_code == 422
    r = c.post(url, json=body, headers=w)
    assert r.status_code == 200 and r.json()["phone"] == phone and "Suresh" in r.json()["words"][0] and r.headers["cache-control"] == "no-store"
    with SessionLocal() as db:
        assert [a.officer for a in db.scalars(select(IdentityAccess).where(IdentityAccess.grievance_id == gid))] == ["pt.women"]
        log = db.scalar(select(AuditLog).where(AuditLog.record_id == gid, AuditLog.tool == "open_identity"))
        assert "Statement needed" in log.summary and phone not in log.summary
        with pytest.raises(Exception):
            db.execute(text("delete from identity_access"))
        db.rollback()
    opened = c.get(f"/api/grievances/{gid}/track", headers=acc).json()["privacy"]["opened"]
    assert [o["purpose"] for o in opened] == ["INVESTIGATION"] and "pt.women" not in str(opened)


def test_an_administrator_cannot_get_the_permission(c):
    a = login(c, "pt.admin")
    assert c.patch("/api/officers/pt.admin", json={"can_view_identity": True}, headers=a).status_code == 409
    assert c.patch("/api/officers/pt.women.duty", json={"can_view_identity": True}, headers=a).status_code == 200
    c.patch("/api/officers/pt.women.duty", json={"can_view_identity": False}, headers=a)


def test_confidential_original_photo_is_encrypted_and_opened_with_a_reason(c):
    from app.config import settings
    acc, _ = citizen(c)
    gid, _ = file_it(c, acc)
    data = _jpeg()
    pid = c.post(f"/api/me/complaints/{gid}/photos", files={"file": ("a.jpg", data, "image/jpeg")}, headers=acc).json()["id"]
    assert b"MyPhone" not in (settings.upload_dir / f"{pid}.orig").read_bytes()
    url, body = f"/api/grievances/{gid}/photos/{pid}/original", {"purpose": "INVESTIGATION", "reason": "Time of the photo is disputed"}
    assert c.post(url, json=body, headers=login(c, "pt.women.duty")).status_code == 403
    assert c.post(url, json=body, headers=login(c, "pt.women")).content == data


def test_an_account_draft_can_become_anonymous(c):
    acc, phone = citizen(c)
    d = c.post("/api/intake/draft", json={"text": HARASS}, headers=acc).json()
    r = c.post(f"/api/intake/drafts/{d['draft_id']}/anonymous", headers=acc).json()
    assert r["privacy"]["mode"] == "ANONYMOUS" and r["draft_id"] != d["draft_id"] and r["trace_id"] != d["trace_id"]
    assert c.get(f"/api/intake/drafts/{d['draft_id']}", headers=acc).status_code == 404
    h = {"X-Private-Code": r["code"]}
    s = c.post("/api/intake/submit", json={"draft_id": r["draft_id"], "draft": r["draft"]}, headers=h)
    assert s.status_code == 201
    assert s.json()["grievance"]["id"] not in str(c.get("/api/me/complaints", headers=acc).json())


# ---------- what leaves the server ----------
def test_nothing_personal_reaches_officers(c):
    acc, phone = citizen(c)
    gid, _ = file_it(c, acc)
    with SessionLocal() as db:  # an old row from before masking, and an officer's careless note
        g = db.get(Grievance, gid)
        g.raw_text, g.resolution_text = HARASS, "Spoke to Kavita Deshmukh on 9876501234"
        db.commit()
    w, a = login(c, "pt.women"), login(c, "pt.admin")
    c.post(f"/api/grievances/{gid}/draft-reply", json={"note": "call Kavita Deshmukh 9876501234"}, headers=w)
    for h, urls in ((w, [f"/api/grievances/{gid}", "/api/grievances?sort=newest", f"/api/grievances/{gid}/why", f"/api/grievances/{gid}/timeline", f"/api/grievances/{gid}/notifications",
                         f"/api/grievances/{gid}/tasks", "/api/alerts", "/api/map/hotspots", "/api/recurring", "/api/desk", "/api/work-orders", "/api/incidents"]),
                    (a, ["/api/audit-logs?limit=2000", "/api/security/events", f"/api/grievances/{gid}"])):
        for u in urls:
            r = c.get(u, headers=h)
            assert r.status_code == 200, (u, r.text[:200])
            assert not [s for s in (*SECRETS, phone) if s in r.text], u


def test_the_wrong_department_gets_nothing(c):
    gid, _ = file_it(c, anon(c))
    h = login(c, "pt.waste")
    for u in ("", "/why", "/timeline", "/notifications", "/tasks", "/photos", "/evidence", "/mailbox", "/identity/log"):
        assert c.get(f"/api/grievances/{gid}{u}", headers=h).status_code == 403, u
    assert gid not in c.get("/api/grievances?limit=500", headers=h).text


@pytest.mark.parametrize("words,topic,dept", [
    ("The clerk at the municipal office in Kinwat demands a bribe for my water connection", "corruption", "D020"),
    ("तलाठी सातबारा देण्यासाठी लाच मागतात, किनवट", "corruption", "D020"),
    ("Officials in Kinwat pass fake bills for a road that was never built", "whistleblowing", "D020"),
    ("They refuse to give us water because of our caste in Kinwat village", "discrimination", "D020"),
    ("My boss is harassing me at my work in the ration office in Kinwat", "workplace_harassment", "D017"),
])
def test_personal_topics_go_to_specialists_not_to_the_accused(c, words, topic, dept):
    acc, _ = citizen(c)
    gid, d = file_it(c, acc, words)
    assert topic in d["privacy"]["topics"]
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        assert g.gate_decision == "HUMAN_REVIEW" and g.assigned_dept in (dept, None) and (g.assigned_dept or g.policy_dept) == dept


def test_private_cases_never_use_the_outside_ai(c, monkeypatch):
    """With Gemini configured: a personal message is understood by the offline rules, an ordinary one goes to the model."""
    from app.services import embeddings, llm as llm_mod
    calls = []

    class Spy(llm_mod.GeminiLLM):
        def __init__(self):
            pass

        def generate(self, **kw):
            calls.append(kw["prompt"])
            raise llm_mod.LLMError("spy")

    class SpyEmbed(embeddings.GeminiEmbedder):
        name = "spy"

        def __init__(self):
            pass

        def embed(self, texts, patient=None):
            calls.append(texts)
            raise RuntimeError("spy")

    monkeypatch.setattr(llm_mod, "_configured_llm", lambda: Spy())
    monkeypatch.setattr(embeddings, "_configured_embedder", lambda: SpyEmbed())
    acc, _ = citizen(c)
    file_it(c, acc)
    file_it(c, anon(c), "Garbage is not collected at Shivaji Nagar in Kinwat for 3 days")
    assert calls == []
    c.post("/api/intake/draft", json={"text": "Garbage is not collected at Shivaji Nagar in Kinwat for 3 days"}, headers=acc)
    assert calls


@pytest.mark.parametrize("words,hidden", [
    ("माझा नंबर ९८७६५४३२१० आहे", "९८७६५४३२१०"), ("मेरा खाता नंबर 123456789012 है", "123456789012"), ("PAN ABCDE1234F", "ABCDE1234F"), ("house no 45/2, Kinwat", "45/2"),
    ("घर क्रमांक १२ किनवट", "१२"), ("My address is 12 Gandhi Street, Kinwat", "Gandhi"), ("श्रीमती सुनीता कांबळे यांचे घर", "सुनीता"), ("upi ravi@ybl", "ravi@ybl"), ("aadhaar 1234 5678 9012", "5678"),
    ("mera naam Imran Khan hai, mobile 98765 43210", "Imran"), ("रमेश नावाचा माणूस त्रास देतो", "रमेश"), ("dob 12/03/1990", "1990"), ("Voter ID ABC1234567", "ABC1234567"),
])
def test_masking_in_three_languages(words, hidden):
    out, found = mask_pii(words)
    assert hidden not in out and found and mask_pii(out)[0] == out  # masking twice changes nothing


@pytest.mark.parametrize("words", ["Water leak at Dr. Ambedkar Chowk", "No water in my house 3 days", "श्री राम मंदिर जवळ कचरा", "Complaint GRV-2026-00012, order WO-00012", "Pole number 1234567", "शिवाजी नगर, किनवट"])
def test_masking_leaves_places_and_numbers_of_things(words):
    assert mask_pii(words)[0] == words


def test_ordinary_words_are_not_sensitive():
    for w in ("Caste certificate is delayed", "रस्त्यावर गुंडाळलेली तार", "Garbage not collected", "The road contract work is slow"):
        assert not privacy.personal(sensitive_matches(w)), w


def test_live_updates_with_a_private_code(c):
    h = anon(c)
    gid, _ = file_it(c, h)
    other, _ = file_it(c, anon(c))
    with c.websocket_connect("/api/live") as ws:
        ws.send_json({"kind": "private", "token": h["X-Private-Code"]})
        assert ws.receive_json()["type"] == "ready"
        with SessionLocal() as db:
            db.add_all([CaseMessage(grievance_id=other, text="not yours"), CaseMessage(grievance_id=gid, text="yours")])
            db.commit()
        m = ws.receive_json()
        while m["type"] != "change":
            m = ws.receive_json()
        assert m["ids"] == [gid] and m["topics"] == ["messages"]


def test_the_word_before_a_name_stays():
    assert mask_pii("He threatened Ramesh Patil on 9822012345")[0] == "He threatened [NAME] on [PHONE]"
    assert mask_pii("told ramesh kumar Patil")[0].endswith("[NAME]")


# ---------- the name of a building can tell who lives there ----------
@pytest.mark.parametrize("words,hidden,kept", [
    ("I live at Flat 12, Sai Krupa Apartment, Itwara, Nanded and garbage is not collected", "Krupa", "Itwara, Nanded"),
    ("Sai Krupa Apartment, flat 5B, Vazirabad: the drain is blocked", "Krupa", "Vazirabad"),
    ("We live in shanti heights and the water is dirty", "shanti", "water is dirty"),
    ("mi Sai Krupa apartment madhye rahto, kachra uchalla nahi", "Krupa", "kachra uchalla nahi"),
    ("मी साई कृपा अपार्टमेंटमध्ये राहतो, कचरा तीन दिवस उचलला नाही", "कृपा", "कचरा तीन दिवस"),
    ("मैं शांति निवास में रहता हूँ, पानी नहीं आता", "शांति", "पानी नहीं आता"),
])
def test_the_building_of_somebodys_home_is_masked(words, hidden, kept):
    out, found = mask_pii(words)
    assert hidden not in out and kept in out and "ADDRESS" in found and mask_pii(out)[0] == out


@pytest.mark.parametrize("words", ["Garbage is not collected near Sai Krupa Apartment in Itwara", "The school building in Kinwat is damaged", "The water tower in Mahur leaks",
                                   "I live near Ganesh Nagar and the drain is blocked", "साई कृपा अपार्टमेंट जवळ कचरा आहे", "शासकीय निवास समोर खड्डा आहे"])
def test_a_building_as_a_place_of_work_stays_in_an_ordinary_complaint(words):
    assert mask_pii(words)[0] == words


@pytest.mark.parametrize("words", ["The school building in Kinwat is damaged", "The water tower in Mahur leaks", "The mobile tower near the housing society in Loha", "शासकीय निवास समोर खड्डा आहे"])
def test_public_buildings_stay_in_a_private_complaint(words):
    assert mask_buildings(words) == words


@pytest.mark.parametrize("mode", ["confidential", "anonymous"])
def test_a_private_complaint_never_shows_the_building(c, mode):
    h = anon(c) if mode == "anonymous" else citizen(c)[0]
    words = "Garbage is not collected near Sai Krupa Apartment in Kinwat for 3 days"
    gid, _ = file_it(c, h, words, **({} if mode == "anonymous" else {"privacy": "CONFIDENTIAL"}))
    assert "Krupa" not in everything_in(gid)
    a = login(c, "pt.admin")
    for u in ("", "/why", "/timeline", "/tasks", "/notifications"):
        r = c.get(f"/api/grievances/{gid}{u}", headers=a)
        assert r.status_code == 200 and "Krupa" not in r.text, u
    assert "Krupa" not in c.get("/api/audit-logs?limit=2000", headers=a).text
    assert c.post(f"/api/me/complaints/{gid}/messages", json={"text": "It is behind Sai Krupa Apartment"}, headers=h).status_code == 201
    assert "Krupa" not in c.get(f"/api/grievances/{gid}/mailbox", headers=a).text


def test_an_older_private_row_is_masked_when_it_is_read(c):
    gid, _ = file_it(c, anon(c), "Garbage is not collected in Kinwat for 3 days")
    with SessionLocal() as db:
        g = db.get(Grievance, gid)
        g.raw_text = g.description = "Garbage near Sai Krupa Apartment"
        db.commit()
    assert "Krupa" not in c.get(f"/api/grievances/{gid}", headers=login(c, "pt.admin")).text
