"""Plot recorded development sweeps and frozen held-out points; never fit/read gold rows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FAMILIES = {
    "support": ("Conservative graph", "#008577"),
    "hybrid_veto": ("Graph + margin veto", "#3875b5"),
    "hybrid_gate": ("Graph + margin gate", "#9862ae"),
    "hybrid_intersection": ("Graph ∩ margin include", "#a96b27"),
}
ALGORITHMS = {
    "margin": ("Existing margin", "#64748b", "s"),
    "graph": ("Original graph", "#c44747", "x"),
    "graph_support": (*FAMILIES["support"], "o"),
    "graph_margin": (*FAMILIES["hybrid_veto"], "+"),
    "graph_margin_gate": (*FAMILIES["hybrid_gate"], "^"),
    "graph_margin_intersection": (*FAMILIES["hybrid_intersection"], "v"),
}


def frontier(rows, y_key, subset, maximize):
    coordinates = sorted(
        {
            (row[subset]["affected_set_recall"], row[subset][y_key])
            for row in rows
            if row[subset][y_key] is not None
        },
        reverse=True,
    )
    kept, best = [], float("-inf") if maximize else float("inf")
    for recall, value in coordinates:
        if (maximize and value > best) or (not maximize and value < best):
            kept.append((100 * recall, 100 * value if "damage" != y_key else value))
            best = value
    return sorted(kept)


def plot(directory, subset):
    sweep = json.loads((directory / "sweep.json").read_text())
    selection = json.loads((directory / "selection.json").read_text())
    held_out = json.loads((directory / "held-out.json").read_text())
    if held_out["selection_key"] != selection["selection_key"]:
        raise ValueError("Held-out report and frozen selection differ")
    fig, axes = plt.subplots(3, 2, figsize=(12, 12), constrained_layout=True)
    metrics = (
        ("affected_set_precision", "Affected-set precision (%)", True),
        ("damage", "Hypothetical damaging repairs", False),
        ("unresolved_fraction", "Unresolved cases (%)", False),
    )
    for i, (key, label, maximize) in enumerate(metrics):
        development, held = axes[i]
        for variant, (name, color) in FAMILIES.items():
            rows = [p for p in sweep["points"] if p["configuration"]["variant"] == variant]
            points = frontier(rows, key, subset, maximize)
            if points:
                x, y = zip(*points, strict=True)
                development.plot(x, y, ".-", color=color, label=name, markersize=4, linewidth=1)
        selected = selection["candidate"]["development_metrics"][subset]
        development.scatter(
            [100 * selected["affected_set_recall"]],
            [selected[key] * (1 if key == "damage" else 100)],
            s=150,
            marker="*",
            color=FAMILIES[selection["candidate"]["configuration"]["variant"]][1],
            edgecolors="black",
            label="Frozen candidate",
            zorder=5,
        )
        for algorithm in ("margin", "graph"):
            row = selection["baseline" if algorithm == "margin" else "graph"][subset]
            name, color, marker = ALGORITHMS[algorithm]
            development.scatter(
                [100 * row["affected_set_recall"]],
                [row[key] * (1 if key == "damage" else 100)],
                color=color,
                marker=marker,
                label=name,
                zorder=4,
            )
        for row in held_out["summaries"]["overall"]:
            name, color, marker = ALGORITHMS[row["algorithm"]]
            m = row[subset]
            held.scatter(
                [100 * m["affected_set_recall"]],
                [m[key] * (1 if key == "damage" else 100)],
                color=color,
                marker=marker,
                label=name,
                s=75 if marker == "+" else 45,
                zorder=4,
            )
        for ax in (development, held):
            ax.set_xlabel("Affected-set recall (%)")
            ax.set_ylabel(label)
            ax.grid(alpha=0.18)
            if key != "damage":
                ax.set_ylim(0, 105)
        if i == 0:
            development.set_title("Development: 1,512 threshold configurations")
            held.set_title("Held-out: frozen points; no threshold sweep")
            development.legend(fontsize=8, loc="lower left")
            held.legend(fontsize=8, loc="lower right")
    cohort = (
        "Teachers excluded (primary selection metric)"
        if subset == "nonteacher"
        else "All cases, including clamped teachers"
    )
    fig.suptitle(
        f"VisRevamp Phase 3.5 — {cohort}\n"
        "Development lines connect nondominated measured configurations, not interpolated guarantees",
        fontsize=12,
    )
    suffix = "" if subset == "all" else "-nonteacher"
    for extension in ("svg", "png", "pdf"):
        destination = directory / f"operating-points{suffix}.{extension}"
        fig.savefig(destination, dpi=180)
        print(destination)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("../docs/benchmarks/phase35"))
    args = parser.parse_args()
    for subset in ("all", "nonteacher"):
        plot(args.directory, subset)


if __name__ == "__main__":
    main()
