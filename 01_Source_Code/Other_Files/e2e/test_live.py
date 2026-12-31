"""Citizen and officer dashboards open at the same time: everything arrives without reloading the page. Latency is measured in the browser."""
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest
from playwright.sync_api import expect

from conftest import API, WEB
from proof import answer_policy_questions, prove_repair
from test_scenarios import _n, api, citizen, file, make_officer, officer, track

# remembers when each complaint number first appeared on the page, and that the page was never reloaded
WATCH = """() => { window.__same = true; window.__seen = {};
  const look = () => (document.body.innerText.match(/GRV-\\d{4}-\\d{5}/g) || []).forEach((i) => { window.__seen[i] ??= Date.now(); });
  look(); new MutationObserver(look).observe(document.body, { subtree: true, childList: true, characterData: true }); }"""
NO_SOCKET = "window.WebSocket = class { constructor() { setTimeout(() => this.onclose && this.onclose(), 20); } close() {} send() {} };"


def live(p, state="live", timeout=15000):
    expect(p.get_by_test_id("live-status").first).to_have_attribute("data-status", state, timeout=timeout)


def desk(person, user=None, dept=None, **kw):
    o = officer(person, make_officer(user, dept)) if user else officer(person)
    live(o)
    expect(o.get_by_text("Loading the queue")).to_have_count(0)
    o.evaluate(WATCH)
    return o


def appears(o, gid, since, timeout=5000):
    """Seconds between `since` and the moment the number was on the officer's page."""
    o.wait_for_function("id => window.__seen[id]", arg=gid, timeout=timeout)
    assert o.evaluate("window.__same"), "the page was reloaded"
    return (o.evaluate("id => window.__seen[id]", gid) - since) / 1000


def report(what, *seconds):
    print(f"\nLATENCY {what}: " + ", ".join(f"{s:.2f}s" for s in seconds))


def row(o, gid):
    return o.locator("tbody tr").filter(has_text=gid)


class Phone:
    """A citizen who files through the same API as the app, for many complaints at one moment."""

    def __init__(self):
        n = f"97222{next(_n):05d}"
        self.token = self.call("/api/auth/register", {"name": "Many Test", "phone": n, "password": "citizen-pass"})["token"]

    def call(self, path, body):
        h = {"Content-Type": "application/json", **({"Authorization": f"Bearer {self.token}"} if hasattr(self, "token") else {})}
        with urllib.request.urlopen(urllib.request.Request(API + path, json.dumps(body).encode(), h), timeout=60) as r:
            return json.loads(r.read())

    def ready(self, text):
        self.d = self.call("/api/intake/draft", {"text": text, "language_hint": "en"})
        assert self.d["ready_to_submit"], self.d
        return self

    def submit(self):
        at = time.time() * 1000  # latency counts from the moment the request leaves, the work of the AI agents included
        g = self.call("/api/intake/submit", {"draft_id": self.d["draft_id"], "draft": self.d["draft"], "channel": "web"})["grievance"]
        return g["id"], at


def sent(text):
    return Phone().ready(text).submit()


def test_a_citizens_complaint_appears_at_once_on_the_right_desks(person):
    clean, light, admin = desk(person, "live.clean", "D003"), desk(person, "live.light", "D005"), desk(person)
    expect(clean.get_by_test_id("scope")).to_contain_text("Sanitation Department (D003), all talukas")
    expect(clean.get_by_test_id("scope")).to_contain_text("Complaints of other departments are not listed here")
    expect(admin.get_by_test_id("scope")).to_contain_text("All departments in Nanded district")
    view = clean.get_by_role("button", name=re.compile("^New complaints"))
    before = int(view.inner_text().split()[-1])
    c = citizen(person)
    c.evaluate("document.addEventListener('click', () => { window.__click = Date.now(); }, true)")
    gid = file(c, "Garbage has not been collected near the bus stand in Naigaon for five days")
    click = c.evaluate("window.__click")
    report("citizen presses send -> sanitation desk, administrator", appears(clean, gid, click), appears(admin, gid, click))
    expect(clean.get_by_test_id("new-complaint")).to_contain_text(gid)
    expect(row(clean, gid)).to_have_count(1)
    expect(row(clean, gid)).to_contain_text("New")
    expect(row(clean, gid)).to_contain_text("Registered")
    expect(row(clean, gid).locator("time")).to_have_text(re.compile(r"\d{1,2} \w+ \d{4}, \d{1,2}:\d\d"))
    expect(view).to_have_text(f"New complaints {before + 1}")
    clean.wait_for_timeout(3000)
    expect(row(clean, gid)).to_have_count(1)
    assert gid not in light.evaluate("Object.keys(window.__seen)")  # nothing about another department's complaint


