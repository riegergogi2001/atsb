#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# Icon: Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Application icon: the front of a stagebox with two rows of sockets, one of them in use. Drawn for ATSB. Writes assets/icon.*, and
the mark of the check boxes, as drawn for OpenStagebox: assets/check.png for the dark appearance, check-dark.png for the light one."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "assets"
S = 1024


def draw() -> Image.Image:
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((64, 212, 960, 812), 110, fill="#1f242c")
    for i in range(6):
        x, y, r = 256 + i % 3 * 256, 384 + i // 3 * 256, 96
        used = i == 0
        d.ellipse((x - r, y - r, x + r, y + r), fill="#f2a33a" if used else None, outline="#f2a33a" if used else "#c3c9d4", width=26)
        if not used:
            d.ellipse((x - 26, y - 26, x + 26, y + 26), fill="#c3c9d4")
    return im


OUT.mkdir(parents=True, exist_ok=True)
icon = draw()
icon.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
icon.save(OUT / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
icon.save(OUT / "icon.icns")

for name, colour in (("check.png", "#0d1a12"), ("check-dark.png", "#ffffff")):          # on the text colour of the appearance
    tick = Image.new("RGBA", (72, 72), (0, 0, 0, 0))
    ImageDraw.Draw(tick).line([(17, 38), (31, 52), (56, 21)], fill=colour, width=10, joint="curve")
    tick.save(OUT / name)
