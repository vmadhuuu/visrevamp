"""Fig. "Reading the Consequences view": a labelled redraw of View 4 for the Reddit "money" case.

The geometry is the interface's own: figure-sources/money/ holds the SVG of the Consequences field and of the alluvial
diagram, the ribbons' computed styles, and a 3x screenshot, captured from the running app (test-mode backend) on
2026-12-02 with figure-sources/money/capture.spec.ts.txt. The plan is the reviewer-authored convention in
backend/tests/fixtures/conventions/reddit-el-money.json ("money links to the United States dollar"), compiled without
contextual inference: 25 occurrences, 22 repairs (19 Money -> United States dollar, 3 NIL -> United States dollar),
3 already the target. This script re-renders those shapes (petals, rim arcs, guides, glyphs, review marker, typical
context marker, ribbons and nodes) with their recorded coordinates and colours; only the text is re-typeset, and
panel (a) fades the petals other than Economics.

    backend/.venv/bin/python evaluation/eurovis/final-study/make_encoding_figure.py  ->  paper/figs/f5_encoding.{pdf,png}
"""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, ConnectionPatch, PathPatch, Rectangle
from matplotlib.path import Path as MPath

HERE = Path(__file__).parent
SRC = HERE / "figure-sources" / "money"
OUT = HERE / "paper" / "figs"

INK, INK_2, MUTED = "#0b0b0b", "#52514e", "#898781"
MONEY, USD = "#6250d6", "#eb6834"  # TARGET_HUES[0], [1]
CHANGED, RETAINED_TINT, HELD = "#1c5cab", "#c5dccb", "#7c3aed"
NEUTRAL_RING = "#b8b6c4"
REVIEW_INK, REVIEW_GLOW = "#0f766e", "#14b8a6"
COUNT = "#94a3b8"
FOCUS = "Economics"

plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 7, "pdf.fonttype": 42, "ps.fonttype": 42})
HALO = [pe.withStroke(linewidth=2.2, foreground="white")]


# ---- SVG helpers -------------------------------------------------------------------------------------------------
def color(value: str | None):
    if not value or value in ("none", "transparent"):
        return None
    m = re.match(r"rgba?\(([^)]*)\)", value)
    if m:
        parts = [float(p) for p in m.group(1).split(",")]
        return tuple(p / 255 for p in parts[:3])
    return value


def translate(el) -> tuple[float, float]:
    m = re.search(r"translate\(\s*([-\d.e]+)[ ,]+([-\d.e]+)", el.get("transform", ""))
    return (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)


def _arc(x1, y1, rx, ry, large, sweep, x2, y2):
    """SVG circular arc (rotation 0) as cubic Bezier segments."""
    if rx == 0 or ry == 0:
        return [(x2, y2)], [MPath.LINETO]
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    lam = dx * dx / (rx * rx) + dy * dy / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx
    coef = math.sqrt(max(0.0, num / (rx * rx * dy * dy + ry * ry * dx * dx)))
    if large == sweep:
        coef = -coef
    cxp, cyp = coef * rx * dy / ry, -coef * ry * dx / rx
    cx, cy = cxp + (x1 + x2) / 2, cyp + (y1 + y2) / 2
    a1 = math.atan2((dy - cyp) / ry, (dx - cxp) / rx)
    a2 = math.atan2((-dy - cyp) / ry, (-dx - cxp) / rx)
    delta = a2 - a1
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi
    n = max(1, math.ceil(abs(delta) / (math.pi / 2)))
    step = delta / n
    k = 4 / 3 * math.tan(step / 4)
    verts, codes = [], []
    for i in range(n):
        t1, t2 = a1 + i * step, a1 + (i + 1) * step
        p1 = (cx + rx * math.cos(t1), cy + ry * math.sin(t1))
        p2 = (cx + rx * math.cos(t2), cy + ry * math.sin(t2))
        verts += [(p1[0] - k * rx * math.sin(t1), p1[1] + k * ry * math.cos(t1)),
                  (p2[0] + k * rx * math.sin(t2), p2[1] - k * ry * math.cos(t2)), p2]
        codes += [MPath.CURVE4] * 3
    return verts, codes


