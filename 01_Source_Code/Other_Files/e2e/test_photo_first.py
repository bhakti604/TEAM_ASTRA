"""A complaint that starts with a photo, in a real browser. MOCKED image model (scripted_eyes.py): these tests are about the screens and the flow."""
import json
import re
import urllib.request

import pytest
from playwright.sync_api import expect

from conftest import API, WEB
from proof import photo, scene
from test_extensions import case_page
from test_scenarios import api, citizen, make_officer, officer

SERVER = "scripted_eyes:app"


def eyes(*codes, objects="", colour="unknown"):
    r = urllib.request.Request(f"{API}/test/eyes?objects={objects.replace(' ', '%20')}&colour={colour}", json.dumps(list(codes)).encode(), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r).read())


def start(p, *files, name="Use a photo"):
    p.get_by_test_id("three-ways").get_by_role("button", name=name).click()
    for f in files:
        p.get_by_test_id("photo-gallery").last.set_input_files(f)


def tap(p, name):
    p.get_by_role("button", name=name, exact=True).last.click()


def answer_place(p, place="Mahur bus stand, Mahur"):
    p.fill("#composer", place)
    p.get_by_role("button", name="Send", exact=True).click()  # waits until the reply before it has arrived


def register(p):
    """Answers what is still open and confirms the ticket."""
    for _ in range(5):
        yes = p.get_by_role("button", name="Yes, send it")
        q = p.get_by_text(re.compile("how long|how many days|since when|immediate danger", re.I)).last
        expect(yes.or_(q).last).to_be_visible()
        if yes.count():
            break
        answer_place(p, "No" if "danger" in q.inner_text().lower() else "2 days")
        p.wait_for_timeout(900)
    before = p.locator("p.font-mono.text-2xl").count()
    tap(p, "Yes, send it")
    gid = p.locator("p.font-mono.text-2xl")
    expect(gid).to_have_count(before + 1)  # a new number, not the one of an earlier complaint in this conversation
    gid = gid.last
    return gid.inner_text().strip()


@pytest.mark.parametrize("mobile", [True, False])
def test_photo_only_from_home_to_officer(person, mobile):
    p = citizen(person, mobile=mobile)
    expect(p.get_by_test_id("three-ways").get_by_role("button")).to_have_count(3)
    n = eyes("overflowing_dustbin", "scattered_garbage", objects="public dustbin,garbage")
    start(p, photo(scene(31, hole=True)))
    expect(p.get_by_text("an outside AI service")).to_be_visible()
    assert eyes("overflowing_dustbin", "scattered_garbage", objects="public dustbin,garbage") == n  # nothing is sent before the citizen agrees
    tap(p, "I agree, look at the photo")
    expect(p.get_by_text("I can see what appears to be an overflowing dustbin and scattered garbage. Is this the problem you want to report?")).to_be_visible()
    expect(p.get_by_role("button", name="No, let me explain")).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    tap(p, "Yes, correct")
    expect(p.get_by_test_id("place-photo").get_by_alt_text("Photo of the problem")).to_have_count(1)  # the photo came along
    answer_place(p, "Mahur bus stand, Mahur" if mobile else "Kinwat bus stand, Kinwat")  # another place, or the app says "already reported"
    gid = register(p)
    make_officer("photo.officer", "D003")
    o = officer(person, "photo.officer")
    case_page(o, gid)
    card = o.get_by_test_id("case-visual")
    expect(card.get_by_text("Confirmed by the citizen")).to_be_visible()
    expect(card.get_by_text("Seen: overflowing_dustbin")).to_be_visible()
    expect(card.locator("img")).to_have_count(1)
    if mobile:
        return
    o.get_by_role("button", name="Correct this reading").click()
    o.get_by_label("What does the photo really show?").select_option("garbage_dump")
    o.get_by_label("Reason", exact=True).last.fill("There is no bin, it is a dump")
    card.get_by_role("button", name="Save correction").click()
    expect(card.get_by_text("Corrected to: a heap of dumped garbage")).to_be_visible()
    expect(card.get_by_text("Corrections (1)")).to_be_visible()


def test_add_replace_and_remove_several_photos(person):
    p = citizen(person, mobile=True)
    eyes("pothole")
    start(p, [photo(scene(1)), photo(scene(2)), photo(scene(3))])
    pics = p.get_by_test_id("photo-start").get_by_alt_text("Photo of the problem")
    expect(pics).to_have_count(3)
    p.get_by_role("button", name="Remove this photo").first.click()
    expect(pics).to_have_count(2)
    old = [x.get_attribute("src") for x in pics.all()]
    with p.expect_file_chooser() as f:
        p.get_by_role("button", name="Replace").first.click()
    f.value.set_files(photo(scene(4)))
    expect(pics.first).not_to_have_attribute("src", old[0])
    expect(pics).to_have_count(2)
    tap(p, "I agree, look at the photo")
    expect(p.get_by_text("a pothole on the road. Is this")).to_be_visible()


