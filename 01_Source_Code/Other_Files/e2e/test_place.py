"""Photo and optional GPS in a real browser. Positions are SIMULATED by the browser (Playwright geolocation, or a stub for the errors a
simulated phone cannot produce). This is no test of a real GPS receiver."""
import io
import re
from datetime import datetime

import pytest
from PIL import Image
from playwright.sync_api import expect

from conftest import WEB
from proof import photo, scene
from test_extensions import case_page
from test_judges import everything, staff
from test_live import desk
from test_scenarios import api, citizen, make_officer, officer

MAHUR, KINWAT, AMRAVATI, NANDED = (19.82, 77.93), (19.62, 78.20), (20.93, 77.75), (19.15, 77.31)
GPS = "Use my current location (Optional)"
# counts what the page asks the phone for; watchPosition would be following somebody
SPY = """(() => { window.__asked = 0; window.__watched = 0;
  const g = Geolocation.prototype, one = g.getCurrentPosition, all = g.watchPosition;
  g.getCurrentPosition = function (...a) { window.__asked++; return one.apply(this, a); };
  g.watchPosition = function (...a) { window.__watched++; return all.apply(this, a); }; })()"""
FAIL = "Geolocation.prototype.getCurrentPosition = (ok, no) => setTimeout(() => no({{ code: {} }}), 50)"
NONE = "Object.defineProperty(Object.getPrototypeOf(navigator), 'geolocation', { get: undefined }); delete Object.getPrototypeOf(navigator).geolocation;"


def at(p, where, accuracy=15):
    p.context.grant_permissions(["geolocation"])
    p.context.set_geolocation({"latitude": where[0], "longitude": where[1], "accuracy": accuracy})


def ticket(p, words):
    p.fill("#composer", words)
    p.keyboard.press("Enter")
    expect(p.get_by_role("button", name="Yes, send it")).to_be_visible()


def again(c, script):
    """The script runs before the page; registration has to be finished first."""
    expect(c.locator("#composer")).to_be_visible()
    c.add_init_script(script)
    c.goto(WEB + "/citizen")


def choice(p, label):
    return p.locator("label").filter(has_text=re.compile("^" + label)).locator("select")


def pothole(place):
    return f"There is a deep pothole on the road near the bank in {place} since 3 days"


def press(p, name):
    p.get_by_role("button", name=name, exact=True).last.click()


def send(p):
    press(p, "Yes, send it")
    gid = p.locator("p.font-mono.text-2xl").last
    expect(gid).to_be_visible()
    return gid.inner_text().strip()


def place_of(gid):
    s, r = api("GET", f"/api/grievances/{gid}/location")
    assert s == 200, r
    return r


def gallery(p, *a):
    p.locator("input[type=file]").last.set_input_files(photo(*a))


def test_gps_granted_and_confirmed(person):
    c = citizen(person)
    again(c, SPY)
    at(c, MAHUR)
    heard = everything(c)
    ticket(c, pothole("Mahur"))
    box = c.get_by_test_id("place-photo")
    for name in (GPS, "Enter location manually", "Continue without GPS"):
        expect(box.get_by_role("button", name=name)).to_be_visible()
    expect(box).to_contain_text("Sharing your location can help us identify the complaint location more accurately. This is optional.")
    assert c.evaluate("window.__asked") == 0  # never by itself, also when the browser already allows it
    press(c, GPS)
    ask = c.get_by_test_id("place-confirm")
    expect(ask).to_contain_text("Is this where the problem is happening?")
    expect(ask).to_contain_text("Mahur taluka")
    expect(ask).to_contain_text("15 m")
    expect(ask.get_by_role("img")).to_be_visible()
    for name in ("Yes, use this location", "Change location", "Enter manually", "Remove GPS location"):
        expect(ask.get_by_role("button", name=name)).to_be_visible()
    press(c, "Yes, use this location")
    expect(c.get_by_test_id("place-confirmed")).to_contain_text("Mahur")
    gid = send(c)
    assert (c.evaluate("window.__asked"), c.evaluate("window.__watched")) == (1, 0)
    assert not [u for u in heard if re.match(r"https?://(?!localhost|127)", u)]  # no map service
    assert not [u for u in heard if u.startswith("http") and "19.8" in u]  # not in an address either
    r = place_of(gid)
    assert r["status"] == "GPS-assisted location" and r["complaint"]["accuracy_m"] == 15
    # the department that leads the case sees it, the list does not
    o = desk(person, "pl.road", "D001")
    expect(o.get_by_text(gid).first).to_be_visible()
    assert "19.82" not in o.locator("body").inner_text()
    case_page(o, gid)
    expect(o.get_by_test_id("case-location")).to_contain_text("GPS-assisted location")
    expect(o.get_by_test_id("case-location")).to_contain_text("19.82, 77.93")
    at(o, (19.8203, 77.93))
    press(o, "Record that I am at the site")
    expect(o.get_by_test_id("case-location")).to_contain_text(re.compile(r"officer at the site: about \d+ m"))
    # and the citizen can take it back
    press(c, "Remove my shared location")
    expect(c.get_by_text("The location was removed. The written place stays.")).to_be_visible()
    assert place_of(gid)["complaint"] is None


