"""Toddler stickers: a random picture plus a big caption, sized for 62mm tape.

The pictures are pre-rendered 1-bit PNGs in stickers/png (see stickers/art.py
and stickers/render.py), so this module only needs Pillow.
"""
import json
import os
import random

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PNG_DIR = os.path.join(HERE, "stickers", "png")
W = 696                      # printable width of 62mm tape at 300 dpi
PAD = 18
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

_last = []                   # recent picks, so the same sticker doesn't repeat


def catalog():
    with open(os.path.join(PNG_DIR, "index.json")) as f:
        return json.load(f)


def _font(text, max_w, start=96):
    size = start
    while size > 30:
        f = ImageFont.truetype(FONT, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 4
    return ImageFont.truetype(FONT, size)


def pick(key=None):
    cat = catalog()
    if key in cat:
        choice = key
    else:
        pool = [k for k in cat if k not in _last] or list(cat)
        choice = random.choice(pool)
    _last.append(choice)
    del _last[:-min(6, len(cat) - 1)]
    return choice, cat[choice]


def build_sticker(key=None):
    """Return (PIL image, key, caption)."""
    key, caption = pick(key)
    art = Image.open(os.path.join(PNG_DIR, f"{key}.png")).convert("L")
    font = _font(caption, W - 2 * PAD - 20)
    cap_h = font.getbbox(caption)[3] + 10
    H = PAD + art.height + 14 + cap_h + PAD
    img = Image.new("L", (W, H), 255)
    img.paste(art, ((W - art.width) // 2, PAD))
    d = ImageDraw.Draw(img)
    d.text((W // 2, PAD + art.height + 14), caption, font=font, fill=0, anchor="ma")
    d.rounded_rectangle([3, 3, W - 4, H - 4], radius=36, outline=0, width=6)
    return img.convert("1", dither=Image.Dither.NONE), key, caption
