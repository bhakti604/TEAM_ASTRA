"""What the active policy asks for before a case can be resolved, done through the real screens.

The browser tests share one server, and test_ext1 activates V2, V3 and V4 on it. So a test may meet V1 (run alone) or V4 (whole
suite). These helpers read the rule of the case from the server and then follow it; they never switch a rule off."""
import io
import re
from datetime import datetime, timedelta

import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import expect

from conftest import WEB


def scene(seed, hole=False, shift=0):
    rng = np.random.default_rng(seed)
    base = Image.fromarray(rng.integers(0, 255, (24, 32, 3), dtype=np.uint8)).resize((1020, 720), Image.Resampling.BICUBIC)
    if hole:
        ImageDraw.Draw(base).ellipse([330, 330, 640, 600], fill=(15, 12, 10))
    noise = np.random.default_rng(seed + 1000 * hole + shift).normal(0, 9, (720, 960, 3))
    return Image.fromarray(np.clip(np.asarray(base.crop((shift, 0, 960 + shift, 720)), dtype=np.float32) + noise, 0, 255).astype(np.uint8))


def photo(img, at=None, gps=None):
    e = Image.Exif()
    if at:
        e.get_ifd(0x8769)[36867] = (at + timedelta(hours=5, minutes=30)).strftime("%Y:%m:%d %H:%M:%S")
    if gps:
        dms = lambda v: (float(int(v)), float(int(v * 60 % 60)), round(v * 3600 % 60, 3))  # noqa: E731
        e.get_ifd(0x8825).update({1: "N", 2: dms(gps[0]), 3: "E", 4: dms(gps[1])})
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88, exif=e)
    return {"name": "p.jpg", "mimeType": "image/jpeg", "buffer": out.getvalue()}


def answer_policy_questions(c, api, gid):
    """The open tracking page of the citizen shows the questions of the policy; the work order waits for the answers."""
    asked = {q["field_id"] for q in api("GET", f"/api/grievances/{gid}")[1]["questions"]}
    if not asked:
        return
    assert asked <= {"landmark", "access_blocked"}, asked
    assert api("GET", f"/api/work-orders?grievance_id={gid}")[1] == []  # held back on purpose
    for field, label in (("landmark", "Nearest public landmark"), ("access_blocked", "Is access blocked?")):
        expect(c.get_by_label(label)).to_have_count(1 if field in asked else 0)  # nothing the citizen already said is asked again
    if "landmark" in asked:
        c.get_by_label("Nearest public landmark").fill("Shivaji Chowk")
    if "access_blocked" in asked:
        c.get_by_label("Is access blocked?").select_option("false")
    c.get_by_role("button", name="Send answers").click()
    expect(c.get_by_text("Your answers were received")).to_be_visible()
    assert len(api("GET", f"/api/work-orders?grievance_id={gid}")[1]) == 1  # sent now, and only once


def prove_repair(c, o, api, gid, seed, boss=None):
    """Before photo from the citizen, after photo from the officer, and the officer accepts them. `c` shows the tracking page.
    Nobody can accept their own proof: boss() signs a second person in, who does it."""
    if api("GET", f"/api/grievances/{gid}")[1]["policy"]["evidence_mode"] != "before_after":
        return False
    code, r = api("PATCH", f"/api/grievances/{gid}/status", {"status": "RESOLVED", "actor": "HUMAN_OFFICER", "note": "Done"})
    assert code == 409 and "before and an after photo" in r["detail"]  # without proof the policy says no
    now = datetime.utcnow()
    c.locator("input[type=file]").last.set_input_files(photo(scene(seed, hole=True), now))
    expect(c.get_by_alt_text("Photo of the problem")).to_be_visible()
    o.goto(f"{WEB}/officer/grievances/{gid}")
    expect(o.get_by_alt_text("The problem before the work")).to_be_visible()
    o.locator("label").filter(has_text="Add photo of the finished work").locator("input").set_input_files(photo(scene(seed, shift=25), now + timedelta(hours=1)))
    ev = o.get_by_test_id("evidence")
    expect(ev).to_be_visible(timeout=45000)  # the server compares it with the photos of other complaints, about 0.3 s each
    expect(ev).not_to_contain_text("suspicious")
    if boss:
        expect(ev).to_contain_text(re.compile("Your supervisor or a senior officer decides|another supervisor or senior officer must accept it"))
        expect(ev.get_by_role("button", name="Accept evidence")).to_have_count(0)
        o = boss()
        o.goto(f"{WEB}/officer/grievances/{gid}")
        ev = o.get_by_test_id("evidence")
    ev.get_by_placeholder("What did you check?").fill("I compared both photos with the place")
    ev.get_by_role("button", name="Accept evidence").click()
    expect(ev).to_contain_text("Accepted")
    return True
