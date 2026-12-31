"""The three demo scenarios and the main screens, in a real browser."""
import io
import itertools
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image
from playwright.sync_api import expect

from conftest import ADMIN, API, PASSWORD, SERVICE, WEB
from proof import answer_policy_questions, prove_repair

_n = itertools.count(1)


def api(method, path, body=None):
    """Machine calls (the service token), for the steps a department system or a clock would do."""
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-Officer-Token": SERVICE})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def citizen(person, name="Asha Test", **kw):
    p = person(**kw)
    p.goto(WEB + "/citizen")
    p.wait_for_url("**/login**")
    p.goto(WEB + "/register?next=/citizen")
    p.fill("#name", name)
    p.fill("#phone", f"98111{next(_n):05d}")
    p.fill("#password", "citizen-pass")
    p.locator("button[type=submit]").click()
    p.wait_for_url("**/citizen")
    return p


def file(p, text, submit="Yes, send it", safe=None):
    p.fill("#composer", text)
    p.keyboard.press("Enter")
    if safe:  # a sensitive complaint opens the safe screen first
        p.get_by_role("button", name=safe).click()
    b = p.get_by_role("button", name=submit).last
    expect(b).to_be_visible()
    b.click()
    gid = p.locator("p.font-mono.text-2xl").last
    expect(gid).to_be_visible()
    return gid.inner_text().strip()


def officer(person, user=ADMIN):
    p = person()
    p.goto(WEB + "/officer")
    p.wait_for_url("**/officer/login")
    p.fill("#u", user)
    p.fill("#p", PASSWORD)
    p.get_by_role("button", name="Sign in").click()
    p.wait_for_url(re.compile(r"/officer$"))
    return p


def track(p, gid):
    p.goto(WEB + "/citizen")
    p.get_by_role("button", name="My complaints").click()
    p.get_by_role("main").get_by_text(gid).click()


def make_officer(username, dept, level="DUTY"):
    code, _ = api("POST", "/api/officers", {"username": username, "name": username.replace(".", " ").title(), "department_id": dept, "level": level, "password": PASSWORD})
    assert code in (201, 409)
    return username


def test_scenario_1_routine(person):
    c = citizen(person)
    gid = file(c, "The streetlight near Shivaji Chowk in Mukhed has not worked for ten days")
    track(c, gid)
    answer_policy_questions(c, api, gid)
    make_officer("light.officer", "D005")
    o = officer(person, "light.officer")
    o.goto(f"{WEB}/officer/grievances/{gid}")
    expect(o.get_by_text("AUTO_ROUTE · R4_AUTO_OK")).to_be_visible()
    expect(o.get_by_text("similarity").first).to_be_visible()  # similar past cases
    o.goto(WEB + "/officer/work-orders")
    row = o.locator("li[data-testid^=wo-]", has_text=gid)
    row.get_by_role("button", name="Start work").click()
    expect(row.get_by_text("Work started")).to_be_visible()
    if prove_repair(c, o, api, gid, seed=41, boss=lambda: officer(person, make_officer("light.supervisor", "D005", "SUPERVISOR"))):
        o.goto(WEB + "/officer/work-orders")
    row.get_by_role("button", name="Mark completed").click()
    row.get_by_label("What was done").fill("Lamp replaced")
    row.get_by_role("button", name="Save").click()
    expect(row).to_have_count(0)  # no longer open
    track(c, gid)
    expect(c.get_by_text("Is the problem fixed?")).to_be_visible()
    c.get_by_role("button", name="Yes, fixed").click()
    expect(c.get_by_text("Thank you! Complaint closed.")).to_be_visible()
    code, g = api("GET", f"/api/grievances/{gid}")
    assert g["status"] == "CLOSED" and g["citizen_confirmed"]
    audit = api("GET", f"/api/audit-logs?record_id={gid}")[1]
    assert {"AI_SYSTEM", "HUMAN_OFFICER", "CITIZEN"} <= {a["actor"] for a in audit}
    assert {"light.officer"} <= {a["agent"] for a in audit if a["actor"] == "HUMAN_OFFICER"} <= {"light.officer", "light.supervisor"}  # the supervisor only accepts photos


