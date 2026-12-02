"""Figures and summary numbers for the ConVera formative usability evaluation.

Real data (the only mode whose output may go in the paper):

    python analyze.py
        reads ConVera_usability_study_data.xlsx and writes
        figures/fig_us_tasks.{pdf,png}, figures/fig_us_sus.{pdf,png}, figures/fig_us_ratings.{pdf,png}
        and summary.md (every number the results section needs).

Layout preview before any session has been run:

    python analyze.py --placeholder
        draws the same figures from *uniform random* values. Each figure carries a large
        "PLACEHOLDER - NOT STUDY DATA" watermark, the files go to figures/placeholder/ with a
        _PLACEHOLDER suffix, and no summary numbers are written. Use it only to settle layout,
        size and captions.

Only the standard library, numpy and matplotlib are needed (the .xlsx is read directly, without openpyxl).
"""

from __future__ import annotations

import argparse
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile
from datetime import time as dtime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
WORKBOOK = HERE / "ConVera_usability_study_data.xlsx"
TASKS = ["T1", "T2", "T3", "T4", "T5"]
TASK_NAMES = {
    "T1": "T1 State intent",
    "T2": "T2 Explore consequences",
    "T3": "T3 Challenge a repair",
    "T4": "T4 Compare fixes",
    "T5": "T5 Authorize and check",
}
RATING_TEXT = {
    "R1": "Could tell one-mention from convention-wide fixes",
    "R2": "Knew which other mentions a fix would change",
    "R3": "Diagnosis helped choose a fix",
    "R4": "Context layout showed similar usages",
    "R5": "Proposed-entity layout + flow showed outcomes",
    "R6": "Source text (View 2) helped judge repairs",
    "R7": "Felt in control of changes",
    "R8": "Would trust a previewed, authorized refinement",
}
OUTCOMES = ["Success", "Partial", "Fail"]

# Palette: reference instance from the dataviz skill (light mode, print).
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"
BLUE = "#257de0"
# Ordinal outcome ramp (one hue, dark = better), plus neutral for fail.
OUTCOME_COLORS = {"Success": "#1b64be", "Partial": "#84b9f3", "Fail": "#d9d9d9"}
# Diverging 7-point Likert: red arm, gray midpoint, blue arm.
LIKERT7 = ["#b8292b", "#ec4647", "#f5a3a3", "#efefef", "#9dc8f7", "#519ced", "#1b64be"]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 7.5,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "axes.titlesize": 8,
    "axes.titlecolor": INK,
    "axes.titleweight": "bold",
    "xtick.color": INK2,
    "ytick.color": INK2,
    "text.color": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,  # embed TrueType, no Type 3 fonts (PCS / EuroVis requirement)
    "ps.fonttype": 42,
    "savefig.dpi": 300,
})


# --------------------------------------------------------------------------- xlsx reading

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_workbook(path: Path) -> dict[str, list[dict[str, object]]]:
    """Return {sheet name: [ {header: value} per data row ]}, headers from row 1."""
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si"):
                shared.append("".join(t.text or "" for t in si.iter(NS + "t")))
        rels = {
            r.get("Id"): r.get("Target")
            for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        }
        out: dict[str, list[dict[str, object]]] = {}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet"):
            target = rels[sheet.get(RNS + "id")].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            rows: list[list[object]] = []
            for row in ET.fromstring(z.read(target)).iter(NS + "row"):
                cells: dict[int, object] = {}
                for c in row.findall(NS + "c"):
                    kind = c.get("t")
                    v = c.find(NS + "v")
                    if kind == "inlineStr":
                        val: object = "".join(t.text or "" for t in c.iter(NS + "t"))
                    elif v is None or v.text is None:  # empty, or a formula with no cached value
                        continue
                    elif kind == "s":
                        val = shared[int(v.text)]
                    elif kind in ("str", "e"):
                        val = v.text or ""
                    elif kind == "b":
                        val = v.text == "1"
                    else:
                        val = float(v.text)
                    cells[_col_index(c.get("r"))] = val
                if cells:
                    rows.append([cells.get(i) for i in range(max(cells) + 1)])
            if not rows:
                out[sheet.get("name")] = []
                continue
            header = [str(h).strip() if h is not None else "" for h in rows[0]]
            records = []
            for r in rows[1:]:
                r = r + [None] * (len(header) - len(r))
                records.append({h: r[i] for i, h in enumerate(header) if h})
            out[sheet.get("name")] = records
        return out


def _is_participant(pid: object) -> bool:
    return isinstance(pid, str) and re.fullmatch(r"P\d{2}", pid.strip()) is not None


