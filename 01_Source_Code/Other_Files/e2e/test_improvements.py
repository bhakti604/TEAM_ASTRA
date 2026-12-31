"""Several problems in one message, the district border, and grouping of reports: in a real browser, with several citizens and officers."""
import re

from playwright.sync_api import expect

from conftest import WEB
from proof import photo, scene
from test_judges import everything
from test_live import desk
from test_scenarios import api, citizen, file, make_officer, officer

BIN = "The dustbin near {} bus stand is overflowing"
ROAD = "The road near {} bus stand is covered with trash because the nearby dustbin is overflowing"


def tell(p, text):
    p.fill("#composer", text)
    p.keyboard.press("Enter")


def press(p, name, exact=True):
    p.get_by_role("button", name=name, exact=exact).last.click()


def send(p, n):
    """Answer what is still open, then confirm. `n`: how many complaints are registered afterwards on this page."""
    yes = p.get_by_role("button", name="Yes, send it")
    safe = p.get_by_role("button", name="Ask for private help")  # shown again after each reply in a private conversation
    for _ in range(8):
        expect(safe.or_(yes).or_(p.get_by_role("button", name="2 days")).or_(p.get_by_role("button", name="No", exact=True)).last).to_be_visible()
        if safe.count():
            safe.click()
            continue
        if yes.count():
            break
        press(p, "2 days") if p.get_by_role("button", name="2 days").count() else press(p, "No")
        p.wait_for_timeout(600)
    yes.last.click()
    ids = p.locator("p.font-mono.text-2xl")
    expect(ids).to_have_count(n)
    return ids.last.inner_text().strip()


def test_garbage_and_harassment_never_meet(person):
    o = desk(person, "bin.officer", "D003")
    heard = everything(o)
    c = citizen(person)
    tell(c, "In Naigaon a dustbin is overflowing near the bus stand, and a woman is also being harassed.")
    expect(c.get_by_text("two different concerns in Naigaon")).to_be_visible()
    expect(c.get_by_text("112").first).to_be_visible()  # safety before everything else
    expect(c.get_by_role("button", name=re.compile("quick exit|leave", re.I)).first).to_be_visible()
    for b in ("Continue with the private concern", "Edit details", "Cancel"):
        expect(c.get_by_role("button", name=b, exact=True)).to_be_visible()
    press(c, "Continue with both")
    c.get_by_role("button", name="Ask for private help").click()
    press(c, "No")
    private = send(c, 1)
    c.get_by_test_id("next-complaint").get_by_role("button", name="Continue").click()
    ordinary = send(c, 2)
    assert private != ordinary
    expect(o.locator("tbody tr").filter(has_text=ordinary)).to_be_visible(timeout=10000)
    o.goto(f"{WEB}/officer/grievances/{ordinary}")
    expect(o.get_by_text("dustbin").first).to_be_visible()
    for path in ("/officer/incidents", "/officer/alerts", "/officer/tasks", "/officer"):
        o.goto(WEB + path)
        o.wait_for_load_state("networkidle")
    # the public lists of departments and categories are the same for everybody and name the women's cell; everything else counts
    everything_seen = " ".join(x for x in heard if '"service_scope"' not in x and '"auto_resolution_allowed"' not in x).lower()
    assert ordinary.lower() in everything_seen
    for word in (private.lower(), "harass", "woman", "personal safety"):
        at = everything_seen.find(word)
        assert at < 0, everything_seen[max(0, at - 200):at + 200]
    g = api("GET", f"/api/grievances/{private}")[1]
    assert g["gate"]["decision"] == "HUMAN_REVIEW"


def test_anonymous_report_gives_a_second_code(person):
    p = person()
    p.goto(WEB + "/private")
    press(p, "Start", exact=False)
    first = p.get_by_test_id("private-code").inner_text()
    p.get_by_role("checkbox").check()
    p.locator("section").get_by_role("button").last.click()
    tell(p, "In Loha the garbage bin is full, and a man follows girls")
    press(p, "Continue with both")
    p.get_by_role("button", name="No", exact=True).or_(p.get_by_role("button", name="Ask for private help")).first.click()
    if p.get_by_role("button", name="No", exact=True).count():
        press(p, "No")
    send(p, 1)
    code = p.get_by_test_id("next-code").inner_text()
    assert code and code != first
    p.get_by_test_id("next-complaint").get_by_role("button", name="Continue").click()
    send(p, 2)


