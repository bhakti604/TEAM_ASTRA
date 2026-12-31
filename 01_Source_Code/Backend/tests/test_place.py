"""Optional positions: consent, confirmation, the district rule, privacy, grouping and the officer's view. Real logins, no overrides."""
import io
import json
from datetime import datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app.db.models import AuditLog, CaseLocation, Grievance, Photo
from app.db.session import SessionLocal
from app.services import evidence, place, vault
from app.services import similarity as s
from app.services.geo import TALUKA_COORDS
from app.config import settings
from tests.test_ext4_evidence import jpeg, scene
from tests.test_privacy import HARASS, anon, citizen, everything_in, login, officer, switch_off

MAHUR, KINWAT, AMRAVATI = TALUKA_COORDS["Mahur"], TALUKA_COORDS["Kinwat"], (20.93, 77.75)
POTHOLE = "There is a deep pothole on the road near the bank in Mahur since 3 days"


@pytest.fixture
def c(anon_client):
    officer("pl.admin", None, None, False, "ADMIN")
    officer("pl.road", "D001")
    officer("pl.waste", "D003")
    officer("pl.women", "D017", "SENIOR", True)
    yield anon_client
    switch_off("pl.")


def send(c, h, words=POTHOLE, spot=None, edit=None):
    d = c.post("/api/intake/draft", json={"text": words}, headers=h).json()
    assert d["ready_to_submit"], d["follow_up_question"]
    return c.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": {**d["draft"], **(edit or {})}, **({"spot": spot} if spot else {})}, headers=h)


def spot(where, source="GPS", accuracy=20, **kw):
    return {"source": source, "lat": where[0], "lng": where[1], "accuracy": accuracy, **kw}


def rows(gid):
    with SessionLocal() as db:
        return db.get(Grievance, gid), list(db.scalars(select(CaseLocation).where(CaseLocation.grievance_id == gid)))


def upload(c, h, gid, data, **form):
    return c.post(f"/api/me/complaints/{gid}/photos", files={"file": ("a.jpg", data, "image/jpeg")}, data=form, headers=h)


# ---------- which taluka
@pytest.mark.parametrize("taluka", list(TALUKA_COORDS))
def test_every_taluka_centre_is_inside(taluka):
    r = place.locate(*TALUKA_COORDS[taluka], 20)
    assert r["district"] == "inside" and r["taluka"] == taluka


@pytest.mark.parametrize("point", [AMRAVATI, (18.52, 73.86), (17.38, 78.48), place.OUTSIDE["Umarkhed"], place.OUTSIDE["Hingoli"], place.OUTSIDE["Nizamabad"], (0, 0), (-33, 151)])
def test_other_places_are_outside(point):
    r = place.locate(*point, 20)
    assert r["district"] == "outside" and r["taluka"] is None and r["talukas"] == []


def test_near_the_border_nothing_is_decided():
    middle = tuple((a + b) / 2 for a, b in zip(TALUKA_COORDS["Dharmabad"], place.OUTSIDE["Basar"]))
    r = place.locate(*middle, 20)
    assert r["district"] == "unsure" and r["taluka"] is None and "Dharmabad" in r["talukas"]


def test_a_poor_position_names_no_taluka():
    r = place.locate(*TALUKA_COORDS["Naigaon"], 15000)
    assert r["poor"] and r["taluka"] is None and len(r["talukas"]) > 1


def test_locate_needs_a_session_and_stores_nothing(c):
    assert c.post("/api/intake/locate", json={"lat": 19.8, "lng": 77.9}).status_code == 401
    h, _ = citizen(c)
    with SessionLocal() as db:
        before = db.query(AuditLog).count(), db.query(CaseLocation).count()
    assert c.post("/api/intake/locate", json={"lat": MAHUR[0], "lng": MAHUR[1], "accuracy": 12}, headers=h).json()["taluka"] == "Mahur"
    assert c.post("/api/intake/locate", json={"lat": 95, "lng": 77}, headers=h).status_code == 422
    with SessionLocal() as db:
        assert before == (db.query(AuditLog).count(), db.query(CaseLocation).count())


# ---------- filing
def test_without_gps_everything_works_as_before(c):
    h, _ = citizen(c)
    r = send(c, h)
    assert r.status_code == 201
    g, locs = rows(r.json()["grievance"]["id"])
    assert locs == [] and g.place_source == "MANUAL"
    with_gps = send(c, citizen(c)[0], spot=spot(MAHUR))
    assert with_gps.json()["grievance"]["priority_score"] == r.json()["grievance"]["priority_score"]  # refusing GPS costs nothing


