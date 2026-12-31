"""Extension 4: before / after photos. Pictures are generated here; nothing real is used."""
import io
from datetime import datetime, timedelta

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy import select

from app.api.auth import require_officer
from app.db.models import AuditLog, Photo
from app.db.session import SessionLocal
from app.main import app
from app.services import policy
from app.services.access import Who
from tests.conftest import own

pytestmark = pytest.mark.usefixtures("own_db")
KINWAT = (19.62, 78.20)


@pytest.fixture(scope="module", autouse=True)
def v3(own_db):
    with SessionLocal() as db:
        for v in ("V2", "V3"):
            policy.activate(db, v, policy.supplied_files(v), "tester")


def scene(seed: int, hole: bool = False, shift: int = 0) -> Image.Image:
    """A street-like texture; `hole` paints a dark pothole in the middle."""
    rng = np.random.default_rng(seed)
    base = Image.fromarray(rng.integers(0, 255, (24, 32, 3), dtype=np.uint8)).resize((960 + 60, 720), Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(base)
    for x in rng.integers(0, 960, 14):
        d.rectangle([int(x), 40, int(x) + 18, 300], fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
    if hole:
        d.ellipse([330, 330, 640, 600], fill=(15, 12, 10))
    img = base.crop((shift, 0, 960 + shift, 720))
    noise = np.random.default_rng(seed + 1000 * hole + shift).normal(0, 9, (720, 960, 3))
    return Image.fromarray(np.clip(np.asarray(img, dtype=np.float32) + noise, 0, 255).astype(np.uint8))


def jpeg(img: Image.Image, *, at: datetime | None = None, gps: tuple | None = None, quality=88) -> bytes:
    exif = Image.Exif()
    if at:
        exif.get_ifd(0x8769)[36867] = (at + timedelta(hours=5, minutes=30)).strftime("%Y:%m:%d %H:%M:%S")
    if gps:
        def dms(v):
            return (float(int(v)), float(int(v * 60 % 60)), round(v * 3600 % 60, 3))
        exif.get_ifd(0x8825).update({1: "N", 2: dms(gps[0]), 3: "E", 4: dms(gps[1])})
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality, exif=exif)
    return out.getvalue()


def who(name):
    app.dependency_overrides[require_officer] = lambda: Who(username=name, name=name, role="ADMIN")


def second(client, gid, note="", uploader="field-1"):
    """Another person than the one who sent the photo accepts it."""
    who("officer-b")
    r = client.post(f"/api/grievances/{gid}/evidence/decision", json={"accept": True, "note": note})
    who(uploader)
    return r


@pytest.fixture
def case(client):
    who("field-1")
    gid = client.post("/api/grievances", json={"raw_text": "Large pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Kinwat"}).json()["id"]
    own(gid)
    client.patch(f"/api/grievances/{gid}/assign", json={"department_id": "D021", "actor": "HUMAN_OFFICER"})
    return gid


def citizen(client, gid, data):
    r = client.post(f"/api/me/complaints/{gid}/photos", files={"file": ("a.jpg", data, "image/jpeg")}, data={"use_location": "true"})  # the citizen agreed
    assert r.status_code == 201 and "evidence" not in r.json()


def officer(client, gid, data, kind="after"):
    r = client.post(f"/api/grievances/{gid}/photos", files={"file": ("a.jpg", data, "image/jpeg")}, data={"kind": kind})
    assert r.status_code == 201, r.text
    return r.json()["evidence"]


def resolve(client, gid):
    return client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Pothole filled"})


NOW = datetime.utcnow()


def test_demo_check_a_plausible_repair_still_needs_a_person(client, case):
    assert resolve(client, case).status_code == 409  # V3: before_after needs both photos
    citizen(client, case, jpeg(scene(1, hole=True), at=NOW - timedelta(minutes=20), gps=KINWAT))
    ev = officer(client, case, jpeg(scene(1, shift=25), at=NOW + timedelta(hours=1), gps=(KINWAT[0] + 0.0003, KINWAT[1])))
    assert ev["verdict"] == "PLAUSIBLE", ev
    assert any("same place" in m for m in ev["matched"]) and any("after the complaint" in m for m in ev["matched"])
    r = resolve(client, case)
    assert r.status_code == 409 and "accept" in r.json()["detail"]
    ai = {"status": "RESOLVED", "actor": "AI_SYSTEM"}
    assert client.patch(f"/api/grievances/{case}/status", json=ai).status_code in (403, 422)
    mine = client.post(f"/api/grievances/{case}/evidence/decision", json={"accept": True, "note": "I took it myself"})
    assert mine.status_code == 403 and "You uploaded this photo" in mine.json()["detail"]  # also when nothing looks suspicious
    assert resolve(client, case).status_code == 409
    who("officer-a")
    assert client.post(f"/api/grievances/{case}/evidence/decision", json={"accept": True}).json()["decision"] == "ACCEPTED"
    assert resolve(client, case).status_code == 200
    assert client.get(f"/api/grievances/{case}").json()["status"] == "RESOLVED"  # not CLOSED: the citizen decides


def _suspicious(client, case, before, after, words):
    if before:
        citizen(client, case, before)
    ev = officer(client, case, after)
    assert ev["verdict"] == "NEEDS_REVIEW" and any(words in s for s in ev["suspicious"]), ev
    g = client.get(f"/api/grievances/{case}").json()
    assert (g["gate"]["decision"], g["gate"]["rule"]) == ("HUMAN_REVIEW", "R12_EVIDENCE")
    # the uploader cannot wave it through
    assert client.post(f"/api/grievances/{case}/evidence/decision", json={"accept": True, "note": "looks fine to me"}).status_code == 403
    return ev


def test_demo_check_reused_before_photo(client, case):
    img = scene(2, hole=True)
    _suspicious(client, case, jpeg(img), jpeg(img.resize((800, 600)), quality=60, at=NOW + timedelta(hours=1)), "same picture as the before photo")
    who("checker")
    assert client.post(f"/api/grievances/{case}/evidence/decision", json={"accept": False}).status_code == 422  # a reason is needed
    r = client.post(f"/api/grievances/{case}/evidence/decision", json={"accept": False, "note": "Same photo sent twice"})
    assert r.json()["decision"] == "REJECTED"
    assert resolve(client, case).status_code == 409


def test_cropped_copy(client, case):
    img = scene(3, hole=True)
    _suspicious(client, case, jpeg(img), jpeg(img.crop((200, 150, 760, 600)), at=NOW + timedelta(hours=1)), "cut-out")


def test_photo_already_used_in_another_complaint(client, case):
    other = client.post("/api/grievances", json={"raw_text": "Pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Kinwat"}).json()["id"]
    officer(client, other, jpeg(scene(4), at=NOW))
    ev = _suspicious(client, case, jpeg(scene(40, hole=True)), jpeg(scene(4), at=NOW + timedelta(hours=1)), "another complaint")
    assert other not in str(ev)  # which complaint it was is not revealed


def test_wrong_place_and_wrong_time(client, case):
    ev = _suspicious(client, case, jpeg(scene(5, hole=True), at=NOW, gps=KINWAT),
                     jpeg(scene(6), at=NOW - timedelta(days=90), gps=(KINWAT[0] + 0.05, KINWAT[1])), "km apart")
    assert any("before the complaint" in s for s in ev["suspicious"])
    assert "19.6" not in str(ev)  # coordinates are never shown


def test_missing_or_unclear_evidence_asks_for_more(client, case):
    ev = officer(client, case, jpeg(scene(7)))
    assert ev["verdict"] == "MORE_EVIDENCE" and any("before photo" in a for a in ev["ask_for"]) and any("time" in u for u in ev["uncertain"])
    ev = officer(client, case, jpeg(scene(8).filter(ImageFilter.GaussianBlur(14)), at=NOW + timedelta(hours=1)))
    assert any("sharper" in a for a in ev["ask_for"])
    # an officer may still accept it after a visit, but must say why
    url = f"/api/grievances/{case}/evidence/decision"
    assert second(client, case).status_code == 422
    assert second(client, case, "I inspected the road myself").json()["decision"] == "ACCEPTED"
    # a new photo needs a new decision; the earlier one is kept
    ev = officer(client, case, jpeg(scene(9), at=NOW + timedelta(hours=2)))
    assert ev["decision"] is None and len(ev["previous"]) == 2 and ev["previous"][-1]["decision"] == "ACCEPTED"


def test_an_ordinary_different_scene_is_not_called_a_copy():
    from app.services.evidence import measure, same_picture

    imgs = [scene(s, hole=h) for s in (11, 12, 13, 14) for h in (False, True)]
    m = [measure(i)["phash"] for i in imgs]
    for i in range(0, 8, 2):
        for j in range(8):
            if i // 2 != j // 2:
                assert same_picture(imgs[i], imgs[j], m[i], m[j]) is None
    assert same_picture(imgs[0], imgs[1], m[0], m[1]) is None  # same street with and without the hole


def test_a_reused_photo_is_found_among_many_and_each_picture_is_prepared_once(client, case, monkeypatch):
    from app.services import evidence

    made, real = [], evidence.Look.__init__
    monkeypatch.setattr(evidence.Look, "__init__", lambda self, img: (made.append(1), real(self, img))[1])
    evidence._looks.clear()
    other = client.post("/api/grievances", json={"raw_text": "Pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Kinwat"}).json()["id"]
    officer(client, other, jpeg(scene(70, hole=True), at=NOW))  # the photo that is used again later
    for s in (71, 72, 73):
        officer(client, other, jpeg(scene(s), at=NOW))
    citizen(client, case, jpeg(scene(80, hole=True), at=NOW, gps=KINWAT))
    assert officer(client, case, jpeg(scene(80, shift=25), at=NOW + timedelta(hours=1), gps=KINWAT))["verdict"] == "PLAUSIBLE"
    with SessionLocal() as db:
        stored = len(db.scalars(select(Photo.id)).all())
    assert len(made) <= 2 * stored  # at most once as it is and once mirrored
    before = len(made)
    small = jpeg(scene(70, hole=True).crop((200, 150, 760, 600)), at=NOW + timedelta(hours=1), gps=KINWAT)
    ev = officer(client, case, small)
    assert ev["verdict"] == "NEEDS_REVIEW" and "another complaint" in ev["suspicious"][0]
    assert len(made) == before + 2  # only the new picture and its mirror image; nothing was prepared twice
    assert len(evidence._looks) <= evidence.KEEP_LOOKS


def test_a_photo_whose_file_is_gone_is_not_an_answer_from_memory(client, case):
    from app.config import settings
    from app.services.evidence import look_at

    officer(client, case, jpeg(scene(90), at=NOW))
    pid = client.get(f"/api/grievances/{case}/photos").json()[0]["id"]
    assert look_at(pid) is look_at(pid)
    (settings.upload_dir / f"{pid}.jpg").unlink()
    assert look_at(pid) is None


def test_plain_and_unusual_pictures_are_compared_without_errors():
    from app.services.evidence import measure, same_picture

    a = scene(91)
    odd = [Image.new("RGB", (960, 720), "grey"), a.crop((0, 0, 200, 720)), a.crop((0, 0, 960, 90)), a.resize((1600, 40)), a.rotate(90, expand=True)]
    for x in odd:
        for y in (a, *odd):
            if x is not y:
                same_picture(x, y, measure(x)["phash"], measure(y)["phash"])


def test_metadata_is_used_for_the_check_but_not_kept_in_the_file(client, case):
    citizen(client, case, jpeg(scene(15), at=NOW, gps=KINWAT))
    p = client.get(f"/api/grievances/{case}/photos").json()[0]
    assert set(p) <= {"id", "kind", "at"}
    r = client.get(f"/api/grievances/{case}/photos/{p['id']}")
    assert not Image.open(io.BytesIO(r.content)).getexif()
    with SessionLocal() as db:
        row = db.get(Photo, p["id"])
        assert abs(row.lat - KINWAT[0]) < 0.001 and abs(row.taken_at - NOW) < timedelta(seconds=2)
        assert db.scalar(select(AuditLog.id).where(AuditLog.record_id == case, AuditLog.tool == "add_photo"))


def test_officer_note_mode_needs_a_note(client):
    with SessionLocal() as db:
        cid = next(c for c, x in policy.active(db).categories.items() if x.evidence_mode == "officer_note" and not x.sensitive)
    gid = client.post("/api/grievances", json={"raw_text": "A problem", "category_id": cid, "confidence": 0.9, "taluka": "Nanded"}).json()["id"]
    client.patch(f"/api/grievances/{gid}/assign", json={"department_id": "D020", "actor": "HUMAN_OFFICER"})
    assert client.patch(f"/api/grievances/{gid}/status", json={"status": "RESOLVED", "actor": "HUMAN_OFFICER"}).status_code == 409
    assert resolve(client, gid).status_code == 200


def test_after_a_dispute_the_old_photos_no_longer_count(client, case):
    citizen(client, case, jpeg(scene(20, hole=True), at=NOW, gps=KINWAT))
    officer(client, case, jpeg(scene(20, shift=25), at=NOW + timedelta(hours=1), gps=KINWAT))
    second(client, case)
    assert resolve(client, case).status_code == 200
    client.post(f"/api/grievances/{case}/dispute", json={"reason": "Still broken"})
    assert resolve(client, case).status_code == 409
    assert client.get(f"/api/grievances/{case}/evidence").json()["previous"][0]["decision"] == "ACCEPTED"


# ---------- pictures cut at the sides ----------
CUTS = {"left": (330, 0, 960, 720), "right": (0, 0, 600, 720), "both sides": (200, 0, 760, 720), "slim, left": (80, 0, 960, 720), "narrow piece": (100, 0, 400, 720),
        "top": (0, 240, 960, 720), "bottom": (0, 0, 960, 430)}


@pytest.mark.parametrize("cut", CUTS)
def test_a_side_cut_copy_is_found_however_it_is_saved(cut):
    from app.services.evidence import measure, same_picture

    for seed in (301, 302, 303):
        whole = scene(seed, hole=seed % 2 == 0)
        piece = whole.crop(CUTS[cut])
        for p in (piece, piece.resize((piece.width * 2 // 3, piece.height * 2 // 3))):
            p = Image.open(io.BytesIO(jpeg(p, quality=65))).convert("RGB")
            assert same_picture(whole, p, measure(whole)["phash"], measure(p)["phash"]) == "crop", (cut, seed)
            assert same_picture(p, whole, measure(p)["phash"], measure(whole)["phash"]) == "crop"
            other = scene(seed + 50)
            assert same_picture(other, p, measure(other)["phash"], measure(p)["phash"]) is None


def test_an_honest_repair_from_the_same_spot_is_not_called_a_cut():
    from app.services.evidence import measure, same_picture

    for seed in range(320, 326):
        before, after = scene(seed, hole=True), scene(seed, shift=20)
        for a in (after, after.crop((0, 90, 960, 630)), after.crop((60, 45, 900, 675))):  # same phone, a wider picture, one step closer
            assert same_picture(before, a, measure(before)["phash"], measure(a)["phash"]) is None


@pytest.mark.parametrize("cut", ["left", "right", "both sides"])
def test_a_side_cut_photo_goes_to_another_person(client, case, cut):
    img = scene(340 + len(cut), hole=True)
    _suspicious(client, case, jpeg(img), jpeg(img.crop(CUTS[cut]), at=NOW + timedelta(hours=1), gps=KINWAT), "cut-out")


# ---------- the officer's three answers, and the history ----------
def test_an_officer_can_ask_for_more_evidence(client, case):
    url = f"/api/grievances/{case}/evidence/decision"
    citizen(client, case, jpeg(scene(360, hole=True), at=NOW, gps=KINWAT))
    officer(client, case, jpeg(scene(360, shift=25), at=NOW + timedelta(hours=1), gps=KINWAT))
    assert client.post(url, json={"decision": "MORE"}).status_code == 422  # say what is missing
    assert client.post(url, json={}).status_code == 422
    r = client.post(url, json={"decision": "MORE", "note": "A photo of the whole road, please"}).json()
    assert r["decision"] == "MORE_REQUESTED"
    assert resolve(client, case).status_code == 409  # asking is not accepting
    ev = officer(client, case, jpeg(scene(360, shift=30), at=NOW + timedelta(hours=2), gps=KINWAT))
    assert ev["decision"] is None and ev["previous"][-1]["decision"] == "MORE_REQUESTED"
    assert second(client, case).json()["decision"] == "ACCEPTED"
    assert client.post(url, json={"decision": "REJECT", "note": "changed my mind"}).status_code == 409
    steps = client.get(f"/api/grievances/{case}/evidence/history").json()
    assert [(s["step"], s.get("decision") or s["verdict"]) for s in steps] == [("CHECK", "PLAUSIBLE"), ("DECISION", "MORE_REQUESTED"), ("CHECK", "PLAUSIBLE"), ("DECISION", "ACCEPTED")]
    assert steps[1]["note"] == "A photo of the whole road, please" and steps[1]["by"] == "field-1" and steps[0]["by"] == "SYSTEM"
    assert sum(i["kind"] == "EVIDENCE" for i in client.get(f"/api/grievances/{case}/timeline").json()["items"]) == 4
    assert len(client.get(f"/api/grievances/{case}/photos").json()) == 3  # every photo is kept


def test_a_machine_cannot_decide_about_evidence(client, case):
    officer(client, case, jpeg(scene(370), at=NOW + timedelta(hours=1)))
    app.dependency_overrides[require_officer] = lambda: Who(username="service-token", name="Service token", role="ADMIN", service=True)
    assert client.post(f"/api/grievances/{case}/evidence/decision", json={"decision": "ACCEPT", "note": "the AI is sure"}).status_code == 403


def test_the_check_is_set_against_the_complaint_and_never_says_repaired(client, case):
    citizen(client, case, jpeg(scene(380, hole=True), at=NOW - timedelta(days=200), gps=(18.55, 77.58)))  # taken in Degloor, long ago
    ev = officer(client, case, jpeg(scene(380, shift=25), at=NOW + timedelta(hours=1)))
    assert ev["verdict"] == "MORE_EVIDENCE" and not ev["suspicious"]  # odd, but no accusation
    assert any("km from Kinwat" in u for u in ev["uncertain"]) and any("reported place" in a for a in ev["ask_for"]) and any("recent before photo" in a for a in ev["ask_for"])
    assert ev["complaint"]["place"] == "Kinwat" and "compare them with the complaint" in ev["complaint"]["question"]
    words = " ".join([ev["note"], *ev["matched"], *ev["uncertain"]]).lower()
    assert "cannot prove a repair" in words and "repair is complete" not in words and "18.5" not in str(ev)


def test_missing_metadata_is_a_question_not_an_accusation(client, case):
    citizen(client, case, jpeg(scene(390, hole=True)))
    ev = officer(client, case, jpeg(scene(390, shift=25)))
    assert ev["verdict"] == "MORE_EVIDENCE" and not ev["suspicious"] and any("no time" in u for u in ev["uncertain"])
    assert client.get(f"/api/grievances/{case}").json()["gate"]["rule"] != "R12_EVIDENCE"


# ---------- a photo seen in a mirror ----------
@pytest.mark.parametrize("change", [lambda i: i, lambda i: i.resize((800, 600)), lambda i: i.crop((200, 0, 960, 720))], ids=["whole", "resized", "cut"])
def test_a_mirrored_before_photo_is_recognised(client, case, change):
    first = scene(910, hole=True)
    ev = _suspicious(client, case, jpeg(first, at=NOW, gps=KINWAT), jpeg(change(first.transpose(Image.Transpose.FLIP_LEFT_RIGHT)), at=NOW + timedelta(hours=1), gps=KINWAT), "mirrored copy")
    assert ev["decision"] is None


def test_a_mirrored_photo_of_another_case_is_recognised(client, case):
    citizen(client, case, jpeg(scene(911, hole=True), at=NOW))
    officer(client, case, jpeg(scene(911, shift=25), at=NOW + timedelta(hours=1)))
    other = client.post("/api/grievances", json={"raw_text": "Large pothole", "category_id": "C001", "confidence": 0.95, "taluka": "Kinwat"}).json()["id"]
    own(other)
    citizen(client, other, jpeg(scene(912, hole=True), at=NOW))
    ev = officer(client, other, jpeg(scene(911, shift=25).transpose(Image.Transpose.FLIP_LEFT_RIGHT), at=NOW + timedelta(hours=1)))
    assert any("mirrored copy of a photo already used in another complaint" in x for x in ev["suspicious"]), ev


def test_a_supervisor_cannot_accept_the_photo_they_uploaded(client, case):
    citizen(client, case, jpeg(scene(913, hole=True), at=NOW))
    dept = client.get(f"/api/grievances/{case}").json()["assigned_dept"]
    supervisor = lambda name: app.dependency_overrides.update({require_officer: lambda: Who(username=name, name=name, role="OFFICER", department_id=dept, level="SUPERVISOR")})  # noqa: E731
    supervisor("sup-1")
    assert officer(client, case, jpeg(scene(913, shift=25), at=NOW + timedelta(hours=1)))["verdict"] != "NEEDS_REVIEW"
    url = f"/api/grievances/{case}/evidence/decision"
    assert client.post(url, json={"decision": "ACCEPT", "note": "fine"}).status_code == 403
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.record_id == case, AuditLog.outcome == "BLOCKED")) is not None
    supervisor("sup-2")
    assert client.post(url, json={"decision": "ACCEPT", "note": "I went there"}).status_code == 200
