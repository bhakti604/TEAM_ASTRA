"""The two concerns of the judges in a real browser: private reporting, and several departments working on one complaint."""
import json
import re
import urllib.request
from datetime import datetime, timedelta

import pytest
from playwright.sync_api import expect

from conftest import API, PASSWORD, WEB
from proof import answer_policy_questions, photo, prove_repair, scene
from test_live import WATCH, desk, live, row
from test_scenarios import _n, api, citizen, file, make_officer, officer, track

NAME, PHONE, MAIL = "Ramesh Patil", "9822012345", "ramesh.patil@example.com"  # invented
BURST = "A water pipeline has burst near the school in {} since 2 days, damaging the road and exposing an electrical cable"


def call(path, token=None, body=None, method=None, **headers):
    req = urllib.request.Request(API + path, method=method or ("POST" if body is not None else "GET"), data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {}), **headers})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def token(user):
    return json.loads(call("/api/auth/officer/login", body={"username": user, "password": PASSWORD})[1])["token"]


def staff(user, dept, level="DUTY", identity=False):
    make_officer(user, dept, level)
    if identity:
        assert api("PATCH", f"/api/officers/{user}", {"can_view_identity": True})[0] == 200
    return user


def everything(page):
    """Every text the browser of this person receives, live messages included."""
    got = []

    def body(r):
        if "/api/" in r.url:
            try:
                got.append(r.text())
            except Exception:  # noqa: BLE001 - pictures, or a page that moved on
                pass

    page.on("requestfinished", lambda q: got.append(q.url))
    page.on("response", body)
    page.on("websocket", lambda ws: ws.on("framereceived", lambda f: got.append(str(f))))
    return got


def clean(text, *more):
    digits = re.sub(r"\D", "", text)
    for x in (NAME, "Ramesh", PHONE[2:], MAIL, *more):
        assert x.lower() not in text.lower(), f"{x!r} is visible"
    assert PHONE not in digits


def burst(p, place):
    """The assistant first asks about danger, because a cable is exposed."""
    p.fill("#composer", BURST.format(place))
    p.keyboard.press("Enter")
    p.get_by_role("button", name="No", exact=True).click()
    p.get_by_role("button", name="Yes, send it").last.click()
    gid = p.locator("p.font-mono.text-2xl").last
    expect(gid).to_be_visible()
    return gid.inner_text().strip()


def send_all(p, first, *answers):
    p.fill("#composer", first)
    p.keyboard.press("Enter")
    p.get_by_role("button", name="Ask for private help").click()
    for a in answers:
        if p.get_by_role("button", name="Yes, send it").count():
            break
        p.fill("#composer", a)
        p.keyboard.press("Enter")
        p.wait_for_timeout(1500)
    p.get_by_role("button", name="Yes, send it").last.click()
    gid = p.locator("p.font-mono.text-2xl").last
    expect(gid).to_be_visible()
    return gid.inner_text().strip()


