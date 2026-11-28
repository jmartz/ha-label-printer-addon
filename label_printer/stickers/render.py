"""Build-time: render art.py drawings to 1-bit PNGs in ./png.

Run on any machine with Playwright + Chromium:  python3 render.py
The add-on only ships the PNGs (and captions in png/index.json).
"""
import json
import os
import sys

from playwright.sync_api import sync_playwright
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from art import ART  # noqa: E402

OUT = os.path.join(HERE, "png")
PX_W = 640               # art width; label is 696 px wide with margins


def main():
    os.makedirs(OUT, exist_ok=True)
    index = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": PX_W, "height": PX_W * 480 // 600})
        for key, (caption, body) in ART.items():
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 480" '
                   f'width="{PX_W}" height="{PX_W*480//600}">'
                   f'<rect width="600" height="480" fill="#fff"/>{body}</svg>')
            pg.set_content(f'<html><body style="margin:0;background:#fff">{svg}</body></html>')
            tmp = os.path.join(OUT, f"{key}.tmp.png")
            pg.screenshot(path=tmp)
            img = Image.open(tmp).convert("L").point(lambda v: 0 if v < 140 else 255, "1")
            img.save(os.path.join(OUT, f"{key}.png"), optimize=True)
            os.remove(tmp)
            index[key] = caption
        b.close()
    with open(os.path.join(OUT, "index.json"), "w") as f:
        json.dump(index, f, indent=1)
    print(f"rendered {len(index)} stickers -> {OUT}")


if __name__ == "__main__":
    main()
