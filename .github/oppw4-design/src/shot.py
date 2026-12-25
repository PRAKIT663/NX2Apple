#!/usr/bin/env python3
"""The three pictures from art.html (Chromium through playwright): activation.jpg, cover.jpg, icon.png."""
from pathlib import Path
from playwright.sync_api import sync_playwright
here = Path(__file__).resolve().parent
with sync_playwright() as p:
    b = p.chromium.launch()
    for v, w, h, name in (("activation", 1280, 1179, "activation.jpg"), ("cover", 1100, 1179, "cover.jpg"), ("icon", 1024, 1024, "icon.png")):
        page = b.new_page(viewport={"width": w, "height": h})
        page.goto(f"{(here / 'art.html').as_uri()}?v={v}")
        page.screenshot(path=here.parent / name, **({"type": "jpeg", "quality": 86} if name.endswith("jpg") else {}))
    b.close()