def test_1_anonymous_women_safety(person):
    p = person()
    signed_out = everything(p)
    p.goto(WEB)
    p.get_by_role("link", name="Report without giving your name").click()
    expect(p.get_by_text("What we cannot hide")).to_be_visible()  # no promise of absolute anonymity
    p.get_by_role("button", name="Start an anonymous complaint").click()
    code = p.get_by_test_id("private-code").inner_text().strip()
    assert len(code.replace("-", "")) == 30
    expect(p.get_by_text("If you lose it, we cannot give it back")).to_be_visible()
    expect(p.get_by_role("button", name="Continue")).to_be_disabled()
    p.get_by_label("I have written the code down").check()
    p.get_by_role("button", name="Continue").click()
    expect(p.get_by_label("Speak")).to_have_count(0)  # no sound leaves the phone
    gid = send_all(p, "A man follows me every evening outside the college in Nanded and threatens me", "Since two weeks")
    expect(p.get_by_text("The complaint number alone is not enough")).to_be_visible()
    # nothing about it stays on the phone, in the address or in the cookies
    kept = p.evaluate("JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage), document.cookie, location.href])")
    assert code not in kept and gid not in kept and "follows" not in kept
    assert all(code not in u for u in signed_out if u.startswith("http"))
    # the number alone opens nothing
    assert call(f"/api/grievances/{gid}/track")[0] == 401
    assert call(f"/api/grievances/{gid}/track", **{"X-Private-Code": "ABCDE-" * 5 + "ABCDE"})[0] == 401

    # an ordinary department sees nothing of it; the specialists for women's safety do
    water = officer(person, staff("j.water", "D002"))
    water.goto(f"{WEB}/officer/grievances/{gid}")
    expect(water.locator("main")).not_to_contain_text("follows me")
    assert call(f"/api/grievances/{gid}", token("j.water"))[0] in (403, 404)
    women = officer(person, staff("j.women", "D017", "SENIOR", identity=True))
    women.goto(f"{WEB}/officer/grievances/{gid}")
    expect(women.get_by_text("anonymous complaint")).to_be_visible()
    expect(women.get_by_text(re.compile("HUMAN_REVIEW · R1"))).to_be_visible()
    expect(women.get_by_text("No name, number or account is stored")).to_be_visible()
    expect(women.get_by_role("button", name="Open the identity…")).to_have_count(0)
    # even with the permission there is nobody to open
    opened = json.loads(call(f"/api/grievances/{gid}/identity", token("j.women"), {"purpose": "INVESTIGATION", "reason": "Checking that nothing is stored"})[1])
    assert opened["name"] is opened["phone"] is opened["contact"] is None and opened["words"] == []

    # two-way mailbox, live on both sides
    p.get_by_role("button", name="View journey").click()
    box = p.get_by_test_id("mailbox")
    women.get_by_label("Reply text").fill("Are you safe now? You can write to us here.")
    women.get_by_role("button", name="Send to citizen").click()
    expect(box).to_contain_text("Are you safe now?", timeout=8000)
    box.get_by_label("Write a message").fill("Yes, he wears a red cap")
    box.get_by_role("button", name="Send message").click()
    expect(women.get_by_test_id("officer-mailbox")).to_contain_text("red cap", timeout=8000)
    p.locator("input[type=file]").last.set_input_files(photo(scene(5), datetime.utcnow(), (19.15, 77.3)))  # more evidence, with a position inside
    expect(p.get_by_alt_text("Photo of the problem")).to_be_visible()

    # leave at once, then come back with the code only
    p.get_by_test_id("quick-exit").click()
    p.wait_for_url(re.compile("google"), wait_until="commit")
    p.goto(WEB + "/private")
    p.get_by_label("Your private code").fill("ABCDE-" * 5 + "ABCDE")
    p.get_by_role("button", name="Open my complaint").click()
    expect(p.get_by_text("This code was not found")).to_be_visible()
    p.get_by_label("Your private code").fill(code.lower())
    p.get_by_role("button", name="Open my complaint").click()
    expect(p.get_by_text(gid).first).to_be_visible()
    expect(p.get_by_test_id("mailbox")).to_contain_text("red cap")

    # finished, not true, opened again: still without a name
    assert api("PATCH", f"/api/grievances/{gid}/assign", {"actor": "HUMAN_OFFICER", "department_id": "D017"})[0] == 200
    s, body = api("PATCH", f"/api/grievances/{gid}/status", {"actor": "HUMAN_OFFICER", "status": "RESOLVED", "note": "Patrol started", "resolution_text": "Patrol started"})
    if s == 200:
        p.get_by_role("button", name="No, not fixed").click()
        form = p.locator("form").filter(has=p.get_by_role("button", name="Send and reopen"))
        form.locator("textarea").fill("He was there again yesterday evening")
        p.get_by_role("button", name="Send and reopen").click()
        expect(women.locator("main")).to_contain_text("REOPENED", timeout=8000)
    else:
        assert "photo" in str(body), body  # the active policy asks for proof first


