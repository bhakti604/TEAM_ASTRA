"""Draws the app icons from the bus in components/illustrations/Bus.tsx.   backend/.venv/Scripts/python frontend/scripts/make_icons.py"""
from pathlib import Path

from playwright.sync_api import sync_playwright

BUS = """<rect x="8" y="46" width="9" height="9" rx="2.5" fill="#1c2321"/><rect x="31" y="46" width="9" height="9" rx="2.5" fill="#1c2321"/>
<path d="M3 48V11C3 5 7 2 12 2h24c5 0 9 3 9 9v37z" fill="#cd351f"/><rect x="10" y="6" width="28" height="6" rx="2" fill="#1c2321"/><rect x="13" y="8" width="22" height="2" rx="1" fill="#ffda55"/>
<rect x="8" y="15" width="32" height="19" rx="4" fill="#fff"/><rect x="9.5" y="16.5" width="29" height="16" rx="3" fill="#dfe9ee"/><circle cx="24" cy="24.5" r="7.4" fill="#ffda55"/>
<rect x="22.2" y="19.6" width="3.6" height="6.4" rx="1.8" fill="#1c2321"/><path d="M20.3 24a3.7 3.7 0 0 0 7.4 0M24 27.7v2" fill="none" stroke="#1c2321" stroke-width="1.1" stroke-linecap="round"/>
<circle cx="11" cy="40" r="3" fill="#ffda55"/><circle cx="37" cy="40" r="3" fill="#ffda55"/><rect x="2" y="45" width="44" height="4" rx="1.5" fill="#fafaf7"/>"""


def svg(size, bus, radius):  # bus: share of the icon width
    w = 512 * bus
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 512 512"><defs><clipPath id="c"><rect width="512" height="512" rx="{radius}"/></clipPath></defs>
<g clip-path="url(#c)"><rect width="512" height="512" fill="#9caf88"/><path d="M0 330c90-50 180-30 270-8s170 0 242-26v216H0z" fill="#768c64"/><path d="M216 300h80l130 212H86z" fill="#343d38"/>
<svg x="{(512 - w) / 2}" y="{(512 - w * 56 / 48) / 2}" width="{w}" height="{w * 56 / 48}" viewBox="0 0 48 56">{BUS}</svg></g></svg>"""


out = Path(__file__).resolve().parent.parent / "public" / "icons"
with sync_playwright() as p:
    page = p.chromium.launch().new_page()
    for name, size, bus, radius in (("icon-192", 192, .62, 110), ("icon-512", 512, .62, 110), ("maskable-512", 512, .48, 0), ("apple-touch-icon", 180, .6, 0)):
        page.set_viewport_size({"width": size, "height": size})
        page.set_content(f"<body style='margin:0'>{svg(size, bus, radius)}")
        page.screenshot(path=out / f"{name}.png", omit_background=True)