@pytest.mark.parametrize("why,script,text", [
    ("denied", FAIL.format(1), "Location sharing is optional. You can enter the complaint location manually."),
    ("off", FAIL.format(2), "GPS may be off"), ("timeout", FAIL.format(3), "took too long"), ("unsupported", NONE, "cannot share a location here")], ids=["denied", "off", "timeout", "unsupported"])
def test_without_a_position_the_complaint_goes_on(person, why, script, text):
    c = citizen(person)
    again(c, script)
    ticket(c, pothole("Kinwat"))
    press(c, GPS)
    expect(c.get_by_test_id("gps-trouble")).to_contain_text(text)
    gid = send(c)
    assert place_of(gid)["status"] == "Manual location"


def test_real_permission_refusal(person):
    c = citizen(person)  # no permission was given to this browser profile
    again(c, SPY)
    ticket(c, pothole("Kinwat"))
    press(c, GPS)
    expect(c.get_by_test_id("gps-trouble")).to_contain_text("Location sharing is optional.")
    c.wait_for_timeout(1500)
    assert c.evaluate("window.__asked") == 1  # not asked again
    press(c, "Continue without GPS")
    expect(c.get_by_role("button", name=GPS)).to_have_count(0)
    send(c)


def test_poor_accuracy_lets_the_citizen_choose(person):
    c = citizen(person)
    at(c, (18.95, 77.55), 15000)
    ticket(c, pothole("Naigaon"))
    press(c, GPS)
    ask = c.get_by_test_id("place-confirm")
    expect(ask).to_contain_text("This location is not exact")
    expect(ask).to_contain_text("15 km")
    expect(ask.get_by_role("button", name="Yes, use this location")).to_be_disabled()
    ask.get_by_label("Which taluka is the problem in?").select_option("Naigaon")
    press(c, "Yes, use this location")
    assert place_of(send(c))["complaint"]["accuracy_m"] == 15000


def test_citizen_outside_reports_a_problem_inside(person):
    c = citizen(person)
    at(c, AMRAVATI)
    ticket(c, pothole("Mahur"))
    press(c, GPS)
    ask = c.get_by_test_id("place-confirm")
    expect(ask).to_contain_text("seems to be outside Nanded district")
    expect(ask.get_by_role("button", name="Yes, use this location")).to_have_count(0)
    press(c, "Enter manually")
    expect(choice(c, "Taluka")).to_have_value("Mahur")
    r = place_of(send(c))
    assert r["status"] == "Manual location" and r["complaint"] is None


def test_citizen_inside_reports_a_problem_outside(person):
    c = citizen(person)
    at(c, NANDED)
    c.fill("#composer", "Garbage is not collected in Amravati city since 3 days")
    c.keyboard.press("Enter")
    expect(c.get_by_text("Amravati is outside our service area").first).to_be_visible()
    expect(c.get_by_role("button", name="Yes, send it")).to_have_count(0)


def test_another_taluka_is_asked_not_overwritten(person):
    c = citizen(person)
    at(c, KINWAT)
    ticket(c, pothole("Mahur"))
    press(c, GPS)
    press(c, "Yes, use this location")
    q = c.get_by_test_id("place-taluka")
    expect(q).to_contain_text("Your complaint says Mahur taluka, but this position seems to be in Kinwat")
    press(c, "Mahur")
    expect(c.get_by_test_id("place-confirmed")).to_have_count(0)
    press(c, GPS)
    press(c, "Yes, use this location")
    press(c, "Kinwat")
    expect(c.get_by_test_id("place-confirmed")).to_contain_text("Kinwat")
    gid = send(c)
    assert api("GET", f"/api/grievances/{gid}")[1]["taluka"] == "Kinwat" and place_of(gid)["status"] == "GPS-assisted location"