def test_2_confidential_identity(person):
    boss, plain = staff("j.women.senior", "D017", "SENIOR", identity=True), staff("j.women.duty", "D017")
    c = citizen(person, NAME)
    c.get_by_role("button", name="Confidential").click()
    expect(c.get_by_text("Your identity is kept apart and encrypted")).to_be_visible()
    gid = send_all(c, f"My name is {NAME}. My manager in the office at Nanded harasses me at work every day. Call me on {PHONE} or {MAIL}", "Since one month", "In Nanded town")
    assert PHONE not in c.evaluate("JSON.stringify(Object.entries(localStorage).filter(([k]) => !k.includes('session')))")

    d = officer(person, plain)
    got = everything(d)
    d.goto(f"{WEB}/officer/grievances/{gid}")
    expect(d.get_by_text("confidential complaint")).to_be_visible()
    expect(d.locator("main")).to_contain_text("harasses me")  # the complaint itself can be worked on
    expect(d.get_by_text("does not have the permission")).to_be_visible()
    clean(d.locator("body").inner_text())
    clean("\n".join(got))
    s, _ = call(f"/api/grievances/{gid}/identity", token(plain), {"purpose": "INVESTIGATION", "reason": "I am just curious"})
    assert s == 403
    # an administrator does not get it automatically either
    assert call(f"/api/grievances/{gid}/identity", token("e2e-admin"), {"purpose": "INVESTIGATION", "reason": "Administrator looks around"})[0] == 403

    b = officer(person, boss)
    b.goto(f"{WEB}/officer/grievances/{gid}")
    b.get_by_role("button", name="Open the identity…").click()
    b.get_by_label("Purpose").select_option("CONTACT_FOR_SAFETY")
    b.get_by_label("Reason to open the identity").fill("She must be told about the protection offer")
    b.get_by_role("button", name="Open and record").click()
    expect(b.get_by_test_id("identity")).to_contain_text(NAME)
    expect(b.get_by_label("Openings")).to_contain_text("protection offer")
    b.get_by_role("button", name="Hide again").click()
    expect(b.get_by_test_id("identity")).to_have_count(0)
    audit = api("GET", f"/api/audit-logs?record_id={gid}")[1]
    opened = [a for a in audit if a["tool_called"] == "open_identity"] if audit and "tool_called" in audit[0] else [a for a in audit if "Opened the protected" in json.dumps(a)]
    assert len(opened) == 1 and opened[0]["agent"] == boss
    clean(json.dumps(audit))
    track(c, gid)
    expect(c.get_by_text("Your identity was opened")).to_be_visible()  # the citizen is told


def test_3_departments_are_isolated(person):
    cases = {}
    for dept, text in (("D002", "There is no water supply in our lane near the temple in Hadgaon since four days"), ("D003", "Garbage has not been collected near the old gate in Himayatnagar for nine days"),
                       ("D005", "The streetlight near the post office in Dharmabad has not worked for ten days")):
        cases[dept] = file(citizen(person), text)
    users = {"D002": staff("j.water", "D002"), "D003": staff("j.waste", "D003"), "D005": staff("j.power", "D005")}
    for dept, user in users.items():
        o = officer(person, user)
        expect(row(o, cases[dept])).to_have_count(1)
        for other, gid in cases.items():
            if other == dept:
                continue
            expect(row(o, gid)).to_have_count(0)
            tok = token(user)
            for path in (f"/api/grievances/{gid}", f"/api/grievances/{gid}/why", f"/api/grievances/{gid}/tasks", f"/api/grievances/{gid}/photos", f"/api/grievances/{gid}/mailbox", f"/api/grievances/{gid}/notifications"):
                assert call(path, tok)[0] in (403, 404), path
            assert gid not in call("/api/grievances?limit=200", tok)[1] + call("/api/work-orders", tok)[1] + call("/api/tasks", tok)[1] + call("/api/alerts", tok)[1]
        o.goto(f"{WEB}/officer/grievances/{cases['D003' if dept != 'D003' else 'D002']}")  # by the address
        expect(o.get_by_role("alert").or_(o.get_by_text(re.compile("department|not found", re.I))).first).to_be_visible()
        expect(o.get_by_text("In the citizen's words")).to_have_count(0)
        o.goto(WEB + "/officer/desk")
        expect(o.get_by_text("This page is for supervisors")).to_be_visible()
        assert call("/api/desk", token(user))[0] == 403