def test_confirmed_position_is_kept_apart_from_the_complaint(c):
    h, _ = citizen(c)
    at = (MAHUR[0] + 0.012345, MAHUR[1] + 0.006789)
    r = send(c, h, spot=spot(at, at="2026-01-05T10:00:00Z"))
    gid = r.json()["grievance"]["id"]
    g, locs = rows(gid)
    assert g.place_source == "GPS" and (g.lat, g.lng) == MAHUR and len(locs) == 1 and not locs[0].differs
    assert locs[0].lat == pytest.approx(at[0]) and locs[0].at == datetime(2026, 1, 5, 10)
    boss = login(c, "pl.admin")
    for path in ("/api/grievances", f"/api/grievances/{gid}", f"/api/grievances/{gid}/why", "/api/map/hotspots", f"/api/grievances/{gid}/track"):
        assert str(round(at[0], 4)) not in c.get(path, headers=h if path.endswith("track") else boss).text, path
    with SessionLocal() as db:
        assert not [x for x in db.scalars(select(AuditLog).where(AuditLog.record_id == gid)) if str(round(at[0], 3)) in f"{x.summary}{x.policy_rule}"]
    v = c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.road")).json()
    assert v["status"] == "GPS-assisted location" and v["complaint"]["lat"] == pytest.approx(at[0], abs=1e-4) and v["review"] == []
    assert c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.waste")).status_code == 403


def test_a_retry_keeps_one_position(c):
    h, _ = citizen(c)
    d = c.post("/api/intake/draft", json={"text": POTHOLE}, headers=h).json()
    body = {"draft_id": d["draft_id"], "draft": d["draft"], "spot": spot(MAHUR)}
    a, b = (c.post("/api/intake/submit", json=body, headers=h).json()["grievance"]["id"] for _ in range(2))
    assert a == b and len(rows(a)[1]) == 1


def test_position_outside_the_district_cannot_be_the_place(c):
    h, _ = citizen(c)
    r = send(c, h, spot=spot(AMRAVATI))
    assert r.status_code == 422 and r.json()["detail"]["code"] == "OUTSIDE_JURISDICTION" and r.json()["detail"]["draft"]["draft"]["taluka"] == "Mahur"
    # the citizen is in Amravati, the problem is in Mahur: the app sends no position, and it is registered
    assert send(c, h).status_code == 201


def test_in_nanded_but_the_problem_is_elsewhere(c):
    h, _ = citizen(c)
    d = c.post("/api/intake/draft", json={"text": "Garbage is not collected in Amravati city"}, headers=h).json()
    assert not d["ready_to_submit"]
    r = c.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"], "spot": spot(TALUKA_COORDS["Nanded"])}, headers=h)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "OUTSIDE_JURISDICTION"


def test_position_in_another_taluka_asks_for_a_review(c):
    h, _ = citizen(c)
    r = send(c, h, spot=spot(KINWAT))
    gid = r.json()["grievance"]["id"]
    v = c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.admin")).json()
    assert r.json()["grievance"]["taluka"] == "Mahur" and v["status"] == "Requires location review" and "another taluka" in v["review"][0]


@pytest.mark.parametrize("bad", [{"lat": 91}, {"lng": 181}, {"accuracy": -1}, {"source": "OFFICER"}])
def test_impossible_positions_are_refused(c, bad):
    assert send(c, citizen(c)[0], spot={**spot(MAHUR), **bad}).status_code == 422


# ---------- photos
def test_photo_position_needs_consent(c):
    h, _ = citizen(c)
    gid = send(c, h).json()["grievance"]["id"]
    data = jpeg(scene(501), at=datetime.utcnow(), gps=KINWAT)
    assert upload(c, h, gid, data).status_code == 201
    with SessionLocal() as db:
        p = db.scalar(select(Photo).where(Photo.grievance_id == gid))
        assert p.lat is None and p.lng is None and p.taken_at is not None  # the time is no place
    assert upload(c, h, gid, jpeg(scene(502), gps=MAHUR), use_location="true").status_code == 201
    with SessionLocal() as db:
        p = db.scalars(select(Photo).where(Photo.grievance_id == gid).order_by(Photo.created_at.desc())).first()
        assert p.lat == pytest.approx(MAHUR[0], abs=1e-3)
        stored = Image.open(settings.upload_dir / f"{p.id}.jpg")
        assert not stored.getexif().get_ifd(0x8825)
    assert upload(c, h, gid, jpeg(scene(503)), use_location="true").status_code == 201  # agreed, but there is none: fine