def test_only_nanded_district(person):
    c = citizen(person)
    tell(c, "Garbage is not collected in Amravati city.")
    expect(c.get_by_text("Amravati is outside our service area")).to_be_visible()
    expect(c.get_by_text(re.compile("No connection|Cannot reach"))).to_have_count(0)
    press(c, "Find the right service")
    expect(c.get_by_role("link", name=re.compile("Aaple|CPGRAMS|Grievance", re.I)).first).to_have_attribute("href", re.compile(r"^https://.*\.gov\.in"))
    press(c, "Correct location")
    expect(c.get_by_text("Where in Nanded district is the problem?")).to_be_visible()
    tell(c, "Itwara, Nanded")
    assert send(c, 1).startswith("GRV-")
    # a message kept on the phone without a connection is answered once, not repeated for ever
    c.context.set_offline(True)
    press(c, "Go to start", exact=False) if c.get_by_role("button", name="Go to start").count() else None
    tell(c, "The road is damaged in Pune city")
    expect(c.get_by_test_id("outbox").first).to_be_visible()
    c.context.set_offline(False)
    expect(c.get_by_text("Pune is outside our service area")).to_be_visible(timeout=30000)
    expect(c.get_by_test_id("outbox")).to_have_count(0)


def test_outside_message_in_marathi(person):
    c = citizen(person, lang="mr")
    tell(c, "अमरावती शहरात कचरा उचलला जात नाही")
    expect(c.get_by_text("नांदेड जिल्ह्यातील").last).to_be_visible()


def test_two_citizens_one_incident(person):
    boss = officer(person, make_officer("bin.senior", "D003", "SENIOR"))
    boss.goto(WEB + "/officer/incidents")
    boss.evaluate("window.__same = true")
    a, b = citizen(person, "Asha"), citizen(person, "Bharat")
    ga = file(a, BIN.format("Bhokar"))
    a.set_input_files("input[type=file]", photo(scene(11)))
    tell(b, ROAD.format("Bhokar"))
    expect(b.get_by_text("A similar problem has already been reported in this area")).to_be_visible()
    for name in ("Add supporting information", "Submit my report", "This is a different problem", "Edit location"):
        expect(b.get_by_role("button", name=name)).to_be_visible()
    assert ga not in b.content()
    press(b, "Submit my report")
    gb = send(b, 1)
    b.set_input_files("input[type=file]", photo(scene(77)))
    assert ga != gb
    card = boss.locator("section").filter(has_text="Overflowing public dustbin causing garbage accumulation in the surrounding area near Bhokar bus stand.").last
    expect(card).to_be_visible(timeout=10000)
    assert boss.evaluate("window.__same")
    expect(card.get_by_text("Different citizens:")).to_be_visible()
    expect(card.get_by_text("Remove the scattered garbage").first).to_be_visible()
    expect(card.get_by_text("Why grouped:")).to_be_visible()
    expect(card.get_by_text("Photos 1 and 2: different pictures")).to_be_visible(timeout=10000)
    expect(card.get_by_text("No image model is set up")).to_be_visible()
    press(card, "Confirm group")
    card.get_by_label("What was done for the group").fill("Bin emptied")
    resolve = card.get_by_role("button", name="Resolve all")
    expect(resolve).to_be_disabled()  # the scattered garbage is not confirmed yet
    for box in card.get_by_role("checkbox").all():
        box.check()
    expect(resolve).to_be_enabled()


def test_supporting_information_and_following(person):
    a, b = citizen(person, "Asha"), citizen(person, "Bharat")
    ga = file(a, BIN.format("Umri"))
    tell(b, ROAD.format("Umri"))
    press(b, "Add supporting information")
    expect(b.get_by_text("Your information was added")).to_be_visible()
    b.get_by_role("button", name="My complaints").first.click()
    expect(b.get_by_role("region", name="Problems I added information to")).to_be_visible()
    assert ga not in b.content()
    o = officer(person)
    o.goto(f"{WEB}/officer/grievances/{ga}")
    expect(o.get_by_text("Another citizen added:")).to_be_visible()


def test_an_officer_decides_an_unclear_pair(person):
    a, b = citizen(person, "Asha"), citizen(person, "Bharat")
    ga, gb = file(a, "The dustbin near Hadgaon bus stand is overflowing"), file(b, "The dustbin near Hadgaon government hospital is overflowing")
    c = citizen(person, "Chitra")
    tell(c, "The dustbin is overflowing in Hadgaon taluka")
    gc = send(c, 1)
    o = officer(person)
    o.goto(WEB + "/officer/incidents")
    region = o.get_by_role("region", name="Possible groups")
    expect(region.get_by_text(gc).first).to_be_visible()
    assert not region.get_by_text(f"{ga} and {gb}").count() and not region.get_by_text(f"{gb} and {ga}").count()  # two known, different places
    n = region.get_by_role("button", name="Keep separate").count()
    region.get_by_role("button", name="Keep separate").first.click()
    expect(region.get_by_role("button", name="Keep separate")).to_have_count(n - 1)
