"""Figure 1: final annotation accuracy versus the number of oracle judgments (6.2), from summary/oracle_curves.json.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/plot_fig1.py

Draws ONLY measured simulation output. While the simulation is blocked (no resolved independent references) it draws
nothing and says so. Lines: S1 instance-only, S2 fixed-scope propagation, S3 Convera refinement (primary start = B2);
band: 2.5-97.5 percentile across the predeclared seeds (selection-order variability); the caption carries the
denominator. Palette: the dataviz skill's validated default categorical slots 1-3; identity is also carried by line
style and direct labels (not colour alone).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[3])]
from fs_common import STUDY, SUMMARY  # noqa: E402

SERIES = [("S3", "Convera refinement", "#2a78d6", "-"), ("S2", "Fixed-scope propagation", "#eb6834", "--"), ("S1", "Instance-only", "#1baf7a", ":")]


def main() -> None:
    path = SUMMARY / "oracle_curves.json"
    if not path.is_file():
        print("BLOCKED: no simulation output (summary/oracle_status.json); Figure 1 is not drawn")
        return
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = json.loads(path.read_text())
    fig, ax = plt.subplots(figsize=(3.4, 2.4), dpi=300)
    for key, name, color, style in SERIES:
        c = data["conditions"].get(key)
        if not c:
            continue
        budgets, mean = c["budgets"], c["accuracy_mean_by_budget"]
        by_seed = list(zip(*c["accuracy_by_seed"], strict=True))
        lo = [sorted(v)[int(0.025 * (len(v) - 1))] for v in by_seed]
        hi = [sorted(v)[int(round(0.975 * (len(v) - 1)))] for v in by_seed]
        ax.fill_between(budgets, lo, hi, color=color, alpha=0.15, linewidth=0)
        ax.plot(budgets, mean, style, color=color, linewidth=1.6, marker="o", markersize=3, label=name)
        ax.annotate(name, (budgets[-1], mean[-1]), xytext=(4, 0), textcoords="offset points", fontsize=6, color="#3d3d3a", va="center")
    ax.set_xlabel("Oracle judgments", fontsize=7)
    ax.set_ylabel("Final annotation accuracy", fontsize=7)
    ax.tick_params(labelsize=6, length=2, color="#c3c2b7")
    ax.grid(axis="y", color="#e8e7e1", linewidth=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(fontsize=6, frameon=False, loc="lower right")
    n = next(iter(data["conditions"].values()))["denominator_decidable"]
    ax.set_title(f"n = {n} adjudicated text occurrences, {next(iter(data['conditions'].values()))['seeds']} seeds", fontsize=6, color="#5f5e5a")
    out = STUDY / "figures"
    out.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(out / "fig1_accuracy_vs_budget.pdf")
    fig.savefig(out / "fig1_accuracy_vs_budget.png")
    print("wrote", out / "fig1_accuracy_vs_budget.pdf")


if __name__ == "__main__":
    main()
