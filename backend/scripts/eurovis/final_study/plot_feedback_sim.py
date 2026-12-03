"""Figure 5 (paper Sec. 6.2): effects of corrective feedback on Reddit EL, from the recorded LLM-judge simulation.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/plot_feedback_sim.py [--out DIR]

Reads only recorded summaries (llm-judge/summary/oracle_curves_llm_judge.json and oracle_explore_llm_judge.json);
no number is typed in. Panel A is a before->after dumbbell per strategy (start agreement -> agreement after the last
budget, with the 95% convention-cluster bootstrap interval). Panel B splits every propagated change, pooled over the
review orders, into broke (agreeing -> disagreeing), fixed (disagreeing -> agreeing) and neither.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SUMMARY = ROOT / "evaluation/eurovis/final-study/llm-judge/summary"

INK, MUTED, FAINT, GRID, LINK = "#191919", "#666666", "#9c9c9c", "#e6e6e6", "#cfcfcf"
BROKE, NEITHER, FIXED = "#ec4647", "#d9d9d9", "#257de0"  # diverging pair (red <-> blue) with a neutral gray middle


def fmt(x: float) -> str:
    return f"{x:.3f}".lstrip("0")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "evaluation/eurovis/final-study/figures")
    args = parser.parse_args()

    curves = json.loads((SUMMARY / "oracle_curves_llm_judge.json").read_text())
    explore = json.loads((SUMMARY / "oracle_explore_llm_judge.json").read_text())
    boot = curves["convention_bootstrap"]
    boot_b0 = boot["secondary_from_B0"]
    budget = boot["budgets"][-1]
    n_occ = curves["conditions"]["S1"]["denominator_decidable"]
    orders = curves["conditions"]["S1"]["seeds"]

    def row(label: str, curve: dict, exploratory: bool = False) -> dict:
        return {"label": label, "start": curve["mean"][0], "end": curve["mean"][-1], "ci": curve["ci95"][-1],
                "exploratory": exploratory}

    groups = [
        ("Starting from ConVera", [
            row("Instance-only", boot["curves"]["S1"]),
            row("Fixed-scope propagation", boot["curves"]["S2"]),
            row("Post hoc refinement*", explore["convention_bootstrap"]["curves"]["S3_explore"], exploratory=True),
        ]),
        ("Starting from ReFinED", [
            row("Instance-only", boot_b0["curves"]["S1_from_B0"]),
            row("Fixed-scope propagation", boot_b0["curves"]["S2_from_B0"]),
        ]),
    ]
    convera_start = groups[0][1][0]["start"]

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.transforms import blended_transform_factory

    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"],
                         "font.size": 7, "axes.edgecolor": FAINT, "xtick.color": MUTED, "pdf.fonttype": 42})
    fig = plt.figure(figsize=(3.45, 3.75), dpi=300)
    gs = fig.add_gridspec(2, 1, height_ratios=[3.2, 1.2], hspace=0.9, left=0.345, right=0.765, top=0.85, bottom=0.09)
    ax, bx = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    fig_x = blended_transform_factory(fig.transFigure, ax.transData)

    # ---------------------------------------------------------------- A: before -> after, per strategy
    y, ticks, labels = 0.0, [], []
    for title, rows in groups:
        ax.text(0.03, y, f"{title} (before: {fmt(rows[0]['start'])})", transform=fig_x, ha="left", va="center",
                fontsize=6.8, fontweight="bold", color=INK)
        y += 1
        for r in rows:
            ax.plot([r["start"], r["end"]], [y, y], color=LINK, linewidth=1.8, solid_capstyle="round", zorder=1)
            ax.plot(r["start"], y, "o", markersize=4.2, markerfacecolor="white", markeredgecolor=MUTED,
                    markeredgewidth=0.9, zorder=3)
            ax.plot(r["ci"], [y, y], color=INK, linewidth=0.9, zorder=2)
            for edge in r["ci"]:
                ax.plot([edge, edge], [y - 0.17, y + 0.17], color=INK, linewidth=0.9, zorder=2)
            ax.plot(r["end"], y, "D" if r["exploratory"] else "o", markersize=4.8 if r["exploratory"] else 5.5,
                    markerfacecolor="white" if r["exploratory"] else INK, markeredgecolor=INK, markeredgewidth=1.0,
                    zorder=4)
            ax.text(1.03, y, f"{fmt(r['end'])} [{fmt(r['ci'][0])}, {fmt(r['ci'][1])}]",
                    transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=6.2, color=INK)
            ticks.append(y)
            labels.append(r["label"])
            y += 1
        y += 0.35
    ax.axvline(convera_start, color=FAINT, linewidth=0.8, linestyle=(0, (2, 2)), zorder=0)
    ax.text(1.03, 0, "After [95% CI]", transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=6.2,
            color=MUTED)
    ax.set_yticks(ticks, labels, fontsize=6.6, color=INK)
    ax.tick_params(axis="y", length=0, pad=4)
    ax.set_ylim(y - 0.6, -0.6)
    ax.set_xlim(0.45, 0.95)
    ax.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9], [".5", ".6", ".7", ".8", ".9"])
    ax.tick_params(axis="x", labelsize=6.5, length=2)
    ax.grid(axis="x", color=GRID, linewidth=0.5, zorder=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_xlabel(f"Agreement with convention reference (share of {n_occ} occurrences)", fontsize=6.6, color=INK,
                  labelpad=3)
    fig.legend(handles=[
        Line2D([], [], marker="o", linestyle="", markerfacecolor="white", markeredgecolor=MUTED, markersize=4.2,
               label="before feedback"),
        Line2D([], [], marker="o", linestyle="", color=INK, markersize=5, label=f"after {budget} judgments"),
        Line2D([], [], color=FAINT, linewidth=0.8, linestyle=(0, (2, 2)), label="ConVera before feedback"),
    ], loc="lower left", bbox_to_anchor=(0.02, ax.get_position().y1 + 0.012), ncol=3, frameon=False, fontsize=6.2,
        handletextpad=0.25, columnspacing=0.8, handlelength=1.4)
    a_top = ax.get_position().y1 + 0.085
    fig.text(0.02, a_top, "A", fontsize=9, fontweight="bold", color=INK, va="center")
    fig.text(0.075, a_top, "Corrective feedback raises agreement; propagation adds little", fontsize=7.4,
             fontweight="bold", color=INK, va="center")

    # ---------------------------------------------------------------- B: what propagation did
    bars = [("From ConVera", curves["conditions"]["S2"]), ("From ReFinED", curves["conditions"]["S2_from_B0"])]
    for i, (_, c) in enumerate(bars):
        n, broke, fixed = c["propagated_changes"], c["harmful_propagated"], c["beneficial_propagated"]
        left = 0.0
        for count, color, text_color in ((broke, BROKE, "white"), (n - broke - fixed, NEITHER, INK),
                                         (fixed, FIXED, "white")):
            share = count / n
            bx.barh(i, share - 0.005, left=left + 0.0025, height=0.64, color=color, linewidth=0)
            bx.text(left + share / 2, i, f"{count:,}\n{share:.0%}", ha="center", va="center", fontsize=5.9,
                    color=text_color, linespacing=0.95)
            left += share
        bx.text(1.03, i, f"n = {n:,}", transform=bx.get_yaxis_transform(), ha="left", va="center", fontsize=6.2,
                color=INK)
    bx.set_yticks(range(len(bars)), [b[0] for b in bars], fontsize=6.6, color=INK)
    bx.tick_params(axis="y", length=0, pad=4)
    bx.set_ylim(len(bars) - 0.45, -0.5)
    bx.set_xlim(0, 1)
    bx.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    bx.tick_params(axis="x", labelsize=6.5, length=2)
    for side in ("top", "right", "left"):
        bx.spines[side].set_visible(False)
    bx.set_xlabel(f"Share of propagated changes (pooled over {orders} review orders)", fontsize=6.6, color=INK,
                  labelpad=3)
    fig.legend(handles=[Patch(color=BROKE, label="broke a correct link"), Patch(color=NEITHER, label="neither"),
                        Patch(color=FIXED, label="fixed a wrong link")],
               loc="lower left", bbox_to_anchor=(0.02, bx.get_position().y1 + 0.008), ncol=3, frameon=False,
               fontsize=6.2, handlelength=1.0, handletextpad=0.35, columnspacing=0.9)
    b_top = bx.get_position().y1 + 0.075
    fig.text(0.02, b_top, "B", fontsize=9, fontweight="bold", color=INK, va="center")
    fig.text(0.075, b_top, "From ConVera, propagation broke more links than it fixed", fontsize=7.4,
             fontweight="bold", color=INK, va="center")

    args.out.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(args.out / f"feedback_sim.{ext}")
    print("wrote", args.out / "feedback_sim.png")


if __name__ == "__main__":
    main()