def test_the_same_photo_sent_twice_is_one_photo(c):
    h, _ = citizen(c)
    gid = send(c, h).json()["grievance"]["id"]
    data = jpeg(scene(504))
    a, b = (upload(c, h, gid, data, key="k-1").json()["id"] for _ in range(2))
    assert a == b and len(c.get(f"/api/me/complaints/{gid}/photos", headers=h).json()) == 1


def test_photo_taken_elsewhere_is_a_question_not_an_accusation(c):
    h, _ = citizen(c)
    gid = send(c, h, spot=spot(MAHUR)).json()["grievance"]["id"]
    upload(c, h, gid, jpeg(scene(505), gps=KINWAT), use_location="true")
    v = c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.admin")).json()
    assert v["status"] == "Requires location review" and v["distances"][0]["between"] == ["complaint", "photo"] and v["distances"][0]["far"]
    g, _ = rows(gid)
    assert g.taluka == "Mahur" and not (g.evidence or {}).get("suspicious")  # nothing was overwritten


def test_citizen_takes_the_position_back(c):
    h, _ = citizen(c)
    gid = send(c, h, spot=spot(MAHUR)).json()["grievance"]["id"]
    upload(c, h, gid, jpeg(scene(506), gps=MAHUR), use_location="true")
    other, _ = citizen(c)
    assert c.delete(f"/api/me/complaints/{gid}/location", headers=other).status_code == 404
    assert c.get(f"/api/me/complaints/{gid}/location", headers=h).json() == {"shared": True}
    assert c.delete(f"/api/me/complaints/{gid}/location", headers=h).status_code == 204
    assert c.get(f"/api/me/complaints/{gid}/location", headers=h).json() == {"shared": False}
    v = c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.admin")).json()
    assert v["status"] == "Manual location" and v["complaint"] is None and v["photo"] is None and v["place"].endswith("Mahur")


# ---------- privacy
def test_anonymous_keeps_no_position(c):
    h = anon(c)
    r = send(c, h, spot=spot((19.823456, 77.934567)))
    gid = r.json()["grievance"]["id"]
    g, locs = rows(gid)
    assert g.privacy_mode == "ANONYMOUS" and locs == [] and "19.8234" not in everything_in(gid)
    upload(c, h, gid, jpeg(scene(507), at=datetime.utcnow(), gps=MAHUR), use_location="true")
    with SessionLocal() as db:
        p = db.scalar(select(Photo).where(Photo.grievance_id == gid))
        assert (p.lat, p.lng, p.taken_at) == (None, None, None)


def test_confidential_keeps_only_the_rough_area_and_shows_nothing(c):
    h, _ = citizen(c)
    r = send(c, h, HARASS, spot=spot((19.623456, 78.204567)))
    gid = r.json()["grievance"]["id"]
    g, locs = rows(gid)
    assert g.privacy_mode == "CONFIDENTIAL" and (locs[0].lat, locs[0].lng) == (19.62, 78.2) and locs[0].accuracy_m >= 1000 and locs[0].at is None
    v = c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.women")).json()
    assert v["hidden"] and v["complaint"]["lat"] is None and v["distances"] == [] and "19.62" not in json.dumps(v)
    # a photo without consent: the encrypted original carries no position either
    upload(c, h, gid, jpeg(scene(508), gps=KINWAT))
    upload(c, h, gid, jpeg(scene(509), gps=KINWAT), use_location="true")
    with SessionLocal() as db:
        first, second = db.scalars(select(Photo).where(Photo.grievance_id == gid).order_by(Photo.created_at)).all()
    assert first.lat is second.lat is None
    seen = [evidence.read_metadata(vault.unseal_bytes((settings.upload_dir / f"{p.id}.orig").read_bytes()))["lat"] for p in (first, second)]
    assert seen[0] is None and seen[1] is not None