def test_a_later_change_of_the_taluka_drops_the_position(person):
    c = citizen(person)
    at(c, MAHUR)
    ticket(c, pothole("Mahur"))
    press(c, GPS)
    press(c, "Yes, use this location")
    press(c, "Edit")
    choice(c, "Taluka").select_option("Bhokar")
    expect(c.get_by_test_id("place-confirmed")).to_have_count(0)
    press(c, "Done")
    r = place_of(send(c))
    assert r["place"].endswith("Bhokar") and r["complaint"] is None


def test_gps_answers_the_question_where(person):
    c = citizen(person)
    at(c, (19.4312, 77.8705))
    c.fill("#composer", "Garbage is not being collected since 3 days")
    c.keyboard.press("Enter")
    expect(c.get_by_role("button", name=GPS)).to_be_visible()
    press(c, GPS)
    press(c, "Yes, use this location")
    expect(c.get_by_text("Himayatnagar", exact=True).first).to_be_visible()
    yes = c.get_by_role("button", name="Yes, send it")
    c.wait_for_timeout(1500)
    if not yes.count():  # the assistant also wants the village
        c.fill("#composer", "Near the bus stand, Himayatnagar")
        c.keyboard.press("Enter")
    expect(yes).to_be_visible()
    r = place_of(send(c))
    assert r["status"] == "GPS-assisted location" and r["review"] == []


# ---------- photos

def sent_photos(c):
    """The photo files that leave the browser, as the server receives them."""
    out = []

    def look(q):
        if q.method == "POST" and q.url.endswith("/photos"):
            body = q.post_data_buffer or b""
            i, j = body.find(b"\xff\xd8\xff"), body.rfind(b"\xff\xd9")
            out.append((body[i:j + 2], b'name="use_location"\r\n\r\ntrue' in body))

    c.context.on("request", look)
    return out


def gps_in(data):
    return dict(Image.open(io.BytesIO(data)).getexif().get_ifd(0x8825))


def test_photo_position_refused_never_leaves_the_phone(person):
    c = citizen(person)
    out = sent_photos(c)
    ticket(c, pothole("Kinwat"))
    gallery(c, scene(901), datetime.utcnow(), KINWAT)
    expect(c.get_by_test_id("photo-consent")).to_contain_text("This photo contains the place where it was taken")
    press(c, "No, remove it")
    expect(c.get_by_text("The location was removed from the photo.")).to_be_visible()
    gid = send(c)
    expect(c.get_by_alt_text("Photo of the problem").first).to_be_visible()
    c.wait_for_timeout(500)
    assert len(out) == 1 and out[0][1] is False and gps_in(out[0][0]) == {}
    r = place_of(gid)
    assert r["photo"] is None and r["review"] == []


def test_photo_place_used_and_different_from_here(person):
    c = citizen(person)
    out = sent_photos(c)
    at(c, KINWAT)
    ticket(c, pothole("Mahur"))
    gallery(c, scene(902), datetime.utcnow(), MAHUR)
    press(c, "Yes, use the photo's location")
    expect(c.get_by_test_id("place-confirm")).to_contain_text("Mahur taluka")
    press(c, "Change location")
    press(c, "Find my location again")
    q = c.get_by_test_id("place-differ")
    expect(q).to_contain_text("Your current location is different from the photograph location. Where is the actual problem?")
    for name in ("Photograph location", "Current location", "Enter another location manually"):
        expect(q.get_by_role("button", name=name)).to_be_visible()
    press(c, "Photograph location")
    press(c, "Yes, use this location")
    gid = send(c)
    expect(c.get_by_alt_text("Photo of the problem").first).to_be_visible()
    c.wait_for_timeout(500)
    assert out[0][1] is True and gps_in(out[0][0])
    r = place_of(gid)
    assert r["status"].startswith("Citizen-confirmed location") and r["photo"]["lat"] == pytest.approx(MAHUR[0], abs=1e-3) and r["review"] == []