def test_4_three_departments_one_complaint(person):
    c = citizen(person)
    for key, dept in (("water", "D002"), ("power", "D005"), ("road", "D001")):
        staff(f"j.{key}", dept)
    gid = burst(c, "Kinwat")
    given = {t["department_id"]: t["assigned_officer"] for t in api("GET", f"/api/grievances/{gid}/tasks")[1]["tasks"]}  # the officer with the least work gets it
    track(c, gid)
    parts = c.get_by_test_id("departments")
    expect(parts.locator("li")).to_have_count(3)
    expect(parts).to_contain_text("must first declare the place safe")
    answer = api("GET", f"/api/grievances/{gid}")[1]["questions"]
    if answer:
        answer_policy_questions(c, api, gid)

    pages = {}
    for key, dept in (("water", "D002"), ("power", "D005"), ("road", "D001")):
        o = officer(person, given[dept] or f"j.{key}")
        o.goto(WEB + "/officer/tasks")
        live(o)
        o.evaluate(WATCH)
        pages[key] = o.locator("[data-testid^=task-]").filter(has_text=gid)
        expect(pages[key]).to_have_count(1)  # only its own task
        assert "burst" not in o.locator("body").inner_text().lower()  # the citizen's words stay with the leading department
    water, power, road = pages["water"], pages["power"], pages["road"]
    expect(road).to_contain_text("BLOCKED")
    expect(road.get_by_role("button", name="Start")).to_have_count(0)
    expect(power).to_contain_text("safety first")

    water.get_by_role("button", name="Start").click()
    expect(parts.locator("li[data-state=IN_PROGRESS]")).to_have_count(1, timeout=8000)  # the citizen sees it by itself
    water.get_by_placeholder("What was done").fill("New pipe section fitted")
    water.get_by_role("button", name="Complete").click()
    expect(water).to_have_count(0)
    expect(parts.locator("li[data-state=DONE]")).to_have_count(1, timeout=8000)
    expect(road).to_contain_text("BLOCKED")  # still no safety clearance
    power.get_by_role("button", name="Start").click()
    power.get_by_placeholder("What was done").fill("Cable switched off and covered")
    expect(power.get_by_role("button", name="Complete")).to_be_disabled()
    power.get_by_label("I checked it on site").check()
    s, r = api("PATCH", f"/api/grievances/{gid}/status", {"actor": "HUMAN_OFFICER", "status": "RESOLVED", "note": "Done", "resolution_text": "Done"})
    assert s == 409, r  # two departments are not finished
    power.get_by_role("button", name="Complete").click()
    expect(road).to_contain_text("READY to start", timeout=8000)  # the road officer did not touch the page
    assert road.page.evaluate("window.__same")
    road.get_by_role("button", name="Start").click()
    road.get_by_placeholder("What was done").fill("Road surface repaired")
    road.get_by_role("button", name="Complete").click()
    expect(parts.locator("li[data-state=DONE]")).to_have_count(3, timeout=8000)

    s, r = api("PATCH", f"/api/grievances/{gid}/status", {"actor": "HUMAN_OFFICER", "status": "RESOLVED", "note": "Done", "resolution_text": "Done"})
    assert s == 409 and "check" in str(r).lower(), r  # the safety work still needs a second person
    boss = officer(person, staff("j.power.sup", "D005", "SUPERVISOR"))
    boss.goto(WEB + "/officer/desk")
    work = boss.locator("li").filter(has_text=gid).first
    expect(work).to_be_visible()
    work.get_by_role("link", name=gid).click()
    task = boss.locator("[data-testid^=task-]").filter(has_text="electrical cable")
    task.get_by_placeholder("What did you check?").fill("Measured: no voltage on the cable")
    task.get_by_role("button", name="Work is right").click()
    expect(task).to_contain_text("checked")
    expect(parts).to_contain_text("checked", timeout=8000)
    coordinator = officer(person)
    prove_repair(c, coordinator, api, gid, seed=91, boss=lambda: officer(person, make_officer("proof.district", "D020", "SENIOR")))
    s, r = api("PATCH", f"/api/grievances/{gid}/status", {"actor": "HUMAN_OFFICER", "status": "RESOLVED", "note": "All three departments finished", "resolution_text": "Pipe, cable and road repaired"})
    assert s == 200, r
    expect(c.get_by_role("heading", name="Is the problem fixed?")).to_be_visible(timeout=8000)