def test_a_case_protected_later_loses_the_exact_position(c):
    h, _ = citizen(c)
    gid = send(c, h, spot=spot((19.823456, 77.934567))).json()["grievance"]["id"]
    upload(c, h, gid, jpeg(scene(510), gps=MAHUR), use_location="true")
    r = c.patch(f"/api/grievances/{gid}/category", json={"category_id": "C017", "reason": "It is about safety"}, headers=login(c, "pl.admin"))
    assert r.status_code == 200, r.text
    g, locs = rows(gid)
    with SessionLocal() as db:
        lat = db.scalar(select(Photo.lat).where(Photo.grievance_id == gid))
    if g.privacy_mode == "CONFIDENTIAL":
        assert locs[0].lat == 19.82 and lat is None
    assert c.get(f"/api/grievances/{gid}/location", headers=login(c, "pl.admin")).json()["hidden"] == (g.privacy_mode == "CONFIDENTIAL")


# ---------- the officer at the site
def test_officer_records_a_visit(c):
    h, _ = citizen(c)
    gid = send(c, h, spot=spot(MAHUR)).json()["grievance"]["id"]
    road = login(c, "pl.road")
    r = c.post(f"/api/grievances/{gid}/location", json={"lat": MAHUR[0] + 0.0004, "lng": MAHUR[1], "accuracy": 10}, headers=road)
    assert r.status_code == 201 and r.json()["officer"]["by"] == "pl.road" and r.json()["distances"][0]["metres"] < 60 and r.json()["review"] == []
    far = c.post(f"/api/grievances/{gid}/location", json={"lat": KINWAT[0], "lng": KINWAT[1], "accuracy": 10}, headers=road).json()
    assert far["status"] == "Requires location review"
    assert c.post(f"/api/grievances/{gid}/location", json={"lat": 19, "lng": 77}, headers=login(c, "pl.waste")).status_code == 403
    assert c.post(f"/api/grievances/{gid}/location", json={"lat": 19, "lng": 77}, headers=h).status_code == 401


def test_after_photo_is_compared_with_the_confirmed_place(c):
    h, _ = citizen(c)
    gid = send(c, h, spot=spot(MAHUR)).json()["grievance"]["id"]
    upload(c, h, gid, jpeg(scene(511, hole=True)))
    road = login(c, "pl.road")
    r = c.post(f"/api/grievances/{gid}/photos", files={"file": ("b.jpg", jpeg(scene(511, shift=25), at=datetime.utcnow() + timedelta(hours=1), gps=MAHUR), "image/jpeg")}, data={"kind": "after"}, headers=road)
    ev = r.json()["evidence"]
    assert any("the place the citizen confirmed" in x for x in ev["matched"]) and ev["suspicious"] == []
    # no position anywhere is not suspicious
    gid = send(c, h).json()["grievance"]["id"]
    upload(c, h, gid, jpeg(scene(512, hole=True)))
    r = c.post(f"/api/grievances/{gid}/photos", files={"file": ("b.jpg", jpeg(scene(512, shift=25), at=datetime.utcnow() + timedelta(hours=1), gps=MAHUR), "image/jpeg")}, data={"kind": "after"}, headers=road)
    assert r.json()["evidence"]["suspicious"] == []


# ---------- grouping
def pair(a, b, x=None, y=None):
    now = datetime.utcnow()
    f, g = (s.read(i, t, taluka="Mahur", category_id="C006", at=now) for i, t in (("a", a), ("b", b)))
    f.spot, g.spot = x, y
    return s.compare(f, g, 0.8)


BIN, WASTE = "The dustbin is overflowing in Mahur", "The road is covered with trash because the nearby dustbin is overflowing in Mahur"


def test_near_confirmed_places_support_a_group():
    here = (*MAHUR, 15)
    without = pair(BIN, WASTE)
    near = pair(BIN, WASTE, here, (MAHUR[0] + 0.0002, MAHUR[1], 15))
    assert without.level != s.HIGH and near.level == s.HIGH and any("confirmed places" in x for x in near.reasons)
    assert pair(BIN, WASTE, here, None).score == without.score  # one side without GPS: as before


def test_gps_alone_never_groups():
    here = (*MAHUR, 10)
    assert pair(BIN, "The streetlight is not working in Mahur", here, here).level == s.LOW
    assert pair("The dustbin near Mahur bus stand is overflowing", "The dustbin near Mahur government hospital is overflowing", here, here).level == s.LOW