def test_scenario_2_sensitive_in_hindi(person):
    c = citizen(person, lang="hi")
    gid = file(c, "नांदेड में कॉलेज के बाहर एक आदमी रोज़ लड़कियों का पीछा करता है", submit="हाँ, भेजें", safe="गोपनीय मदद माँगें")
    expect(c.get_by_text("1098").first).to_be_visible()  # helplines shown
    o = officer(person)
    o.goto(f"{WEB}/officer/grievances/{gid}")
    expect(o.get_by_text("HUMAN_REVIEW · R1_SENSITIVE")).to_be_visible()
    expect(o.get_by_text("sensitive · identity hidden")).to_be_visible()
    o.get_by_role("button", name="Draft with AI").click()
    expect(o.get_by_label("Reply text")).to_have_value(re.compile("112.*1098.*181", re.S))
    code, r = api("PATCH", f"/api/grievances/{gid}/status", {"actor": "AI_SYSTEM", "model": "x", "confidence": 0.99, "reason": "auto", "status": "RESOLVED"})
    assert code == 403 and r["detail"]["rule"] == "API_GUARD_SENSITIVE"
    o.reload()
    expect(o.get_by_text(re.compile("BLOCKED")).first).to_be_visible()  # the attempt is on record
    assert api("GET", f"/api/grievances/{gid}")[1]["status"] == "IN_REVIEW"


