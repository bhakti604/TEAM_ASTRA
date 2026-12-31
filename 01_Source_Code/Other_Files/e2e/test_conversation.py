"""The chat on screen: it asks, remembers and corrects, and the ticket appears only when the server says the complaint is complete."""
import re

import pytest
from playwright.sync_api import expect

from test_scenarios import citizen

SEND = "Yes, send it"


def write(p, text):
    expect(p.get_by_role("status")).to_have_count(0)  # the reply to the message before has arrived
    p.fill("#composer", text)
    p.keyboard.press("Enter")


def says(p, text):
    expect(p.get_by_text(re.compile(text)).last).to_be_visible()


def no_ticket(p):
    expect(p.get_by_role("button", name=SEND)).to_have_count(0)


@pytest.mark.parametrize("mobile", [False, True])
def test_reported_wire_conversation(person, mobile):
    p = citizen(person, mobile=mobile)
    write(p, "electric wire problem")
    says(p, "what is wrong with the electric wire")
    no_ticket(p)
    write(p, "sfKsjflksjf")
    says(p, "couldn't understand that")
    no_ticket(p)
    p.get_by_role("button", name="Hanging low").click()  # a tapped answer
    says(p, "stay away from the wire")
    p.get_by_role("button", name="No", exact=True).click()
    says(p, "Where is the wire")
    write(p, "sfKsjflksjf")
    says(p, "couldn't understand that location")
    no_ticket(p)
    write(p, "Near government school, Itwara, Nanded.")
    expect(p.get_by_role("button", name=SEND)).to_have_count(1)
    ticket = p.get_by_text("An electric wire is hanging low near the government school in Itwara, Nanded.")
    expect(ticket).to_be_visible()
    write(p, "Sorry, I meant Vazirabad")  # corrected in the chat: the old ticket is gone, and so is the landmark of the old area
    expect(p.get_by_text("An electric wire is hanging low in Vazirabad, Nanded.")).to_be_visible()
    expect(ticket).to_have_count(0)
    expect(p.get_by_role("button", name=SEND)).to_have_count(1)
    p.get_by_role("button", name=SEND).click()
    expect(p.get_by_text(re.compile(r"GRV-\d{4}-\d{5}")).first).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_small_talk_junk_and_cancel(person):
    p = citizen(person)
    write(p, "Hi")
    says(p, "How can I help you today")
    write(p, "asdfghjkl")
    says(p, "couldn't understand that")
    no_ticket(p)
    write(p, "Garbage has not been collected")
    says(p, "Where is this happening")
    p.fill("#composer", "Itw")
    expect(p.get_by_role("button", name="Itwara, Nanded")).to_be_visible()  # known places while typing
    p.fill("#composer", "")
    p.get_by_role("button", name="Cancel this complaint").click()
    p.get_by_role("button", name="Discard it").click()
    expect(p.get_by_role("button", name="Cancel this complaint")).to_have_count(0)
    no_ticket(p)


def test_bad_edit_on_the_ticket_returns_to_the_question(person):
    p = citizen(person)
    write(p, "Garbage has not been collected in Kandhar")
    p.get_by_role("button", name="Change", exact=True).or_(p.get_by_role("button", name="Edit", exact=True)).first.click()
    p.locator("section textarea").first.fill("asdfghjkl")
    p.get_by_role("button", name=SEND).click()
    says(p, "couldn't understand that")
    no_ticket(p)
    write(p, "Garbage has not been collected for 3 days")
    expect(p.get_by_role("button", name=SEND)).to_have_count(1)


def test_change_of_language_by_asking(person):
    p = citizen(person)
    write(p, "speak in Hindi")
    expect(p.locator("html")).to_have_attribute("lang", "hi")
    write(p, "कचरा नहीं उठाया गया")
    says(p, "यह समस्या कहाँ है")
    write(p, "किनवट")
    p.get_by_role("button", name="2 दिन").click()
    expect(p.get_by_role("button", name="हाँ, भेजें")).to_have_count(1)