def svg_path(d: str, dx: float = 0.0, dy: float = 0.0) -> MPath:
    tokens = re.findall(r"[MLHVCAZmlhvcaz]|-?[\d.]+(?:e-?\d+)?", d)
    verts, codes, i, cmd = [], [], 0, ""
    x = y = sx = sy = 0.0

    def num():
        nonlocal i
        i += 1
        return float(tokens[i - 1])

    while i < len(tokens):
        if re.match(r"[A-Za-z]", tokens[i]):
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                verts.append((sx, sy))
                codes.append(MPath.CLOSEPOLY)
                x, y = sx, sy
                continue
        if cmd == "M":
            x, y = num(), num()
            sx, sy = x, y
            verts.append((x, y))
            codes.append(MPath.MOVETO)
            cmd = "L"
        elif cmd == "L":
            x, y = num(), num()
            verts.append((x, y))
            codes.append(MPath.LINETO)
        elif cmd in "Hh":
            v = num()
            x = v if cmd == "H" else x + v
            verts.append((x, y))
            codes.append(MPath.LINETO)
        elif cmd in "Vv":
            v = num()
            y = v if cmd == "V" else y + v
            verts.append((x, y))
            codes.append(MPath.LINETO)
        elif cmd == "C":
            pts = [(num(), num()) for _ in range(3)]
            verts += pts
            codes += [MPath.CURVE4] * 3
            x, y = pts[-1]
        elif cmd == "A":
            rx, ry, _phi, large, sweep, x2, y2 = (num() for _ in range(7))
            v, c = _arc(x, y, rx, ry, int(large), int(sweep), x2, y2)
            verts += v
            codes += c
            x, y = x2, y2
        else:
            raise ValueError(f"unsupported path command {cmd}")
    return MPath([(vx + dx, vy + dy) for vx, vy in verts], codes)


def by_testid(root, prefix):
    return [el for el in root.iter() if el.get("data-testid", "").startswith(prefix)]


# ---- glyph primitive (the interface's circles, for the legend) ------------------------------------------------------
def glyph(ax, x, y, core, ring, review=False, faded=False, s=1.0):
    alpha = 0.62 if faded else 1.0
    if review:
        ax.add_patch(Circle((x, y), 12.2 * s, fc=REVIEW_GLOW, alpha=0.22, ec="none", zorder=4))
        ax.add_patch(Circle((x, y), 12.2 * s, fc="none", ec=REVIEW_INK, lw=1.0, zorder=4))
    ax.add_patch(Circle((x, y), 8 * s, fc="white", ec="none", alpha=alpha, zorder=5))
    if ring == "repair":
        ax.add_patch(Circle((x, y), 7.5 * s, fc="none", ec=USD, lw=1.25, zorder=6))
    elif ring == "held":
        ax.add_patch(Circle((x, y), 7.1 * s, fc="none", ec=HELD, lw=0.7, ls=(0, (1.8, 1.4)), zorder=6))
    else:
        ax.add_patch(Circle((x, y), 7.1 * s, fc="none", ec=NEUTRAL_RING, lw=0.45, alpha=0.8 * alpha, zorder=6))
    fill = {"money": MONEY, "usd": USD, "nil": "white"}[core]
    ax.add_patch(Circle((x, y), 3.844 * s, fc=fill, ec=MUTED if core == "nil" else "none", lw=0.45, alpha=alpha, zorder=7))


def header(fig, x, y, letter, title, rule_to):
    fig.text(x, y, f" {letter} ", fontsize=8, fontweight="bold", color="white", va="center",
             bbox={"boxstyle": "round,pad=0.2,rounding_size=0.25", "fc": "#2b2b2b", "ec": "none"})
    fig.text(x + 0.053, y, title, fontsize=8.5, fontweight="bold", va="center", color=INK)
    fig.add_artist(Line2D([x, rule_to], [y - 0.032, y - 0.032], transform=fig.transFigure, color="#d4d4d8", lw=0.6))