def test_scenario_3_duplicate_group_and_escalation(person):
    a, b = citizen(person, "Asha"), citizen(person, "Bharat")
    ga = file(a, "Garbage has not been collected for a week near the bus stand in Kinwat town")
    b.fill("#composer", "Garbage is not collected near the bus stand, Kinwat town, for many days")
    b.keyboard.press("Enter")
    b.get_by_role("button", name="Submit my report").click()  # "we already know about this"
    b.get_by_role("button", name="Yes, send it").last.click()
    gb = b.locator("p.font-mono.text-2xl").last.inner_text().strip()
    assert ga != gb  # each keeps an own number
    later = (datetime.now(timezone.utc) + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%S")
    assert api("POST", f"/api/sla/run?as_of={later}")[1]["sla_breach_alerts"] >= 2
    o = officer(person)
    for p, gid, seed in ((a, ga, 51), (b, gb, 52)):  # every complaint of the group needs its own proof
        track(p, gid)
        prove_repair(p, o, api, gid, seed, boss=lambda: officer(person, make_officer("proof.district", "D020", "SENIOR")))
    o.goto(WEB + "/officer/alerts")
    expect(o.get_by_text(re.compile(f"SLA_BREACH {ga}"))).to_be_visible()
    o.goto(WEB + "/officer/incidents")
    group = o.locator("section", has_text=ga)
    expect(group.get_by_role("link", name=gb)).to_be_visible()
    expect(group.get_by_role("button", name="Resolve all")).to_have_count(0)  # not before a human confirmed
    group.get_by_role("button", name="Confirm group").click()
    group.get_by_label("What was done for the group").fill("Garbage lifted and the spot cleaned")
    group.get_by_role("button", name="Resolve all").click()
    expect(o.get_by_test_id("group-outcome")).to_contain_text("✓ All 2 complaints were resolved.")
    expect(o.get_by_test_id("group-outcome")).to_contain_text("2 citizens were told")
    for p, gid in ((a, ga), (b, gb)):
        track(p, gid)
        expect(p.get_by_text("Garbage lifted and the spot cleaned").first).to_be_visible()
    b.get_by_role("button", name="No, not fixed").click()
    b.locator("form").filter(has=b.get_by_role("button", name="Send and reopen")).locator("textarea").fill("Only half of it was lifted")
    b.get_by_role("button", name="Send and reopen").click()
    expect(b.get_by_text("Reopened for senior review").first).to_be_visible()
    assert api("GET", f"/api/grievances/{ga}")[1]["status"] == "RESOLVED"  # the other citizen's case is untouched


def test_department_officer_sees_only_their_department(person):
    c = citizen(person)
    gid = file(c, "The drain is blocked and overflowing in Itwara, Nanded")
    o = officer(person, make_officer("water.officer", "D002"))
    nav = o.get_by_role("navigation", name="Dashboard sections").first
    expect(nav.get_by_text("Work orders")).to_be_visible()
    nav.get_by_role("button", name="All tools").click()
    for hidden in ("Officers", "Kavach", "Sakshi Ledger", "Ask the district"):
        expect(nav.get_by_text(hidden, exact=True)).to_have_count(0)
    o.goto(f"{WEB}/officer/grievances/{gid}")
    expect(o.get_by_text("belongs to another department")).to_be_visible()
    o.goto(WEB + "/officer/team")
    expect(o.get_by_text("for administrators only")).to_be_visible()


def test_admin_creates_an_officer_and_assigns_a_case(person):
    c = citizen(person)
    gid = file(c, "The drain is blocked with garbage in Loha, please check")
    o = officer(person)
    o.goto(WEB + "/officer/team")
    o.get_by_label("Full name").fill("Meena Test")
    o.get_by_label("Username").fill("meena.t")
    o.locator("form select").nth(1).select_option("D003")
    o.get_by_label("First password").fill(PASSWORD)
    o.get_by_role("button", name="Create account").click()
    expect(o.get_by_text("Account meena.t created")).to_be_visible()
    o.goto(f"{WEB}/officer/grievances/{gid}")
    o.locator("#dept").select_option("D003")
    o.get_by_label("Officer", exact=True).select_option("meena.t")
    o.get_by_role("button", name="Assign", exact=True).click()
    expect(o.get_by_text("Assigned to D003 (meena.t)")).to_be_visible()


@pytest.mark.parametrize("path,text", [("insights", "Average days beyond the deadline"), ("map", "By taluka"), ("ask", "Ask the district"), ("eval", "Learning from officers"),
                                       ("ledger", "Sakshi Ledger"), ("drill", "Monsoon Day"), ("mission-control", "Mission Control"), ("kavach", "Prompt injection")])
def test_admin_pages_load(person, path, text):
    o = officer(person)
    o.goto(f"{WEB}/officer/{path}")
    expect(o.locator("main").get_by_text(re.compile(text, re.I)).first).to_be_visible()


def test_ask_the_district_answers_from_data(person):
    o = officer(person)
    o.goto(WEB + "/officer/ask")
    o.get_by_placeholder("e.g. Which department", exact=False).fill("Which department breaches the SLA most?")
    o.get_by_role("button", name="Ask", exact=True).click()
    expect(o.get_by_role("img", name=re.compile("Bar chart"))).to_be_visible()


def test_photo_from_citizen_reaches_the_officer(person):
    c = citizen(person)
    gid = file(c, "There is a deep pothole near the bank in Bhokar")
    b = io.BytesIO()
    Image.new("RGB", (600, 400), "orange").save(b, "PNG")
    c.locator("input[type=file]").last.set_input_files({"name": "p.png", "mimeType": "image/png", "buffer": b.getvalue()})
    expect(c.get_by_alt_text("Photo of the problem")).to_be_visible()
    c.locator("input[type=file]").last.set_input_files({"name": "x.png", "mimeType": "image/png", "buffer": b"not an image"})
    expect(c.get_by_text("This photo could not be added")).to_be_visible()
    o = officer(person)
    o.goto(f"{WEB}/officer/grievances/{gid}")
    expect(o.get_by_alt_text("The problem before the work")).to_be_visible()


# The browser's speech service needs a microphone and the internet, so only its interface is replaced here.
SPEECH = """window.SpeechRecognition = class { start() { setTimeout(() => {
  this.onresult({results: [Object.assign([{transcript: 'गटार तुंबले आहे मुखेड'}], {isFinal: true})]}); this.onend(); }, 200); } stop() {} }"""


def test_speech_is_shown_for_review_and_not_sent(person):
    c = citizen(person, lang="mr", init=SPEECH)
    c.get_by_role("button", name="बोलून तक्रार द्या").click()
    expect(c.locator("#composer")).to_have_value("गटार तुंबले आहे मुखेड")
    expect(c.get_by_text("मी हे ऐकले")).to_be_visible()
    expect(c.get_by_role("button", name="होय, पाठवा")).to_have_count(0)  # nothing was filed or drafted
    c.fill("#composer", "गटार तुंबले आहे, मुखेड बाजार")
    c.keyboard.press("Enter")
    expect(c.get_by_role("button", name="होय, पाठवा")).to_be_visible()


def test_no_speech_service_gives_a_clear_message(person):
    c = citizen(person, init="delete window.SpeechRecognition; delete window.webkitSpeechRecognition; "
                             "Object.defineProperty(window, 'webkitSpeechRecognition', {value: undefined});")
    c.get_by_role("button", name="Speak your complaint").click()
    expect(c.get_by_text("Voice is not available right now")).to_be_visible()


def test_public_pages_in_three_languages(person):
    p = person(lang="mr")
    p.goto(WEB)
    expect(p.get_by_role("heading", level=1)).to_contain_text("प्रत्येक तक्रारीला")
    p.get_by_role("button", name="हिंदी").click()
    expect(p.get_by_role("heading", level=1)).to_contain_text("हर शिकायत को")
    p.goto(WEB + "/login")
    expect(p.get_by_role("heading", level=1)).to_have_text("फिर से स्वागत है")  # the choice is remembered
    p.fill("#phone", "9999999999")
    p.fill("#password", "wrong-one")
    p.locator("button[type=submit]").click()
    expect(p.get_by_text("मोबाइल नंबर या पासवर्ड गलत है।")).to_be_visible()
    p.goto(WEB + "/forgot")
    expect(p.get_by_text("SMS सेवा चालू नहीं है")).to_be_visible()  # honest: no provider configured
    p.goto(WEB)  # the public site only links to the officers' sign-in, never to a page behind it
    assert set(p.eval_on_selector_all("a[href^='/officer']", "x => x.map(a => a.getAttribute('href'))")) == {"/officer/login"}


@pytest.mark.parametrize("path", ["/", "/login", "/register", "/citizen"])
def test_phone_layout_has_no_sideways_scroll(person, path):
    p = citizen(person, mobile=True) if path == "/citizen" else person(mobile=True)
    p.goto(WEB + path)
    p.wait_for_load_state("networkidle")
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def test_phone_verification_screen(person):
    """No SMS provider exists in the test, so its three answers are stubbed; the real flow is covered in the backend tests."""
    p = person()
    ok = {"access-control-allow-origin": "*", "access-control-allow-headers": "*"}
    p.route("**/api/auth/options", lambda r: r.fulfill(json={"phone_codes": True, "require_phone_verification": True}, headers=ok))
    p.route("**/api/auth/verify/send", lambda r: r.fulfill(status=202, json={"sent": True}, headers=ok))
    p.route("**/api/auth/verify", lambda r: r.fulfill(json={"phone_verified": True}, headers=ok))
    p.goto(WEB + "/register?next=/citizen")
    p.fill("#name", "Verify Test")
    p.fill("#phone", "9822200001")
    p.fill("#password", "citizen-pass")
    p.locator("button[type=submit]").click()
    expect(p.get_by_role("heading", name="Verify your mobile number")).to_be_visible()
    expect(p.get_by_role("button", name="Later")).to_have_count(0)  # required: cannot be skipped
    p.get_by_role("button", name="Send code").click()
    p.fill("#code", "123456")
    p.get_by_role("button", name="Verify").click()
    expect(p.locator("#composer")).to_be_visible()


def test_group_message_says_what_really_happened(person):
    """Nothing, a part, everything: policy V4 wants photos for each garbage complaint."""
    active = api("GET", "/api/policy")[1]["active"]
    for v in ("V2", "V3", "V4"):
        if v > active:
            assert api("POST", "/api/policy/activate", {"version": v})[0] == 200
    a, b = citizen(person, "Asha"), citizen(person, "Bharat")
    ga = file(a, "Garbage has not been collected for a week near the bus stand in Biloli town")
    b.fill("#composer", "Garbage is not collected near the bus stand, Biloli town, for many days")
    b.keyboard.press("Enter")
    b.get_by_role("button", name="Submit my report").click()
    b.get_by_role("button", name="Yes, send it").last.click()
    gb = b.locator("p.font-mono.text-2xl").last.inner_text().strip()
    o = officer(person)
    group, out = o.locator("section", has_text=ga), o.get_by_test_id("group-outcome")

    def resolve_all():
        o.goto(WEB + "/officer/incidents")
        group.get_by_label("What was done for the group").fill("Garbage lifted")
        group.get_by_role("button", name="Resolve all").click()

    o.goto(WEB + "/officer/incidents")
    group.get_by_role("button", name="Confirm group").click()
    resolve_all()
    expect(out).to_contain_text("No complaint was resolved.")
    expect(out).to_contain_text("Resolved: 0 · Skipped: 2 · Failed: 0 · Still open: 2")
    expect(out).to_contain_text("No citizen was told.")
    expect(out).not_to_contain_text("✓")
    track(a, ga)
    expect(a.get_by_text("Is the problem fixed?")).to_have_count(0)
    prove_repair(a, o, api, ga, seed=71, boss=lambda: officer(person, make_officer("proof.district", "D020", "SENIOR")))
    resolve_all()
    expect(out).to_contain_text("Only 1 of 2 complaints were resolved.")
    expect(out).to_contain_text("1 citizen was told about their own complaint.")
    expect(out).to_contain_text(f"{gb} skipped")
    track(b, gb)
    expect(b.get_by_text("Is the problem fixed?")).to_have_count(0)  # not told, because nothing was done
    prove_repair(b, o, api, gb, seed=72, boss=lambda: officer(person, make_officer("proof.district", "D020", "SENIOR")))
    resolve_all()
    expect(out).to_contain_text("Resolved: 1 · Skipped: 1 · Failed: 0 · Still open: 0")  # still visible after the group is finished
    for p, gid in ((a, ga), (b, gb)):
        track(p, gid)
        expect(p.get_by_text("Is the problem fixed?")).to_be_visible()