def _num(v: object) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _clock_minutes(v: object) -> float | None:
    """Excel stores clock times as a day fraction; accept 'hh:mm[:ss]' text too."""
    if isinstance(v, float):
        return v * 1440
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*", v)
        if m:
            t = dtime(int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
            return t.hour * 60 + t.minute + t.second / 60
    return None


def find(record: dict[str, object], prefix: str) -> object:
    for k, v in record.items():
        if k.startswith(prefix):
            return v
    return None


def load_real() -> dict:
    wb = read_workbook(WORKBOOK)
    tasks = []
    for r in wb["Task Log"]:
        pid, outcome = r.get("Participant ID"), find(r, "Outcome")
        if not _is_participant(pid) or outcome not in OUTCOMES:
            continue
        start, end = _clock_minutes(find(r, "Start")), _clock_minutes(find(r, "End"))
        tasks.append({
            "pid": pid.strip(),
            "task": str(r.get("Task ID")).strip(),
            "outcome": outcome,
            "time": (end - start) if start is not None and end is not None else None,
            "errors": _num(find(r, "Errors")),
            "hints": _num(find(r, "Hints")),
            "seq": _num(find(r, "SEQ")),
            "conf": _num(find(r, "Confidence")),
        })
    sus = {}
    for r in wb["SUS"]:
        pid = r.get("Participant ID")
        items = [_num(r.get(f"Q{i}")) for i in range(1, 11)]
        if _is_participant(pid) and all(x is not None for x in items):
            sus[pid.strip()] = items
    ratings = {}
    for r in wb["Ratings"]:
        pid = r.get("Participant ID")
        items = [_num(r.get(f"R{i}")) for i in range(1, 9)]
        if _is_participant(pid) and all(x is not None for x in items):
            ratings[pid.strip()] = items
    participants = [
        r for r in wb["Participants"]
        if _is_participant(r.get("Participant ID")) and find(r, "Role") not in (None, "")
    ]
    issues = [
        r for r in wb["Issues"]
        if isinstance(r.get("Issue ID"), str) and re.fullmatch(r"I\d{2}", r["Issue ID"].strip())
        and find(r, "What happened") not in (None, "")
    ]
    return {"tasks": tasks, "sus": sus, "ratings": ratings,
            "participants": participants, "issues": issues, "placeholder": False}


def load_placeholder(n: int, seed: int) -> dict:
    """Uniform random values in each measure's range. Deliberately not shaped like any result."""
    rng = np.random.default_rng(seed)
    pids = [f"P{i:02d}" for i in range(1, n + 1)]
    tasks = [
        {"pid": p, "task": t, "outcome": OUTCOMES[rng.integers(0, 3)],
         "time": float(rng.uniform(1, 10)), "errors": float(rng.integers(0, 4)),
         "hints": float(rng.integers(0, 3)), "seq": float(rng.integers(1, 8)),
         "conf": float(rng.integers(1, 8))}
        for p in pids for t in TASKS
    ]
    sus = {p: [float(x) for x in rng.integers(1, 6, 10)] for p in pids}
    ratings = {p: [float(x) for x in rng.integers(1, 8, 8)] for p in pids}
    return {"tasks": tasks, "sus": sus, "ratings": ratings,
            "participants": [], "issues": [], "placeholder": True}


# --------------------------------------------------------------------------- scoring

def sus_score(items: list[float]) -> float:
    odd = sum(items[i] - 1 for i in range(0, 10, 2))
    even = sum(5 - items[i] for i in range(1, 10, 2))
    return (odd + even) * 2.5


# --------------------------------------------------------------------------- figures

def watermark(fig, on: bool) -> None:
    if on:
        size = 3.6 * fig.get_figwidth()  # scale with the figure so it never sets the bounding box
        t = fig.text(0.5, 0.5, "PLACEHOLDER - NOT STUDY DATA", ha="center", va="center",
                     rotation=12, fontsize=size, fontweight="bold", color="#ec4647", alpha=0.35,
                     zorder=1000)
        t.set_in_layout(False)


def _grid(ax, axis: str = "x") -> None:
    ax.grid(axis=axis, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def fig_tasks(d: dict, outdir: Path, suffix: str) -> None:
    rows = list(reversed(TASKS))
    y = np.arange(len(rows))
    fig, axes = plt.subplots(1, 4, figsize=(7.0, 1.9), sharey=True,
                             gridspec_kw={"width_ratios": [1.3, 1, 1, 1], "wspace": 0.2})
    n_part = len({t["pid"] for t in d["tasks"]})

    # (a) outcome counts, stacked
    ax = axes[0]
    left = np.zeros(len(rows))
    for oc in OUTCOMES:
        counts = np.array([sum(1 for t in d["tasks"] if t["task"] == k and t["outcome"] == oc)
                           for k in rows], dtype=float)
        ax.barh(y, counts, left=left, height=0.62, color=OUTCOME_COLORS[oc],
                edgecolor=SURFACE, linewidth=1.0, label=oc)
        left += counts
    ax.set_xlim(0, max(n_part, 1))
    ax.set_xlabel("participants")
    ax.set_title("(a) Outcome", loc="left")
    ax.set_yticks(y, [TASK_NAMES[k] for k in rows])
    ax.tick_params(axis="y", length=0)
    ax.legend(ncol=3, frameon=False, fontsize=6.5, loc="upper left",
              bbox_to_anchor=(0, -0.28), handlelength=1, columnspacing=0.8)
    _grid(ax)

    # (b)-(d) per-participant dots + mean tick
    panels = [("time", "(b) Time (min)", None), ("seq", "(c) Ease, SEQ (1-7)", (0.5, 7.5)),
              ("conf", "(d) Confidence (1-7)", (0.5, 7.5))]
    for ax, (key, title, lim) in zip(axes[1:], panels):
        for i, k in enumerate(rows):
            vals = [t[key] for t in d["tasks"] if t["task"] == k and t[key] is not None]
            if not vals:
                continue
            jitter = (np.arange(len(vals)) - (len(vals) - 1) / 2) * 0.07
            ax.scatter(vals, i + jitter, s=14, color=BLUE, alpha=0.75,
                       edgecolors=SURFACE, linewidths=0.6, zorder=3)
            m = statistics.mean(vals)
            ax.plot([m, m], [i - 0.32, i + 0.32], color=INK, linewidth=1.6, zorder=4)
        if lim:
            ax.set_xlim(*lim)
            ax.set_xticks(range(1, 8))
        else:
            ax.set_xlim(left=0)
        ax.set_title(title, loc="left")
        ax.tick_params(axis="y", length=0)
        _grid(ax)
    axes[-1].text(1.0, -0.42, "dots: participants · bar: mean", transform=axes[-1].transAxes,
                  ha="right", va="top", fontsize=6.5, color=INK2)
    watermark(fig, d["placeholder"])
    save(fig, outdir, "fig_us_tasks", suffix)


def fig_sus(d: dict, outdir: Path, suffix: str) -> None:
    scores = sorted(sus_score(v) for v in d["sus"].values())
    fig, ax = plt.subplots(figsize=(3.4, 0.95))
    # Reference: Bangor et al. (2009) adjective anchors and the ~68 average (Sauro 2011).
    for x, lab in [(51.6, "OK"), (71.4, "Good"), (85.5, "Excellent")]:
        ax.axvline(x, color=AXIS, linewidth=0.6, linestyle=(0, (2, 2)), zorder=1)
        ax.text(x, 1.32, lab, ha="center", va="bottom", fontsize=6, color=INK2)
    ax.axvline(68, color=INK2, linewidth=0.8, zorder=1)
    ax.text(67, 0.02, "avg. 68 ", ha="right", va="bottom", fontsize=6, color=INK2)
    if scores:
        jitter = (np.arange(len(scores)) % 3 - 1) * 0.18
        ax.scatter(scores, 0.5 + jitter, s=20, color=BLUE, edgecolors=SURFACE,
                   linewidths=0.6, zorder=3)
        m = statistics.mean(scores)
        ax.plot([m, m], [0.05, 0.95], color=INK, linewidth=1.8, zorder=4)
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.1, 1.3)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("SUS score (0-100); dots: participants, bar: mean")
    watermark(fig, d["placeholder"])
    save(fig, outdir, "fig_us_sus", suffix)


def fig_ratings(d: dict, outdir: Path, suffix: str) -> None:
    keys = [f"R{i}" for i in range(1, 9)]
    data = np.array(list(d["ratings"].values())) if d["ratings"] else np.zeros((0, 8))
    n = max(len(data), 1)
    fig, ax = plt.subplots(figsize=(7.0, 2.3))
    rows = list(reversed(range(8)))
    for yi, j in enumerate(rows):
        col = data[:, j] if len(data) else np.array([])
        counts = [(col == lvl).sum() / n * 100 for lvl in range(1, 8)]
        # centre the neutral (4) segment on zero
        start = -(sum(counts[:3]) + counts[3] / 2)
        for lvl, c in enumerate(counts):
            if c > 0:
                ax.barh(yi, c, left=start, height=0.66, color=LIKERT7[lvl],
                        edgecolor=SURFACE, linewidth=1.0)
            start += c
        if len(col):
            ax.text(104, yi, f"{np.median(col):g}", va="center", ha="left", fontsize=7, color=INK)
    ax.text(104, 8.0, "median", va="center", ha="left", fontsize=6.5, color=INK2)
    ax.axvline(0, color=INK2, linewidth=0.8)
    ax.set_yticks(range(8), [f"{keys[j]}  {RATING_TEXT[keys[j]]}" for j in rows])
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(-100, 100)
    ax.set_xticks([-100, -50, 0, 50, 100], ["100%", "50%", "0", "50%", "100%"])
    ax.set_xlabel("share of participants   (disagree  <-  neutral  ->  agree)")
    _grid(ax)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in LIKERT7]
    ax.legend(handles, ["1 strongly disagree", "2", "3", "4 neutral", "5", "6", "7 strongly agree"],
              ncol=7, frameon=False, fontsize=6.5, loc="upper center",
              bbox_to_anchor=(0.5, -0.22), handlelength=1, columnspacing=0.9)
    watermark(fig, d["placeholder"])
    save(fig, outdir, "fig_us_ratings", suffix)