# ---- (a) Context layout: the whole field (thumbnail) and the Economics petal (zoom) ---------------------------------
def _field(ax, root, glyphs: bool):
    pole = translate(by_testid(root, "overlay-seed-marker")[0])
    px = ax.get_window_extent().width / (ax.get_xlim()[1] - ax.get_xlim()[0]) / ax.figure.dpi * 72

    def lw(w):
        return float(w) * px

    def faded(name):
        return 1.0 if name == FOCUS else (0.32 if glyphs else 1.0)

    for g in by_testid(root, "overlay-petal-"):
        path = g.find("path")
        if path is None:
            continue
        dx, dy = translate(path)
        focus = g.get("data-title") == FOCUS
        fill = color(path.get("fill")) if (glyphs or focus) else "#e9ecf0"
        ax.add_patch(PathPatch(svg_path(path.get("d"), dx, dy), fc=fill, ec="#8d99a8" if focus and not glyphs else "none",
                               lw=0.6, alpha=faded(g.get("data-title")), zorder=2))
    if not glyphs:
        ax.add_patch(Circle(pole, 9, fc=INK, ec="none", zorder=3))
        return pole
    guides = by_testid(root, "overlay-guides")[0]
    for c in guides.iter("circle"):
        ax.add_patch(Circle((float(c.get("cx")), float(c.get("cy"))), float(c.get("r")), fc="none", ec=c.get("stroke"),
                            lw=lw(c.get("stroke-width")), zorder=1))
    for path in by_testid(root, "overlay-arc-"):
        if path.tag != "path":
            continue
        dx, dy = translate(path)
        group = path.get("data-testid")[len("overlay-arc-"):].rsplit("-", 1)[0]
        ax.add_patch(PathPatch(svg_path(path.get("d"), dx, dy), fc=color(path.get("fill")), ec="none",
                               alpha=float(path.get("fill-opacity", 1)) * faded(group), zorder=3))
    focus_ids = {g.get("data-case-id") for g in by_testid(root, "overlay-case-") if g.get("data-group") == FOCUS}
    for m in by_testid(root, "review-marker-"):
        x, y = translate(m)
        c = m.find("circle")
        a = 1.0 if m.get("data-case-id") in focus_ids else 0.32
        ax.add_patch(Circle((x, y), float(c.get("r")), fc=c.get("fill"), alpha=float(c.get("fill-opacity")) * a, ec="none", zorder=4))
        ax.add_patch(Circle((x, y), float(c.get("r")), fc="none", ec=c.get("stroke"), lw=lw(c.get("stroke-width")), alpha=a, zorder=4))
    for g in by_testid(root, "overlay-case-"):
        x, y = translate(g)
        a = float(g.get("opacity", 1)) * faded(g.get("data-group"))
        for c in g.findall("circle"):
            fill, stroke = color(c.get("fill")), color(c.get("stroke"))
            if (fill is None and stroke is None) or c.get("data-testid") == "overlay-selected-ring":
                continue
            width = lw(c.get("stroke-width", 0)) if stroke else 0
            ax.add_patch(Circle((x, y), float(c.get("r")), fc=fill or "none", ec=stroke or "none", lw=width,
                                alpha=a * float(c.get("stroke-opacity", 1)), zorder=5 if c.get("data-core") is None else 6))
    seed = by_testid(root, "overlay-seed-marker")[0].find("circle")
    ax.add_patch(Circle(pole, float(seed.get("r")), fc="none", ec=INK, lw=0.7, ls=(0, (2.2, 1.6)), zorder=7))
    return pole


def panel_a(fig, root, box):
    left, bottom, width, height = box
    pole = translate(by_testid(root, "overlay-seed-marker")[0])
    thumb = fig.add_axes((left + 0.005, bottom + height * 0.30, width * 0.30, height * 0.62))
    thumb.set_aspect("equal")
    thumb.axis("off")
    thumb.set_xlim(pole[0] - 185, pole[0] + 185)
    thumb.set_ylim(pole[1] + 185, pole[1] - 185)
    _field(thumb, root, glyphs=False)

    zoom = fig.add_axes((left + width * 0.36, bottom + height * 0.19, width * 0.64, height * 0.76))
    zoom.set_aspect("equal", anchor="W")
    zoom.axis("off")
    x0, x1, y0, y1 = pole[0] - 14, pole[0] + 160, pole[1] - 140, pole[1] + 72
    zoom.set_xlim(x0, x1)
    zoom.set_ylim(y1, y0)
    _field(zoom, root, glyphs=True)
    fig.text(left + width * 0.99, bottom + height * 0.93, "Economics · 10", fontsize=7.2, fontweight="bold", ha="right", va="center",
             color=INK, path_effects=HALO)
    fig.text(left + width * 0.99, bottom + height * 0.84, "8 repairs", fontsize=7, ha="right", va="center", color=CHANGED, path_effects=HALO)
    # zoom connectors: from the thumbnail's Economics petal to the zoomed view
    for ty, zy in [(pole[1] - 110, y0 + 4), (pole[1] + 66, y1 - 4)]:
        fig.add_artist(ConnectionPatch((pole[0] + 112, ty), (x0 + 22, zy), "data", "data", axesA=thumb, axesB=zoom,
                                       color="#b8bec8", lw=0.5, zorder=0))
    leg = fig.add_axes((left, bottom, width, height * 0.22))
    leg.axis("off")
    leg.set_xlim(0, 100)
    leg.set_ylim(0, 22)
    leg.set_aspect("equal", anchor="W")
    leg.add_patch(Circle((22, 15), 2.6, fc="none", ec=INK, lw=0.6, ls=(0, (1.6, 1.2))))
    leg.add_patch(Circle((22, 15), 0.9, fc=INK, ec="none"))
    leg.text(26, 15, "Typical context", va="center", fontsize=6.8)
    leg.text(6, 5, "Nearer the center = more similar", va="center", fontsize=6.8, color=INK_2)