def test_two_bins_a_little_apart_are_only_suggested():
    v = pair(BIN, "The dustbin is overflowing in Mahur city", (*MAHUR, 10), (MAHUR[0] + 0.001, MAHUR[1], 10))  # about 110 m
    assert v.level == s.MEDIUM
    assert pair(BIN, BIN, (*MAHUR, 10), (MAHUR[0] + 0.02, MAHUR[1], 10)).level != s.HIGH  # 2 km


# ---------- officer accounts
def test_overview_counts_only_the_own_department(c):
    h, _ = citizen(c)
    road, waste, boss = (login(c, x) for x in ("pl.road", "pl.waste", "pl.admin"))
    before = {k: c.get("/api/officer/overview", headers=v).json() for k, v in (("road", road), ("waste", waste), ("all", boss))}
    assert send(c, h).status_code == 201
    after = {k: c.get("/api/officer/overview", headers=v).json() for k, v in (("road", road), ("waste", waste), ("all", boss))}
    new = {k: after[k]["cases"]["new"] - before[k]["cases"]["new"] for k in after}
    assert new == {"road": 1, "waste": 0, "all": 1}
    o = after["road"]["officer"]
    assert (o["department_id"], o["level"], o["department"]) == ("D001", "DUTY", "Public Works Department")
    assert c.get("/api/officer/overview?department_id=D003", headers=road).json()["officer"]["department_id"] == "D001"
    assert c.get("/api/officer/overview", headers=h).status_code == 401


def test_switched_off_account_is_told_only_with_the_right_password(c):
    officer("pl.off", "D002")
    boss = login(c, "pl.admin")
    h = login(c, "pl.off")
    row = next(o for o in c.get("/api/officers", headers=boss).json() if o["username"] == "pl.off")
    assert row["last_login_at"] and row["open_cases"] == 0 and "password" not in str(row)
    assert c.patch("/api/officers/pl.off", json={"active": False}, headers=boss).status_code == 200
    assert c.get("/api/officer/summary", headers=h).status_code == 401
    wrong = c.post("/api/auth/officer/login", json={"username": "pl.off", "password": "not-the-password"})
    right = c.post("/api/auth/officer/login", json={"username": "pl.off", "password": "Test-password-2026"})
    assert wrong.status_code == 401 and right.status_code == 401 and "switched off" in right.json()["detail"]
    assert c.patch("/api/officers/pl.off", json={"active": True, "password": "Another-password-1"}, headers=boss).status_code == 200
    assert c.post("/api/auth/officer/login", json={"username": "pl.off", "password": "Another-password-1"}).status_code == 200


def test_local_account_check_and_single_reset(c, tmp_path, monkeypatch):
    from app.db import local_officers as lo

    monkeypatch.setattr(lo, "DUTY", {"D004": "zz001"})
    f = tmp_path / "accounts.txt"
    lo.seed(file=f)
    assert set(lo.check(f).values()) == {"ok"}
    old = lo._saved(f)
    assert lo.seed("zz001", f)["rotated"] == ["zz001"]
    new = lo._saved(f)
    assert new["zz001"] != old["zz001"] and new["zz.senior"] == old["zz.senior"] and lo.check(f)["zz001"] == "ok"
    with SessionLocal() as db:
        from app.db.models import Officer
        for o in db.scalars(select(Officer).where(Officer.username.like("zz%"))):
            o.active = False
        db.commit()
    assert set(lo.check(f).values()) == {"switched off"}


def test_the_password_file_is_arranged_by_department_and_the_older_layout_is_still_read(c, tmp_path, monkeypatch):
    from app.db import local_officers as lo

    monkeypatch.setattr(lo, "DUTY", {"D002": "yy001", "D020": "yx001"})
    f = tmp_path / "accounts.txt"
    pw = {name: f"Test-{i}-password" for i, (_, _, name) in enumerate(lo.accounts())}
    f.write_text("# username, password, department, level\n" + "".join(f"{n:<26}{pw[n]:<28}{d}  {level}\n" for d, level, n in lo.accounts()), encoding="utf-8")
    assert lo._saved(f) == pw
    lo._write(f, lo._saved(f))
    text = f.read_text(encoding="utf-8")
    assert lo._saved(f) == pw
    assert "DEPARTMENT: WATER SUPPLY\nDepartment ID: D002\n\nDesignation     Username                  Password\nDuty Officer    yy001 " in text
    assert "DEPARTMENT: DISTRICT GRIEVANCE COORDINATION CELL\nDepartment ID: D020\n" in text and "Senior Officer  yx.senior " in text
