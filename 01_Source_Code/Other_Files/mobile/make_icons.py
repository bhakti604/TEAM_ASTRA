"""Fills the Android icon and splash files from the web icons.   backend/.venv/Scripts/python mobile/make_icons.py"""
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parent.parent
res, icons = root / "mobile/android/app/src/main/res", root / "frontend/public/icons"
icon, full = Image.open(icons / "icon-512.png").convert("RGBA"), Image.open(icons / "maskable-512.png").convert("RGBA")
for d in res.glob("mipmap-*"):
    for name, src in (("ic_launcher", icon), ("ic_launcher_round", icon), ("ic_launcher_foreground", full)):
        f = d / f"{name}.png"
        if f.exists():
            src.resize(Image.open(f).size, Image.LANCZOS).save(f)
for f in res.glob("drawable*/splash.png"):
    w, h = Image.open(f).size
    k = min(w, h) // 3
    out, small = Image.new("RGB", (w, h), "#9caf88"), icon.resize((k, k), Image.LANCZOS)
    out.paste(small, ((w - k) // 2, (h - k) // 2), small)
    out.save(f)