# ---- (b) glyph legend --------------------------------------------------------------------------------------------
def panel_b(ax):
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-6, 194)
    ax.set_ylim(4, 150)
    y = 143
    ax.text(2, y, "Core = current entity", fontsize=7, fontweight="bold", va="center")
    y -= 14
    for x, core, text in [(10, "money", "Money"), (68, "usd", "US dollar"), (138, "nil", "NIL")]:
        glyph(ax, x, y, core, "stays", s=0.62)
        ax.text(x + 9, y, text, va="center")
    y -= 16
    ax.text(2, y, "Ring = proposed outcome", fontsize=7, fontweight="bold", va="center")
    rows = [(("money", "repair", False, False), "Repair: ring is the new entity"),
            (("money", "held", False, False), "Held back: entity stays"),
            (("usd", "stays", False, True), "Stays as it is"),
            (("money", "repair", True, False), "Suggested for review")]
    for (core, ring, review, faded), text in rows:
        y -= 15
        glyph(ax, 10, y, core, ring, review, faded, s=0.62)
        ax.text(26, y, text, va="center", color=REVIEW_INK if review else INK)
    y -= 17
    ax.text(2, y, "Rim:", fontsize=7, fontweight="bold", va="center")
    ax.add_patch(Rectangle((31, y - 1.6), 11, 3.2, fc=CHANGED, alpha=0.6, ec="none"))
    ax.text(45, y, "repair", va="center")
    ax.add_patch(Rectangle((83, y - 1.6), 11, 3.2, fc=RETAINED_TINT, ec="none"))
    ax.text(97, y, "already target", va="center")


# ---- (c) alluvial diagram (the captured ribbons, other subreddits combined) ----------------------------------------
NIL_CHANGED = "#64748b"
ENTITY = {"target:entity:Q1368": ("Money", MONEY), "target:nil:": ("NIL", "white"), "target:entity:Q4917": ("United States dollar", USD)}
OUTCOME = {"outcome:changed": ("Repair", CHANGED), "outcome:already": ("Already the target", "#94a3b8")}


def panel_c(ax, ribbons):
    """Columns: source group, existing entity, outcome under B, entity in B. Counts come from the captured ribbons; the
    six subreddits other than Economics are combined, as the caption says."""
    flows: dict[tuple[int, str, str, bool], int] = {}
    for r in ribbons:
        _, rest = r["key"].split(":", 1)
        col, pair = rest.split("|", 1)
        changed = pair.endswith("·changed")
        src, dst = pair.removesuffix("·changed").split("→")
        if col == "0" and src != FOCUS:
            src = "others"
        count = int(re.search(r"(\d+)", str(r.get("count", ""))).group(1)) if r.get("count") else None
        flows[(int(col), src, dst, changed)] = flows.get((int(col), src, dst, changed), 0) + (count or 0)
    return flows


