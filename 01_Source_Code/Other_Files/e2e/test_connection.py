"""When something fails, the citizen is told what failed, and nothing is lost, repeated or registered by itself."""
import json
import re

import pytest
from playwright.sync_api import expect

from conftest import PORT
from test_conversation import SEND, no_ticket, says, write
from test_extensions import count
from test_scenarios import citizen

DRAFT = "**/api/intake/draft"
NO_NET = re.compile("No connection|not connected to the internet")
CORS = {"Access-Control-Allow-Origin": "*"}


def queue(p):
    return p.evaluate("Object.keys(localStorage).filter(k => /outbox\\.[^.]*$/.test(k)).flatMap(k => JSON.parse(localStorage[k]))")


def test_garbage_picture_conversation(person):
    p = citizen(person)
    p.get_by_role("button", name="Garbage", exact=True).first.click()
    says(p, "what is wrong with the garbage")
    p.get_by_role("button", name="Garbage", exact=True).first.click()  # tapped again: more help, same complaint
    says(p, "Yes, this is about the garbage")
    write(p, "Garbage is not being collected.")
    says(p, "Where is this happening")
    write(p, "Itwara, Nanded.")
    says(p, "How long has this been going on")
    no_ticket(p)
    write(p, "Three days.")
    expect(p.get_by_text("The garbage is not being collected in Itwara, Nanded. Duration: Three days.")).to_be_visible()
    p.get_by_role("button", name=SEND).click()
    expect(p.locator("p.font-mono.text-2xl").last).to_be_visible()


@pytest.mark.parametrize("name,answer,text", [
    ("crash", dict(status=500, headers=CORS, json={"detail": {"code": "server_error"}}), "Something went wrong on our side"),
    ("other version", dict(status=200, headers=CORS, json={"draft_id": "D1", "draft": {}, "follow_up_question": "x"}), "answer could not be read"),
    ("not json", dict(status=200, headers=CORS, body="<html>"), "answer could not be read"),
    ("too many", dict(status=429, headers=CORS, json={"detail": "slow down"}), "Too many messages"),
    ("not valid", dict(status=422, headers=CORS, json={"detail": [{"msg": "bad"}]}), "could not be accepted")])
def test_other_failures_are_not_called_a_lost_connection(person, name, answer, text):
    p = citizen(person)
    words = "Garbage has not been collected in Loha"
    p.route(DRAFT, lambda r: r.fulfill(**answer))
    write(p, words)
    says(p, text)
    expect(p.get_by_text(NO_NET)).to_have_count(0)
    assert queue(p) == []  # not suitable for automatic retry
    expect(p.locator("#composer")).to_have_value(words)  # and nothing has to be typed again
    p.unroute(DRAFT)
    expect(p.locator("#composer")).to_be_focused()
    p.keyboard.press("Enter")
    expect(p.get_by_role("button", name=SEND)).to_have_count(1)


def test_server_down_then_back(person):
    p, n = citizen(person), count()
    p.route(f"**:{PORT}/api/intake/**", lambda r: r.abort("connectionrefused"))
    p.route("**:8000/api/intake/**", lambda r: r.abort("connectionrefused"))
    p.get_by_role("button", name="Garbage", exact=True).first.click()
    says(p, "Couldn't reach the server")
    p.get_by_role("button", name="Garbage is not being collected.").click()
    says(p, "Our server is not answering right now")
    expect(p.get_by_text(NO_NET)).to_have_count(0)
    write(p, "Garbage is not being collected.")  # the same words again are still one complaint
    p.wait_for_timeout(500)
    assert len(queue(p)) == 1
    key = queue(p)[0]["key"]
    write(p, "The streetlight is off in Loha")
    expect(p.get_by_test_id("outbox")).to_contain_text("Waiting to be sent: 2")
    p.reload()  # survives a reload
    expect(p.get_by_test_id("outbox")).to_contain_text("Waiting to be sent: 2")
    assert queue(p)[0]["key"] == key
    p.unroute(f"**:{PORT}/api/intake/**")
    p.unroute("**:8000/api/intake/**")
    p.get_by_role("button", name="Try now").click()
    says(p, "Where is this happening")  # delivered: the conversation goes on, nothing is registered
    expect(p.get_by_test_id("outbox")).to_contain_text("Waiting to be sent: 1")
    assert count() == n
    write(p, "Hadgaon")
    p.get_by_role("button", name="1 week").click()
    p.get_by_role("button", name=SEND).click()
    expect(p.locator("p.font-mono.text-2xl").last).to_be_visible()
    expect(p.get_by_test_id("outbox")).to_have_count(0, timeout=20000)  # then the second one, by itself
    expect(p.get_by_role("button", name=SEND)).to_have_count(1)
    assert count() == n + 1


def test_refused_item_is_not_repeated_forever_and_can_be_removed(person):
    p = citizen(person)
    expect(p.locator("#composer")).to_be_visible()
    p.wait_for_load_state("networkidle")
    p.context.set_offline(True)
    write(p, "Garbage has not been collected in Loha")
    says(p, "No connection")  # here it is true
    calls = []

    def refuse(r):
        calls.append(1)
        r.fulfill(status=500, headers=CORS, json={"detail": "x"})

    p.route(DRAFT, refuse)
    p.context.set_offline(False)
    expect(p.get_by_test_id("outbox")).to_contain_text("Something went wrong on our side", timeout=20000)
    p.wait_for_timeout(17000)  # longer than the retry interval
    assert len(calls) == 1 and queue(p)[0]["stuck"] == "server_error"
    box = p.get_by_test_id("outbox")
    box.get_by_role("button", name="Remove").click()
    assert len(queue(p)) == 1  # asks first
    box.get_by_role("button", name="Remove for good?").click()
    expect(box).to_have_count(0)


def test_unreadable_queue_is_kept_and_harmless(person):
    p = citizen(person)
    write(p, "Hi")
    says(p, "How can I help")
    p.evaluate("""() => { const s = JSON.parse(localStorage['pratisaad.session']); window.k = `pratisaad.outbox.${s.phone_masked ?? ''}-${s.name}`; localStorage[window.k] = JSON.stringify([{kind: 'text'}, null, 7]) }""")
    p.reload()
    expect(p.locator("#composer")).to_be_visible()
    expect(p.get_by_test_id("outbox")).to_have_count(0)
    assert json.dumps(queue(p)) == json.dumps([{"kind": "text"}, None, 7])