def test_many_complaints_at_the_same_moment(person):
    clean, light, admin = desk(person, "live.clean", "D003"), desk(person, "live.light", "D005"), desk(person)
    places = ["Biloli", "Degloor", "Kandhar", "Umri"]
    texts = [f"Garbage has not been collected near the market in {p} for four days" for p in places] + \
            [f"The streetlight near the school in {p} has not worked for ten days" for p in places]
    phones = [Phone().ready(t) for t in texts]
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(Phone.submit, phones))
    assert len({g for g, _ in out}) == 8
    slow = [appears(admin, g, at, 15000) for g, at in out]
    for g, at in out:
        dept = api("GET", f"/api/grievances/{g}")[1]["policy_dept"]
        for o, d in ((clean, "D003"), (light, "D005")):
            if dept == d:
                slow.append(appears(o, g, at, 15000))
            else:
                assert g not in o.evaluate("Object.keys(window.__seen)")
    report("8 complaints at once, fastest and slowest", min(slow), max(slow))
    admin.get_by_role("combobox", name=re.compile("^Sort")).select_option("newest")
    newest = sorted((g for g, _ in out), reverse=True)
    for i, g in enumerate(newest):
        expect(admin.locator("tbody tr").nth(i)).to_contain_text(g)
        expect(row(admin, g)).to_have_count(1)
    shown = admin.locator("tbody tr").evaluate_all("r => r.map((x) => x.innerText.match(/GRV-\\d{4}-\\d{5}/)[0])")
    assert len(shown) == len(set(shown)) and shown[:8] == newest


def test_an_officer_who_is_writing_is_not_disturbed(person):
    clean = desk(person, "live.clean", "D003")
    box = clean.get_by_label("Reply to the citizen")
    if not box.count():
        gid, at = sent("Garbage has not been collected near the temple in Loha for two days")
        appears(clean, gid, at)
    panel = clean.get_by_role("article").get_attribute("aria-label")
    box.fill("The team will come")
    # more urgent than everything else: it goes to the top of the list
    gid, at = sent("Garbage and medical waste dumped near the hospital in Hadgaon, very dangerous for children, everyone in the village is affected")
    api("PATCH", f"/api/grievances/{gid}/assign", {"actor": "HUMAN_OFFICER", "department_id": "D003"})
    appears(clean, gid, at)
    clean.keyboard.type(" tomorrow")
    expect(box).to_have_value("The team will come tomorrow")
    expect(box).to_be_focused()
    assert clean.get_by_role("article").get_attribute("aria-label") == panel
    # even when the open case itself leaves the list
    mine = panel.split()[-1]
    code, body = api("PATCH", f"/api/grievances/{mine}/assign", {"actor": "HUMAN_OFFICER", "department_id": "D005"})
    assert code == 200, body
    expect(clean.get_by_text("This complaint has left your list")).to_be_visible(timeout=5000)
    expect(row(clean, mine)).to_have_count(0)
    expect(box).to_have_value("The team will come tomorrow")


def test_groups_appear_and_grow(person):
    o = desk(person)
    o.goto(WEB + "/officer/incidents")
    live(o)
    o.evaluate(WATCH)
    first, _ = sent("Garbage has not been collected near the bus stand in Dharmabad town for a week")
    second, at = sent("Garbage is not collected near the bus stand, Dharmabad town, for many days")
    t2 = appears(o, second, at)
    group = o.locator("section").filter(has_text=first)
    expect(group).to_contain_text("2 complaints")
    expect(group).to_contain_text(second)
    expect(group).to_contain_text(re.compile(r"priority \d+"))
    third, at = sent("Garbage has not been collected for a week near the bus stand in Dharmabad town")
    report("second and third report shown in the group", t2, appears(o, third, at))
    expect(group).to_contain_text("3 complaints")
    for g in (first, second, third):
        expect(group.get_by_role("link", name=g)).to_have_count(1)