def draw_c(ax, flows):
    ax.axis("off")
    total, unit, gap = 25, 3.0, 5.0
    xs = [0, 29, 57, 96]
    bar = 1.3
    columns = [
        [("Economics", FOCUS, "#94a3b8"), ("6 others", "others", "#94a3b8")],
        [("Money", "target:entity:Q1368", MONEY), ("NIL", "target:nil:", "white"), ("US dollar", "target:entity:Q4917", USD)],
        [("Repair", "outcome:changed", CHANGED), ("Already the target", "outcome:already", "#94a3b8")],
        [("US dollar", "target:entity:Q4917", USD)],
    ]
    # node sizes: outflow for columns 0-2, inflow for column 3
    size = {}
    for (col, src, dst, _), n in flows.items():
        size[(col, src)] = size.get((col, src), 0) + n
        if col == 2:
            size[(3, dst)] = size.get((3, dst), 0) + n
    top = total * unit + gap * 2
    nodes = {}
    for c, items in enumerate(columns):
        y = top
        for _, key, _ in items:
            h = size[(c, key)] * unit
            nodes[(c, key)] = [y, y - h]
            y -= h + gap
    out_cur = {k: v[0] for k, v in nodes.items()}
    in_cur = dict(out_cur)
    order = {key: i for items in columns for i, (_, key, _) in enumerate(items)}
    ordered = sorted(flows.items(), key=lambda kv: (kv[0][0], order[kv[0][1]], order[kv[0][2]], kv[0][3]))
    bands = []
    for (col, src, dst, changed), n in ordered:
        h = n * unit
        y0 = out_cur[(col, src)]
        out_cur[(col, src)] -= h
        y1 = in_cur[(col + 1, dst)]
        in_cur[(col + 1, dst)] -= h
        tone = dst if col == 2 else (src if col == 1 else dst)  # the interface colours by the current entity, then the proposed one
        fill = NIL_CHANGED if tone == "target:nil:" else ENTITY[tone][1]
        bands.append((changed, col, y0, y1, h, fill, 0.55 if changed else 0.16))
    for changed, col, y0, y1, h, fill, alpha in sorted(bands, key=lambda b: b[0]):
        x0, x1 = xs[col] + bar, xs[col + 1]
        m = (x0 + x1) / 2
        verts = [(x0, y0), (m, y0), (m, y1), (x1, y1), (x1, y1 - h), (m, y1 - h), (m, y0 - h), (x0, y0 - h), (x0, y0)]
        codes = [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), fc=fill, alpha=alpha, ec="none", zorder=1))
    for c, items in enumerate(columns):
        for label, key, fill in items:
            t0, b0 = nodes[(c, key)]
            ax.add_patch(Rectangle((xs[c], b0), bar, t0 - b0, fc=fill, ec=MUTED if fill == "white" else "none", lw=0.5, zorder=3))
            n = size[(c, key)]
            mid = (t0 + b0) / 2
            thin = [pe.withStroke(linewidth=1.4, foreground="white")]
            t = ax.text(xs[c] + bar + 1.2, mid, label, ha="left", va="center", fontsize=6.8, zorder=4, path_effects=thin)
            ax.annotate(f" {n}", xycoords=t, xy=(1, 0.5), va="center", fontsize=6.8, color="#64748b", zorder=4, path_effects=thin)
    for c, title in enumerate(["Source group", "Existing entity", "Outcome under B", "Entity in B"]):
        ax.text(xs[c], top + 7, title, ha="left", va="center", fontsize=6.8, fontweight="bold", color=INK_2)
    ax.plot([xs[0], 122], [top + 3, top + 3], color="#d4d4d8", lw=0.6)
    ax.set_xlim(-1, 122)
    ax.set_ylim(-6, top + 11)


def main() -> None:
    overlay = ET.parse(SRC / "money-overlay.svg").getroot()
    ribbons = json.loads((SRC / "money-flow-style.json").read_text())
    flow_svg = ET.parse(SRC / "money-flow.svg").getroot()
    counts = {p.get("data-flow-key"): int(p.get("data-count")) for p in flow_svg.iter("path") if p.get("data-flow-key", "").startswith("ribbon:")}
    for r in ribbons:
        r["count"] = counts[r["key"]]
    flows = panel_c(None, ribbons)
    assert sum(n for (c, *_), n in flows.items() if c == 0) == 25 and sum(n for (c, _, _, ch), n in flows.items() if c == 2 and ch) == 22

    fig = plt.figure(figsize=(3.45, 2.75))
    header(fig, 0.02, 0.955, "a", "Context layout", 0.50)
    header(fig, 0.535, 0.955, "b", "Occurrence glyph", 0.99)
    header(fig, 0.02, 0.445, "c", "Alluvial diagram", 0.99)
    panel_a(fig, overlay, (0.0, 0.47, 0.50, 0.44))
    ax_b = fig.add_axes((0.53, 0.47, 0.47, 0.44))
    panel_b(ax_b)
    ax_c = fig.add_axes((0.02, 0.0, 0.97, 0.39))
    draw_c(ax_c, flows)
    # legend for (c), on the header row as in the paper's style
    fig.add_artist(Line2D([0.50, 0.555], [0.445, 0.445], transform=fig.transFigure, color="#64748b", alpha=0.55, lw=3.2, solid_capstyle="butt"))
    fig.text(0.562, 0.445, "Entity change", va="center", fontsize=6.8)
    fig.add_artist(Line2D([0.75, 0.805], [0.445, 0.445], transform=fig.transFigure, color="#64748b", alpha=0.16, lw=3.2, solid_capstyle="butt"))
    fig.text(0.812, 0.445, "Same entity", va="center", fontsize=6.8)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "f5_encoding.pdf")
    fig.savefig(OUT / "f5_encoding.png", dpi=300)
    print(OUT / "f5_encoding.pdf")


if __name__ == "__main__":
    main()