def test_remove_gps_also_cleans_the_waiting_photo(person):
    c = citizen(person)
    out = sent_photos(c)
    ticket(c, pothole("Mahur"))
    gallery(c, scene(903), datetime.utcnow(), MAHUR)
    press(c, "Yes, use the photo's location")
    press(c, "Yes, use this location")
    press(c, "Remove GPS location")
    expect(c.get_by_test_id("place-confirmed")).to_have_count(0)
    c.wait_for_timeout(800)
    gid = send(c)
    expect(c.get_by_alt_text("Photo of the problem").first).to_be_visible()
    c.wait_for_timeout(500)
    assert out[0][1] is False and gps_in(out[0][0]) == {} and place_of(gid)["complaint"] is None


def test_photo_without_position_and_a_file_that_is_no_photo(person):
    c = citizen(person)
    ticket(c, pothole("Kinwat"))
    c.locator("input[type=file]").last.set_input_files({"name": "x.png", "mimeType": "image/png", "buffer": b"not an image"})
    expect(c.get_by_text("This photo could not be added")).to_be_visible()
    gallery(c, scene(904))
    expect(c.get_by_test_id("photo-consent")).to_have_count(0)  # nothing to ask
    expect(c.get_by_alt_text("Photo of the problem")).to_have_count(1)
    gid = send(c)
    expect(c.get_by_alt_text("Photo of the problem").first).to_be_visible()
    assert place_of(gid)["status"] == "Manual location"


@pytest.mark.parametrize("closed", [False, True])
def test_photo_chosen_without_connection(person, closed):
    c = citizen(person)
    ticket(c, pothole("Bhokar"))
    c.context.set_offline(True)
    gallery(c, scene(905 + closed))
    expect(c.get_by_alt_text("Photo of the problem")).to_be_visible()
    press(c, "Yes, send it")
    expect(c.get_by_test_id("outbox").first).to_be_visible()
    if closed:  # the page is opened again: the photo waited on the phone
        c.context.set_offline(False)
        c.goto(WEB + "/citizen")
    c.context.set_offline(False)
    gid = c.locator("p.font-mono.text-2xl").last
    expect(gid).to_be_visible(timeout=30000)
    gid = gid.inner_text().strip()
    expect(c.get_by_alt_text("Photo of the problem").first).to_be_visible(timeout=20000)
    assert len(api("GET", f"/api/grievances/{gid}/photos")[1]) == 1


# ---------- private complaints, phone, languages

def test_anonymous_without_gps_keeps_nothing(person):
    p = person()
    p.goto(WEB + "/private")
    p.get_by_role("button", name="Start an anonymous complaint").click()
    p.get_by_label("I have written the code down").check()
    p.get_by_role("button", name="Continue").click()
    out = sent_photos(p)
    ticket(p, pothole("Mahur"))
    expect(p.get_by_test_id("place-photo")).to_contain_text("A location can reveal who you are")
    gallery(p, scene(907), datetime.utcnow(), MAHUR)
    expect(p.get_by_text("The location was removed from the photo.")).to_be_visible()  # no question: it is always removed
    press(p, "Continue without GPS")
    gid = send(p)
    expect(p.get_by_alt_text("Photo of the problem").first).to_be_visible()
    p.wait_for_timeout(500)
    assert gps_in(out[0][0]) == {}
    r = place_of(gid)
    assert r["complaint"] is None and r["photo"] is None


def test_confidential_without_gps(person):
    c = citizen(person)
    ticket(c, pothole("Mahur"))
    press(c, "Make it confidential")
    expect(c.get_by_test_id("place-photo")).to_contain_text("only an area of about 1 km is kept")
    r = place_of(send(c))
    assert r["hidden"] and r["complaint"] is None


@pytest.mark.parametrize("lang,words", [
    ("mr", ("माझे सध्याचे स्थान वापरा (ऐच्छिक)", "ठिकाण स्वतः भरा", "GPS शिवाय पुढे जा", "समस्या याच ठिकाणी आहे का?")),
    ("hi", ("मेरी वर्तमान लोकेशन का उपयोग करें (वैकल्पिक)", "स्थान स्वयं दर्ज करें", "GPS के बिना आगे बढ़ें", "क्या समस्या इसी स्थान पर है?"))])