def test_5_missed_deadline_and_circular_handoff(person):
    gid = burst(citizen(person), "Mahur")
    for u in (("j.water", "D002"), ("j.water.sup", "D002", "SUPERVISOR"), ("j.water.senior", "D002", "SENIOR")):
        staff(*u)
    tasks = {t["department_id"]: t for t in api("GET", f"/api/grievances/{gid}/tasks")[1]["tasks"]}
    boss = officer(person, "j.water.sup")
    boss.goto(WEB + "/officer/desk")
    live(boss)
    water = tasks["D002"]
    late = datetime.fromisoformat(water["due_at"].rstrip("Z")) + timedelta(hours=1)
    run = lambda at: api("POST", f"/api/sla/run?grievance_id={gid}&as_of={at.strftime('%Y-%m-%dT%H:%M:%S')}")  # noqa: E731
    assert run(late)[0] == 200
    level = lambda: next(t for t in api("GET", f"/api/grievances/{gid}/tasks")[1]["tasks"] if t["id"] == water["id"])  # noqa: E731
    assert level()["escalation_level"] == 1
    assert run(late)[0] == 200 and level()["escalation_level"] == 1  # the same trigger counts once
    assert run(late + timedelta(hours=26))[0] == 200 and level()["escalation_level"] == 2
    boss.goto(f"{WEB}/officer/grievances/{gid}")
    card = boss.locator(f"[data-testid=task-{water['id']}]")
    expect(card).to_contain_text("raised to the senior officer")
    card.get_by_text(re.compile(r"History \(")).click()
    expect(card).to_contain_text("escalated")

    # road -> waste -> road without any work: stopped, and only a senior person decides
    road = tasks["D001"]["id"]
    for to in ("D003", "D001"):
        s, r = api("POST", f"/api/tasks/{road}/transfer", {"department_id": to, "reason": "Not our work"})
    coordinator = officer(person, staff("j.coordinator", "D020", "SENIOR"))
    coordinator.goto(WEB + "/officer/desk")
    circles = coordinator.locator("section", has_text="Hand-offs that go in circles")
    expect(circles).to_contain_text(gid)
    expect(coordinator.get_by_text("Complaints with several departments")).to_be_visible()