def save(fig, outdir: Path, name: str, suffix: str) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(outdir / f"{name}{suffix}.{ext}", bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    print("wrote", outdir / f"{name}{suffix}.pdf")


# --------------------------------------------------------------------------- summary (real data only)

def _fmt(vals: list[float], digits: int = 1) -> str:
    if not vals:
        return "-"
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
    return f"{m:.{digits}f} (SD {sd:.{digits}f}, median {statistics.median(vals):g}, " \
           f"range {min(vals):g}-{max(vals):g})"


def _col(ts: list[dict], key: str) -> list[float]:
    return [t[key] for t in ts if t[key] is not None]


def write_summary(d: dict, path: Path) -> None:
    pids = sorted({t["pid"] for t in d["tasks"]})
    lines = ["# Usability evaluation: summary numbers", "",
             "Generated by `analyze.py` from `ConVera_usability_study_data.xlsx`. Do not edit by hand.", "",
             f"- Participants with task data: {len(pids)} ({', '.join(pids) or 'none'})",
             f"- Participants rows with background filled: {len(d['participants'])}",
             f"- SUS complete: {len(d['sus'])} · Ratings complete: {len(d['ratings'])}", "",
             "## Tasks", "",
             "| Task | n | Success | Partial | Fail | Completion score | Time, min | SEQ | Confidence | Hints |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for k in TASKS:
        ts = [t for t in d["tasks"] if t["task"] == k]
        c = {oc: sum(1 for t in ts if t["outcome"] == oc) for oc in OUTCOMES}
        score = (c["Success"] + 0.5 * c["Partial"]) / len(ts) if ts else 0
        lines.append(
            f"| {TASK_NAMES[k]} | {len(ts)} | {c['Success']} | {c['Partial']} | {c['Fail']} | "
            f"{score:.2f} | {_fmt(_col(ts, 'time'))} | {_fmt(_col(ts, 'seq'))} | {_fmt(_col(ts, 'conf'))} | "
            f"{sum(_col(ts, 'hints')):g} total |")
    scores = [sus_score(v) for v in d["sus"].values()]
    lines += ["", "## SUS", "",
              f"- Score: {_fmt(scores)}",
              "- Per participant: " + ", ".join(f"{p} {sus_score(v):g}" for p, v in sorted(d["sus"].items())),
              "", "## ConVera ratings (1-7)", "",
              "| Item | Statement | Median | Mean | Agree (5-7) | Disagree (1-3) |", "|---|---|---|---|---|---|"]
    for j in range(8):
        col = [v[j] for v in d["ratings"].values()]
        if col:
            lines.append(f"| R{j + 1} | {RATING_TEXT[f'R{j + 1}']} | {statistics.median(col):g} | "
                         f"{statistics.mean(col):.1f} | {sum(x >= 5 for x in col)}/{len(col)} | "
                         f"{sum(x <= 3 for x in col)}/{len(col)} |")
    sev = {}
    for r in d["issues"]:
        s = _num(find(r, "Severity"))
        sev[s] = sev.get(s, 0) + 1
    lines += ["", "## Issues", "", f"- Logged: {len(d['issues'])}",
              "- By severity: " + (", ".join(f"{int(s) if s is not None else 'unrated'}: {n}"
                                             for s, n in sorted(sev.items(), key=lambda x: (x[0] is None, x[0])))
                                   or "none")]
    path.write_text("\n".join(lines) + "\n")
    print("wrote", path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--placeholder", action="store_true",
                    help="random, watermarked layout preview; writes no summary numbers")
    ap.add_argument("--n", type=int, default=6, help="participants in placeholder mode")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    if args.placeholder:
        d = load_placeholder(args.n, args.seed)
        outdir, suffix = HERE / "figures" / "placeholder", "_PLACEHOLDER"
    else:
        d = load_real()
        if not d["tasks"]:
            raise SystemExit("No completed task rows in the workbook yet (Task Log needs P01.. rows with an "
                             "Outcome). For a layout preview run: python analyze.py --placeholder")
        outdir, suffix = HERE / "figures", ""
    fig_tasks(d, outdir, suffix)
    fig_sus(d, outdir, suffix)
    fig_ratings(d, outdir, suffix)
    if not d["placeholder"]:
        write_summary(d, HERE / "summary.md")


if __name__ == "__main__":
    main()