def test_phone_in_two_languages(person, lang, words):
    c = citizen(person, lang=lang, mobile=True)
    at(c, MAHUR)
    c.fill("#composer", {"mr": "माहूरमध्ये बँकेजवळ रस्त्यावर ३ दिवसांपासून मोठा खड्डा आहे", "hi": "माहूर में बैंक के पास सड़क पर 3 दिन से बड़ा गड्ढा है"}[lang])
    c.keyboard.press("Enter")
    box = c.get_by_test_id("place-photo")
    expect(box).to_be_visible()
    for w in words[:3]:
        b = box.get_by_role("button", name=w)
        expect(b).to_be_visible()
        assert b.bounding_box()["height"] >= 48
    assert c.get_by_test_id("photo-camera").get_attribute("capture") == "environment"  # opens the camera on a phone
    assert c.get_by_test_id("photo-gallery").get_attribute("capture") is None
    box.get_by_role("button", name=words[0]).click()
    expect(c.get_by_test_id("place-confirm")).to_contain_text(words[3])
    assert c.evaluate("document.documentElement.scrollWidth <= innerWidth")


# ---------- the desk of each department

def test_overview_of_two_departments_and_the_admin(person):
    c = citizen(person)
    road, waste = desk(person, "ov.road", "D001"), desk(person, "ov.waste", "D003")
    admin = officer(person)
    for o, name in ((road, "Public Works Department (D001)"), (waste, "Sanitation Department (D003)"), (admin, "All departments")):
        o.goto(WEB + "/officer")
        expect(o.get_by_test_id("overview")).to_contain_text(name)
    expect(road.get_by_test_id("overview")).to_contain_text("Duty officer")
    expect(road.get_by_test_id("overview")).to_contain_text("ov.road")
    new = lambda o: int(o.get_by_test_id("overview").get_by_role("button", name=re.compile("New in 24 hours")).inner_text().split()[0])  # noqa: E731
    before = new(road), new(waste), new(admin)
    ticket(c, pothole("Umri"))
    gid = send(c)
    expect(road.get_by_text(gid).first).to_be_visible(timeout=10000)
    road.wait_for_timeout(1500)
    assert (new(road), new(waste), new(admin)) == (before[0] + 1, before[1], before[2] + 1)
    road.get_by_role("button", name=re.compile("New in 24 hours")).click()
    expect(road.get_by_role("button", name=re.compile("^New complaints"))).to_have_attribute("aria-pressed", "true")
    road.get_by_role("button", name=re.compile("^Filters")).click()
    expect(choice(road, "Department")).to_have_count(0)  # the department is that of the account
    admin.get_by_role("button", name=re.compile("^Filters")).click()
    expect(choice(admin, "Department")).to_have_count(1)
    waste.goto(f"{WEB}/officer/grievances/{gid}")
    expect(waste.get_by_test_id("case-location")).to_have_count(0)


def test_admin_switches_an_account_off_and_on(person):
    make_officer("ov.off", "D002")
    a = officer(person)
    a.goto(WEB + "/officer/team")
    line = a.locator("li").filter(has_text="ov.off")
    expect(line).to_contain_text("has not signed in yet")
    line.get_by_role("button", name="Deactivate").click()
    expect(line).not_to_contain_text("inactive")  # one press is not enough
    line.get_by_role("button", name="Press again to switch off").click()
    expect(line).to_contain_text("inactive")
    o = person()
    o.goto(WEB + "/officer/login")
    o.get_by_label(re.compile("Username", re.I)).fill("ov.off")
    o.get_by_label("Password", exact=True).fill("e2e-only-password")
    o.get_by_role("button", name=re.compile("Sign in|Log in", re.I)).click()
    expect(o.get_by_text("This account is switched off")).to_be_visible()
    line.get_by_role("button", name="Activate").click()
    expect(line).not_to_contain_text("inactive")
    o.get_by_role("button", name=re.compile("Sign in|Log in", re.I)).click()
    expect(o.get_by_test_id("overview")).to_contain_text("Water Supply Department (D002)")
    line.get_by_role("button", name="Edit").click()
    box = a.get_by_test_id("edit-ov.off")
    choice(box, "Department").select_option("D005")
    box.get_by_role("button", name="Save department, level and area").click()
    o.reload()
    expect(o.get_by_test_id("overview")).to_contain_text("Electricity Distribution Department (D005)")
