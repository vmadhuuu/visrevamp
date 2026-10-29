import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
OUT = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase37-selector")
d = json.loads((HERE / "selector_final.json").read_text())
K = [1, 2, 3, 5, 10, 15, 25]
budgets = [2 * k for k in K]
rand = d["random"]

fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4))
series = [
    ("oracle_ceiling", "Oracle selection (ceiling)", "#0f172a", "--", "o"),
    ("learned_selector", "Learned selector (frozen)", "#0284c7", "-", "o"),
    ("simple_frozen_on_development(n_headers desc)", "Simple rule frozen on development", "#7c3aed", "-", "s"),
    ("size_descending", "Population size, descending", "#059669", "-", "^"),
    ("grasp_unsafe_first", "GRASP propagation risk", "#b45309", "-", "v"),
]
for ax, kk, title in ((axes[0], K, "All budgets"), (axes[1], [1, 2, 3, 5], "Low-budget regime")):
    bb = [2 * k for k in kk]
    lo = [rand[str(k)]["ci95"][0] for k in kk]
    hi = [rand[str(k)]["ci95"][1] for k in kk]
    ax.fill_between(bb, lo, hi, color="#94a3b8", alpha=0.25,
                    label="Random order, 95% of 2000 permutations")
    ax.plot(bb, [rand[str(k)]["mean"] for k in kk], color="#64748b", lw=1.4, label="Random order, mean")
    for key, label, colour, style, marker in series:
        ax.plot(bb, [d["curves"][key][str(k)] for k in kk], color=colour, ls=style,
                marker=marker, ms=4.5, lw=1.8, label=label)
    ax.set_xlabel("Reviewer budget (judgments; 2 per population opened)")
    ax.set_ylabel("Cumulative net repair yield (cells)")
    ax.set_title(title)
    ax.grid(alpha=0.25, lw=0.6)
axes[1].axvspan(6, 10, color="#fbbf24", alpha=0.13, zorder=0)
axes[1].text(8, axes[1].get_ylim()[1] * 0.93, "3–5 opportunities", ha="center",
             fontsize=8.5, color="#92400e")
axes[0].legend(fontsize=7.6, loc="upper left", framealpha=0.95)
fig.suptitle("Pre-review population selection on held-out populations (n=1105), "
             "no gold used as a feature", fontsize=10.5)
fig.tight_layout(rect=[0, 0, 1, 0.94])
for ext in ("png", "svg", "pdf"):
    fig.savefig(OUT / f"selector-curves.{ext}", dpi=190, bbox_inches="tight")
print("saved figures to", OUT)