def test_status_dispute_and_escalation_on_both_sides(person):
    c = citizen(person)
    gid = file(c, "The streetlight near the post office in Mudkhed has not worked for ten days")
    track(c, gid)
    answer_policy_questions(c, api, gid)
    live(c)
    c.evaluate(WATCH)
    code, body = api("PATCH", f"/api/grievances/{gid}/assign", {"actor": "HUMAN_OFFICER", "department_id": "D005"})
    assert code == 200, body
    o = desk(person, "live.light", "D005")
    alerts = desk(person)
    alerts.goto(WEB + "/officer/alerts")
    live(alerts)
    alerts.evaluate(WATCH)
    o.goto(f"{WEB}/officer/grievances/{gid}")
    prove_repair(c, o, api, gid, 61, boss=lambda: officer(person, make_officer("live.light.sup", "D005", "SUPERVISOR")))
    o.goto(WEB + "/officer")
    live(o)
    o.evaluate(WATCH)

    at = time.time() * 1000
    code, body = api("PATCH", f"/api/grievances/{gid}/status", {"actor": "HUMAN_OFFICER", "status": "RESOLVED", "note": "Lamp replaced", "resolution_text": "Lamp replaced"})
    assert code == 200, body
    expect(c.get_by_role("heading", name="Is the problem fixed?")).to_be_visible(timeout=5000)
    done = (time.time() * 1000 - at) / 1000
    expect(row(o, gid)).to_have_count(0, timeout=5000)

    c.get_by_role("button", name="No, not fixed").click()
    c.locator("form").filter(has=c.get_by_role("button", name="Send and reopen")).locator("textarea").fill("It is still dark every night")
    at = time.time() * 1000
    c.get_by_role("button", name="Send and reopen").click()
    expect(row(o, gid)).to_have_count(1, timeout=5000)
    again = (time.time() * 1000 - at) / 1000
    appears(alerts, gid, at)
    assert o.evaluate("window.__same") and c.evaluate("window.__same")

    level = api("GET", f"/api/grievances/{gid}")[1]["escalation"]
    at = time.time() * 1000
    code, body = api("POST", f"/api/sla/run?grievance_id={gid}&as_of={level['deadline'][:10]}T23:59:59")
    assert code == 200, body
    now = api("GET", f"/api/grievances/{gid}")[1]["escalation"]
    if now["level"] > level["level"]:
        expect(alerts.locator("li").filter(has_text=gid).filter(has_text="Deadline or dispute: next level").first).to_be_visible(timeout=5000)
    else:
        assert now["needs_intervention"]
        expect(alerts.locator("li").filter(has_text=gid).filter(has_text="Needs a person now").first).to_be_visible(timeout=5000)
    report("resolved -> citizen, disputed -> officer queue, escalation -> alerts", done, again, (time.time() * 1000 - at) / 1000)


def test_tasks_arrive(person):
    o = desk(person, "live.light", "D005")
    o.goto(WEB + "/officer/tasks")
    live(o)
    o.evaluate(WATCH)
    gid, _ = sent("Garbage has not been collected near the old fort in Kandhar for nine days")
    at = time.time() * 1000
    code, body = api("POST", f"/api/grievances/{gid}/tasks", {"tasks": [{"title": "Repair the lamp above the bins", "department_id": "D005"}]})
    assert code < 300, body
    report("department task", appears(o, gid, at))


def test_the_backend_restarts(person, servers):
    o = desk(person)
    servers.stop()
    live(o, "disconnected", 12000)
    expect(o.get_by_test_id("live-status")).to_contain_text("Disconnected")
    servers.start()
    at = time.time()
    live(o)
    report("connected again after the restart", time.time() - at)
    expect(o.get_by_role("alert").filter(has_text="Cannot reach")).to_have_count(0)
    gid, at = sent("Garbage has not been collected near the river in Umri for three days")
    report("new complaint after the restart", appears(o, gid, at))
    o.get_by_role("combobox", name=re.compile("^Sort")).select_option("newest")
    expect(row(o, gid)).to_have_count(1)


def test_the_network_goes_and_comes_back(person):
    o = desk(person)
    o.context.set_offline(True)
    live(o, "disconnected", 3000)
    gid, _ = sent("Garbage has not been collected near the lake in Biloli for three days")
    o.wait_for_timeout(1500)
    assert gid not in o.evaluate("Object.keys(window.__seen)")
    at = time.time() * 1000
    o.context.set_offline(False)
    report("missed complaint after the network came back", appears(o, gid, at))
    live(o)
    expect(o.get_by_test_id("new-complaint")).to_contain_text(gid)


def test_polling_when_live_connections_are_blocked(person):
    make_officer("live.clean", "D003")
    o = person(init=NO_SOCKET)
    o.goto(WEB + "/officer/login")
    from conftest import PASSWORD
    o.fill("#u", "live.clean")
    o.fill("#p", PASSWORD)
    o.get_by_role("button", name="Sign in").click()
    live(o, "reconnecting")
    expect(o.get_by_test_id("live-status")).to_contain_text("checking every 4 seconds")
    expect(o.get_by_text("Loading the queue")).to_have_count(0)
    o.wait_for_timeout(1000)
    o.evaluate(WATCH)
    gid, at = sent("Garbage has not been collected near the school in Himayatnagar for three days")
    report("polling only", appears(o, gid, at, 6000))
    expect(o.get_by_test_id("new-complaint")).to_contain_text(gid)


@pytest.mark.parametrize("lang,word", [("mr", "थेट"), ("hi", "लाइव")])
def test_the_citizen_sees_the_live_state_in_their_language(person, lang, word):
    c = citizen(person, lang=lang)
    c.get_by_role("button", name=re.compile("माझ्या तक्रारी|मेरी शिकायतें")).first.click()
    live(c)
    expect(c.get_by_test_id("live-status")).to_contain_text(word)