def test_6_nothing_leaks(person):
    """A protected complaint with a name, a number, an address and an account number in it, seen from every side of the officer application."""
    c = citizen(person, NAME)
    secret = "Shantiniketan Colony"
    gid = send_all(c, f"I am {NAME}, house no 14, {secret}. The clerk in the tahsil office in Nanded asked me for a bribe of 5000 rupees. My phone is {PHONE}, bank account 30211456789", "Since last week", "In Nanded town")
    hidden = ("30211456789", "house no 14")
    users = [staff("j.water", "D002"), staff("j.coordinator", "D020", "SENIOR"), "e2e-admin"]
    paths = [f"/api/grievances/{gid}{x}" for x in ("", "/why", "/tasks", "/notifications", "/timeline", "/evidence", "/evidence/history", "/photos", "/identity/log", "/mailbox")] + [
        "/api/grievances?limit=200", "/api/grievances?q=Ramesh", "/api/map/hotspots", "/api/officer/summary", "/api/alerts", "/api/incidents", "/api/work-orders", "/api/tasks", "/api/desk", f"/api/audit-logs?record_id={gid}",
        "/api/audit-logs", "/api/ledger", "/api/events/recent", "/api/recurring", "/api/security/events", "/api/history/search?q=bribe", "/api/learning", "/api/insights"]
    seen = 0
    for u in users:
        tok = token(u)
        for path in paths:
            s, text = call(path, tok)
            assert s < 500, path
            seen += s == 200
            clean(text, *hidden)
    assert seen > 25
    assert call(f"/api/grievances/{gid}", token("j.water"))[0] in (403, 404)

    admin = officer(person)
    got = everything(admin)
    for page in ("", "/incidents", "/alerts", "/map", "/recurring", "/desk", "/ledger", "/security", "/work-orders", f"/grievances/{gid}"):
        admin.goto(f"{WEB}/officer{page}")
        live(admin)
        clean(admin.locator("body").inner_text(), *hidden)
    expect(admin.get_by_text(re.compile("bribe")).first).to_be_visible()
    # a message with personal details arrives masked, live
    track(c, gid)
    box = c.get_by_test_id("mailbox")
    box.get_by_label("Write a message").fill(f"Please call {NAME} on {PHONE}")
    box.get_by_role("button", name="Send message").click()
    expect(admin.get_by_test_id("officer-mailbox")).to_contain_text("Please call", timeout=8000)
    admin.get_by_role("button", name="Draft with AI").click()
    expect(admin.get_by_label("Reply text")).not_to_have_value("")
    clean(admin.get_by_label("Reply text").input_value(), *hidden)
    clean("\n".join(got), *hidden)
    # the public notice of known problems and the other citizens' lists do not mention it
    clean(call("/api/events/recent")[1], *hidden)


@pytest.mark.parametrize("lang,words,button", [("mr", "मला रोज एक माणूस नांदेड मध्ये कॉलेजबाहेर त्रास देतो आणि धमकी देतो", "निनावी करा")])
def test_7_from_an_account_to_anonymous(person, lang, words, button):
    """A sensitive sentence in an ordinary conversation: protected at once, and one press removes the account."""
    c = citizen(person, NAME, lang=lang, mobile=True)
    c.fill("#composer", words)
    assert "धमकी" not in c.evaluate("JSON.stringify(Object.entries(localStorage))")  # not even while it is typed
    c.keyboard.press("Enter")
    expect(c.get_by_text("ही तक्रार आता गोपनीय आहे").first).to_be_visible()
    c.get_by_role("button", name=button).click()
    c.wait_for_url("**/private")
    expect(c.get_by_test_id("private-code")).to_be_visible()
    assert c.evaluate("document.documentElement.scrollWidth <= innerWidth")
    c.get_by_role("checkbox").check()
    c.get_by_role("button", name="पुढे जा").click()
    c.get_by_role("button", name="गोपनीय मदत मागा").click()
    for a in ("दोन आठवड्यांपासून",):
        if not c.get_by_role("button", name="होय, पाठवा").count():
            c.fill("#composer", a)
            c.keyboard.press("Enter")
    c.get_by_role("button", name="होय, पाठवा").last.click()
    gid = c.locator("p.font-mono.text-2xl").last.inner_text().strip()
    g = api("GET", f"/api/grievances/{gid}")[1]
    assert g["privacy"] == "ANONYMOUS"
    c.goto(WEB + "/citizen")  # the account is still signed in and knows nothing about it
    c.get_by_role("button", name=re.compile("माझ्या तक्रारी|तक्रार कुठे")).first.click()
    c.wait_for_timeout(1000)
    expect(c.locator("body")).not_to_contain_text(gid)
