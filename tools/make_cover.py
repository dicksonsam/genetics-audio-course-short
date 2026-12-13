"""Draws the podcast cover and home-screen icons into web/. Run once; the PNGs are committed.

    python tools/make_cover.py

Needs Pillow (in the dev dependencies). The picture is a double helix seen side-on: two crossing strands joined by
base-pair rungs, with the course title and "Short Course" beneath, in different colours from the full course so the
two are easy to tell apart.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WEB = Path(__file__).resolve().parents[1] / "web"
SIZE = 1400
BACKGROUND = (29, 22, 49)
STRAND_A = (183, 163, 242)
STRAND_B = (240, 180, 90)
RUNG = (78, 68, 110)
TEXT = (238, 243, 244)
FONT = "/System/Library/Fonts/Helvetica.ttc"


def helix(draw: ImageDraw.ImageDraw, left: int, right: int, centre_y: int, amplitude: int, turns: float) -> None:
    """Two sine strands in opposite phase with rungs between them; the nearer strand is drawn over the farther."""
    def y(x: int, phase: float) -> float:
        return centre_y + amplitude * math.sin((x - left) / (right - left) * turns * 2 * math.pi + phase)

    for x in range(left + 20, right, 46):
        draw.line([(x, y(x, 0)), (x, y(x, math.pi))], fill=RUNG, width=12)
    for x in range(left, right):
        front_is_a = math.cos((x - left) / (right - left) * turns * 2 * math.pi) > 0
        order = [(math.pi, STRAND_B), (0, STRAND_A)] if front_is_a else [(0, STRAND_A), (math.pi, STRAND_B)]
        for phase, colour in order:
            draw.ellipse([x - 13, y(x, phase) - 13, x + 13, y(x, phase) + 13], fill=colour)


def cover() -> Image.Image:
    """The 1400-pixel square cover."""
    image = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
    draw = ImageDraw.Draw(image)
    helix(draw, 130, SIZE - 130, 440, 210, 2.5)
    draw.text((130, 800), "Genetics", font=ImageFont.truetype(FONT, 190, index=1), fill=TEXT)
    draw.text((130, 1000), "by Ear", font=ImageFont.truetype(FONT, 150, index=0), fill=STRAND_A)
    draw.text((130, 1180), "Short Course", font=ImageFont.truetype(FONT, 110, index=1), fill=STRAND_B)
    return image


def icon(size: int) -> Image.Image:
    """A square icon: the helix alone, since text is unreadable at icon sizes."""
    image = Image.new("RGB", (SIZE, SIZE), BACKGROUND)
    helix(ImageDraw.Draw(image), 150, SIZE - 150, SIZE // 2, 330, 1.5)
    return image.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    cover().save(WEB / "cover.png", optimize=True)
    icon(180).save(WEB / "icon-180.png", optimize=True)
    icon(512).save(WEB / "icon-512.png", optimize=True)
    print("wrote cover.png, icon-180.png, icon-512.png to", WEB)