@pytest.mark.parametrize("lang,way,agree,question,yes", [("mr", "फोटो द्या", "सहमत आहे, फोटो पाहा", "हीच समस्या नोंदवायची आहे का?", "हो, बरोबर"), ("hi", "फ़ोटो दें", "सहमत हूँ, फ़ोटो देखें", "क्या आप इसी समस्या की शिकायत करना चाहते हैं?", "हाँ, सही है")])
def test_marathi_and_hindi(person, lang, way, agree, question, yes):
    p = citizen(person, lang=lang, mobile=True)
    eyes("pothole")
    start(p, photo(scene(41)), name=way)
    tap(p, agree)
    expect(p.get_by_text(question)).to_be_visible()
    tap(p, yes)
    expect(p.get_by_test_id("place-photo")).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_private_tank(person):
    p = citizen(person)
    eyes("overflowing_water_tank")
    start(p, photo(scene(51)))
    tap(p, "I agree, look at the photo")
    for x in ("Public water tank", "Private water tank", "Not sure"):
        expect(p.get_by_role("button", name=x, exact=True)).to_be_visible()
    tap(p, "Private water tank")
    expect(p.get_by_text("normally the responsibility of its owner")).to_be_visible()
    tap(p, "Yes, report it")
    expect(p.get_by_test_id("place-photo")).to_be_visible()
    answer_place(p)
    gid = register(p)
    g = api("GET", f"/api/grievances/{gid}")[1]
    assert g["gate"]["decision"] == "HUMAN_REVIEW" and "private" in g["gate"]["reason"]


def test_two_problems_become_two_complaints_with_the_photo(person):
    p = citizen(person)
    eyes("overflowing_dustbin", "overflowing_water_tank")
    start(p, photo(scene(61)))
    tap(p, "I agree, look at the photo")
    expect(p.get_by_text("more than one problem")).to_be_visible()
    tap(p, "Report all of these")
    tap(p, "Continue with both")
    expect(p.get_by_test_id("place-photo")).to_be_visible()
    answer_place(p, "Hadgaon bus stand, Hadgaon")
    first = register(p)
    p.get_by_role("button", name=re.compile("continue|next", re.I)).last.click()
    p.wait_for_timeout(1500)
    if not p.get_by_role("button", name="Yes, send it").count():
        answer_place(p, "Hadgaon bus stand, Hadgaon")
        p.wait_for_timeout(900)
    second = register(p)
    p.wait_for_timeout(2500)
    assert first != second and all(len(api("GET", f"/api/grievances/{g}/photos")[1]) == 1 for g in (first, second))


def test_danger_shows_help_at_once(person):
    p = citizen(person, mobile=True)
    eyes("fallen_wire")
    start(p, photo(scene(71)))
    tap(p, "I agree, look at the photo")
    expect(p.get_by_text("Do not go closer for another photo.")).to_be_visible()
    expect(p.get_by_text("112").first).to_be_visible()


def test_unclear_photo_then_own_words(person):
    p = citizen(person)
    eyes()
    start(p, photo(scene(81)))
    tap(p, "I agree, look at the photo")
    expect(p.get_by_text("I couldn't clearly identify a civic problem in this photograph. You can upload another photograph or describe the problem.")).to_be_visible()
    tap(p, "Describe the problem")
    p.fill("#composer", "There are potholes on the road near the bank in Mahur since 3 days")
    p.keyboard.press("Enter")
    gid = register(p)
    p.wait_for_timeout(2000)
    assert len(api("GET", f"/api/grievances/{gid}/photos")[1]) == 1  # the photo was kept
    assert api("GET", f"/api/grievances/{gid}/visual")[1]["citizen"] == "DESCRIBED_BY_CITIZEN"


def test_model_failure_keeps_the_photo(person):
    p = citizen(person)
    eyes("fail")
    start(p, photo(scene(91)))
    tap(p, "I agree, look at the photo")
    expect(p.get_by_text("I cannot understand photos automatically right now.")).to_be_visible()
    tap(p, "Describe the problem")
    expect(p.locator("#composer")).to_be_focused()


def test_confidential_report_never_sends_the_photo(person):
    p = citizen(person)
    n = eyes("pothole")
    sent = []
    p.on("request", lambda r: sent.append(r.url) if "/api/intake/photo" in r.url else None)
    p.get_by_text("Confidential", exact=False).first.click()
    p.get_by_test_id("three-ways").get_by_role("button", name="Use a photo").click()
    expect(p.get_by_text("never sent to an outside AI service")).to_be_visible()
    expect(p.get_by_test_id("photo-start")).to_have_count(0)
    assert not sent and eyes("pothole") == n


def test_photos_of_an_abandoned_try_do_not_join_another_complaint(person):
    p = citizen(person)
    eyes("pothole")
    start(p, photo(scene(95)))
    p.goto(WEB + "/citizen")
    p.fill("#composer", "The streetlight near the bank in Mahur is not working since 3 days")
    p.keyboard.press("Enter")
    gid = register(p)
    p.wait_for_timeout(1500)
    assert api("GET", f"/api/grievances/{gid}/photos")[1] == []
