"""The bus design: the road follows the server, pictures start a complaint, and the app works on every screen size."""
import re

import pytest
from playwright.sync_api import expect

from conftest import WEB
from proof import prove_repair
from test_scenarios import api, citizen, file, make_officer, officer, track


def resolve(gid):
    g = api("GET", f"/api/grievances/{gid}")[1]
    if not g["assigned_dept"]:
        api("PATCH", f"/api/grievances/{gid}/assign", {"department_id": g["policy"]["department_id"], "actor": "HUMAN_OFFICER"})
    assert api("PATCH", f"/api/grievances/{gid}/status", {"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Lamp changed"})[0] == 200


def test_bus_moves_only_when_the_server_says_so(person):
    c = citizen(person)
    gid = file(c, "The streetlight near the post office in Naigaon is not working")
    track(c, gid)
    here = c.locator("ol li[aria-current=step]")
    expect(here).to_have_text(re.compile("Work started|With the department"))
    expect(c.get_by_text("Is the problem fixed?")).to_have_count(0)
    prove_repair(c, officer(person), api, gid, seed=61, boss=lambda: officer(person, make_officer("proof.district", "D020", "SENIOR")))
    resolve(gid)
    track(c, gid)
    expect(here).to_contain_text("Work done")
    c.get_by_role("button", name="Yes, fixed").click()
    expect(here).to_contain_text("You confirmed")
    assert api("GET", f"/api/grievances/{gid}")[1]["status"] == "CLOSED"


def test_picture_starts_a_complaint_but_never_sends_it(person):
    c = citizen(person)
    c.get_by_role("button", name="Garbage").first.click()
    expect(c.get_by_text("what is wrong with the garbage")).to_be_visible()
    c.get_by_role("button", name="Not collected").click()
    expect(c.get_by_text(re.compile("taluka", re.I)).last).to_be_visible()
    c.fill("#composer", "Loha market")
    c.keyboard.press("Enter")
    c.get_by_role("button", name="2 days").click()
    expect(c.get_by_role("button", name="Yes, send it").last).to_be_visible()
    expect(c.locator("p.font-mono")).to_have_count(0)  # nothing is registered before the citizen says yes


def test_highway_hides_what_protected_cases_are_about(person):
    gid = api("POST", "/api/grievances", {"raw_text": "A man follows a girl near the college in Nanded", "category_id": "C017", "confidence": 0.9, "taluka": "Nanded"})[1]
    gid = gid.get("id") or gid["grievance"]["id"]
    o = officer(person)
    road = o.get_by_role("region", name="Deadline road")
    expect(road).to_be_visible()
    expect(road.get_by_role("button").first).to_be_visible()  # the queue has loaded
    words = road.evaluate("e => e.outerHTML").lower()
    assert "protected" in words or "cases" in words  # near deadlines are shown as one bus with a number
    assert "harass" not in words and "college" not in words and "women" not in words


@pytest.mark.parametrize("size", [(320, 640), (360, 800), (375, 667), (390, 844), (412, 915), (430, 932), (768, 1024), (1024, 768), (1280, 800), (1366, 768), (1440, 900), (1536, 864), (1920, 1080)], ids=lambda s: str(s[0]))
def test_no_sideways_scroll(person, size):
    c = citizen(person)
    c.wait_for_selector("#composer")  # signed in, not still on the form
    c.set_viewport_size({"width": size[0], "height": size[1]})
    for lang in ("mr", "en"):
        c.evaluate("l => localStorage.setItem('pratisaad.lang', l)", lang)
        for path in ("/", "/citizen", "/citizen?open=list"):
            c.goto(WEB + path)
            assert "/login" not in c.url
            c.wait_for_timeout(300)
            assert c.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), (path, lang)
    c.goto(WEB + "/citizen")
    title, bus = c.get_by_role("heading", level=1).bounding_box(), c.locator("main").get_by_role("button", name="Speak your complaint").bounding_box()
    assert title["y"] + title["height"] <= bus["y"] + 4  # the heading never touches the bus


def test_every_control_on_the_phone_home_is_big_enough(person):
    c = citizen(person, mobile=True)
    c.wait_for_selector("#composer")
    small = c.evaluate("""[...document.querySelectorAll('main button, main input')].filter(b => b.offsetParent)
        .map(b => [b.getAttribute('aria-label') || b.innerText || b.id, b.getBoundingClientRect()]).filter(([n, r]) => r.height < 44).map(([n]) => n)""")
    assert small == []


def test_app_installs_opens_offline_and_keeps_no_personal_data(person):
    c = person("en", mobile=True, app=True)
    c.goto(WEB)
    m = c.evaluate("fetch('/manifest.webmanifest').then(r => r.json())")
    assert m["display"] == "standalone" and {"192x192", "512x512"} <= {i["sizes"] for i in m["icons"]}
    for i in m["icons"]:
        assert c.evaluate("u => fetch(u).then(r => r.status)", i["src"]) == 200
    c.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    c.goto(WEB + "/citizen")
    c.wait_for_timeout(1500)
    keys = c.evaluate("caches.keys().then(async k => (await Promise.all(k.map(async n => (await (await caches.open(n)).keys()).map(r => new URL(r.url).pathname)))).flat())")
    assert "/citizen" in keys and not [k for k in keys if k.startswith(("/api", "/officer"))]
    c.context.set_offline(True)
    c.goto(WEB + "/citizen")
    expect(c.locator("body")).to_contain_text("प्रतिसाद")
