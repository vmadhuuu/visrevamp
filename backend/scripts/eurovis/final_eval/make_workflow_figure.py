"""Final evaluation: the workflow figure, real interface screens with lettered badges and arrows (no data drawn over).

    cd backend && .venv/bin/python -I scripts/eurovis/final_eval/make_workflow_figure.py [WF-power | CS-governor | CS-liberal]

Panels are crops of the capture's element screenshots (case-studies/screenshots/<key>/, made by
frontend/eurovis-capture-final-eval/workflow.spec.ts). Badges and arrows only; every sentence of the caption
(figures/fig_workflow_<key>_caption.md) is read off case-studies/observed.json or the screenshot itself.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

EVAL = Path(__file__).resolve().parents[4] / "evaluation" / "eurovis" / "final-eval"
INK, PURPLE, BG, FRAME = (27, 27, 26), (107, 79, 160), (255, 255, 255), (40, 40, 40)
GAP, PAD, BADGE = 120, 80, 46

# (letter, screenshot, crop box or None) per row; the same layout serves every capture key.
LAYOUT = [
    # c: the whole Consequences view, petal field and Sankey (current entity -> outcome -> proposed entity) together.
    [("a", "01-view1-opportunities", (0, 0, 596, 1500)), ("b", "02-view2-source-context", None), ("c", "05-view4-proposed-entity-layout", (0, 0, 1514, 1800))],
    # e: the diagnosis and the fixes that answer it (A-C); f: the preview's field and its outcome summary only (the fix list
    # beside the field would repeat e), stacked.
    [("d", "08-challenge-with-expected-outcome", (0, 0, 682, 900)), ("e", "09-diagnosis-and-routed-options", (0, 0, 634, 585)),
     ("f", "10-preview-preview-rule", [(690, 280, 1514, 1165), (0, 1180, 1000, 1240), (0, 1270, 1514, 1800)])],
]
ROW_HEIGHT = [1500, 1420]
ARROWS = [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e"), ("e", "f")]


def font(size: int) -> ImageFont.ImageFont:
    for name in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def panel(shots: Path, name: str, box, height: int) -> Image.Image:
    """A crop (x0, y0, x1, y1) of a screenshot, or several crops stacked top to bottom on white; scaled to the row height."""
    image = Image.open(shots / f"{name}.png").convert("RGB")
    if isinstance(box, list):
        parts = [image.crop((b[0], b[1], min(b[2], image.width), min(b[3], image.height))) for b in box]
        stacked = Image.new("RGB", (max(p.width for p in parts), sum(p.height for p in parts)), BG)
        y = 0
        for part in parts:
            stacked.paste(part, ((stacked.width - part.width) // 2, y))  # narrower parts centred
            y += part.height
        image = stacked
    elif box:
        image = image.crop((box[0], box[1], min(box[2], image.width), min(box[3], image.height)))
    scale = min(1.0, height / image.height)  # never enlarged: every panel keeps the interface's own type scale
    return image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)


def bezier(draw: ImageDraw.ImageDraw, p0, p1, p2, width: int = 12) -> None:
    points = [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0], (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1])
              for t in (i / 60 for i in range(61))]
    draw.line(points, fill=PURPLE, width=width, joint="curve")
    (x1, y1), (x2, y2) = points[-4], points[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = max(1e-6, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / norm, dy / norm
    size = 40
    draw.polygon([(x2 + ux * 6, y2 + uy * 6), (x2 - ux * size - uy * size * 0.6, y2 - uy * size + ux * size * 0.6),
                  (x2 - ux * size + uy * size * 0.6, y2 - uy * size - ux * size * 0.6)], fill=PURPLE)


def main(key: str) -> dict:
    shots = EVAL / "case-studies" / "screenshots" / key
    rows = [[(letter, panel(shots, name, box, ROW_HEIGHT[r])) for letter, name, box in row] for r, row in enumerate(LAYOUT)]
    widths = [sum(p.width for _, p in row) + GAP * (len(row) - 1) for row in rows]
    width = max(widths) + 2 * PAD
    height = sum(ROW_HEIGHT) + GAP * 2 + 2 * PAD
    canvas = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(canvas)
    boxes: dict[str, tuple[int, int, int, int]] = {}
    y = PAD
    for r, row in enumerate(rows):
        x = PAD + (max(widths) - widths[r]) // 2
        for letter, image in row:
            top = y + (ROW_HEIGHT[r] - image.height) // 2  # a shorter panel is centred in its row
            canvas.paste(image, (x, top))
            draw.rectangle((x - 3, top - 3, x + image.width + 2, top + image.height + 2), outline=FRAME, width=4)
            boxes[letter] = (x, top, x + image.width, top + image.height)
            x += image.width + GAP
        y += ROW_HEIGHT[r] + GAP * 2
    for a, b in ARROWS:
        ax0, ay0, ax1, ay1 = boxes[a]
        bx0, by0, bx1, by1 = boxes[b]
        if bx0 > ax1:  # same row: an arc in the gutter between the two frames, at the height both panels share
            y = max(ay0, by0) + (min(ay1, by1) - max(ay0, by0)) * 0.42
            p0, p2 = (ax1 + 14, y + 40), (bx0 - 14, y + 40)
            bezier(draw, p0, ((p0[0] + p2[0]) / 2, y - 70), p2)
        else:  # next row: from under a's lower-left to above b's centre, inside the gutter between the rows
            p0, p2 = (ax0 + 220, ay1 + 18), ((bx0 + bx1) / 2, by0 - 18)
            bezier(draw, p0, ((p0[0] + p2[0]) / 2, (ay1 + by0) / 2 + 30), p2)
    letters = font(56)
    for letter, (x0, y0, _, _) in boxes.items():
        cx, cy = x0 - 14, y0 - 14  # just outside the frame's corner, clear of the panel's own heading
        draw.ellipse((cx - BADGE, cy - BADGE, cx + BADGE, cy + BADGE), fill=PURPLE, outline=BG, width=6)
        draw.text((cx, cy - 2), letter, fill=BG, font=letters, anchor="mm")
    out = EVAL / "figures"
    out.mkdir(parents=True, exist_ok=True)
    canvas.save(out / f"fig_workflow_{key}.png", dpi=(300, 300))
    canvas.save(out / f"fig_workflow_{key}.pdf", resolution=300)
    observed = json.loads((EVAL / "case-studies" / "observed.json").read_text()).get(key, {})
    return {"figure": str(out / f"fig_workflow_{key}.png"), "size": canvas.size, "observed_steps": sorted(observed)}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1] if len(sys.argv) > 1 else "WF-power"), indent=1))
