"""Figure 2: the two case studies' real interface screens (case-studies/screenshots), with numbered callouts only.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/make_fig2.py

Nothing is drawn over the data except numbered markers; the callout texts live in figures/fig2_callouts.md, and every
statement there is read off observed.json or the screenshot itself.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path[:0] = [str(Path(__file__).resolve().parent)]
from fs_common import STUDY  # noqa: E402

SHOTS = STUDY / "case-studies" / "screenshots"
OUT = STUDY / "figures"
# (screenshot, callouts as (x, y) in the screenshot's pixels)
PANELS = {
    "fig2a_cycling_table": ("CS-B-8-preview-preview-target.png", [(112, 636), (432, 497), (318, 868), (1158, 382), (1188, 614), (1340, 768)]),
    "fig2b_children_text": ("CS-A-4-view4-field.png", [(290, 604), (618, 719), (578, 814), (566, 868)]),
}


def font(size: int) -> ImageFont.ImageFont:
    for name in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, (shot, points) in PANELS.items():
        image = Image.open(SHOTS / shot).convert("RGB")
        draw = ImageDraw.Draw(image)
        f = font(22)
        for i, (x, y) in enumerate(points, start=1):
            r = 17
            draw.ellipse([x - r - 3, y - r - 3, x + r + 3, y + r + 3], fill="white")
            draw.ellipse([x - r, y - r, x + r, y + r], fill="#c2410c")
            draw.text((x, y), str(i), fill="white", font=f, anchor="mm")
        image.save(OUT / f"{name}.png")
        image.save(OUT / f"{name}.pdf", resolution=200)
        print("wrote", OUT / f"{name}.png")


if __name__ == "__main__":
    main()
