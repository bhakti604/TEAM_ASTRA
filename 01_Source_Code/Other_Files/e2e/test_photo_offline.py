"""No image model is set up (the normal test server has no key): the app says so and the complaint goes on by hand."""
from playwright.sync_api import expect

from proof import photo, scene
from test_photo_first import api, citizen, register, start, tap


def test_manual_registration_with_the_photo(person):
    p = citizen(person, mobile=True)
    start(p, photo(scene(11)))
    expect(p.get_by_text("Automatic photo recognition is not available right now.")).to_be_visible()
    expect(p.get_by_role("button", name="I agree, look at the photo")).to_have_count(0)
    tap(p, "I will describe it myself")
    p.fill("#composer", "There are potholes on the road near the bank in Mahur since 3 days")
    p.keyboard.press("Enter")
    gid = register(p)
    p.wait_for_timeout(2000)
    assert len(api("GET", f"/api/grievances/{gid}/photos")[1]) == 1
    assert api("GET", f"/api/grievances/{gid}/visual")[1]["available"] is False
