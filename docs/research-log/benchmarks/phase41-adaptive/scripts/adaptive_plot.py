import json
import numpy as np
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
OUT = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase41-adaptive")
OUT.mkdir(parents=True, exist_ok=True)
d = json.loads((HERE / "adaptive_heldout.json").read_text())
K = d["k_values"]
rand, curves, sub = d["random"], d["curves"], d["subsampling"]

rec = {}
for k in K:
    head = curves["oracle"][str(k)] - rand[str(k)]["mean"]
    rec[k] = {n: (curves[n][str(k)] - rand[str(k)]["mean"]) / head
              for n in ("adaptive", "static_phase40", "size_descending")}
print(f"{'k':>3} {'headroom':>9} {'adaptive':>10} {'static':>9} {'size':>8}")
for k in K:
    print(f"{k:>3} {curves['oracle'][str(k)] - rand[str(k)]['mean']:9.1f} "
          f"{rec[k]['adaptive']:10.1%} {rec[k]['static_phase40']:9.1%} {rec[k]['size_descending']:8.1%}")
(HERE / "adaptive_recovery.json").write_text(json.dumps(
    {str(k): v for k, v in rec.items()}, indent=2))

fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4))
ax = axes[0]
budgets = [2 * k for k in K]
ax.fill_between(budgets, [rand[str(k)]["ci95"][0] for k in K],
                [rand[str(k)]["ci95"][1] for k in K], color="#94a3b8", alpha=0.25,
                label="Random, 95% of 2000 permutations")
ax.plot(budgets, [rand[str(k)]["mean"] for k in K], color="#64748b", lw=1.4, label="Random, mean")
for name, label, colour, style, marker in (
        ("oracle", "Oracle selection (ceiling)", "#0f172a", "--", "o"),
        ("adaptive", "Adaptive (feedback-conditioned)", "#dc2626", "-", "D"),
        ("static_phase40", "Static Phase 40 selector", "#0284c7", "-", "o"),
        ("size_descending", "Population size, descending", "#059669", "-", "^")):
    ax.plot(budgets, [curves[name][str(k)] for k in K], color=colour, ls=style,
            marker=marker, ms=4.5, lw=1.8, label=label)
ax.set_xlabel("Reviewer budget (judgments; 2 per population opened)")
ax.set_ylabel("Cumulative net repair yield (cells)")
ax.set_title("Held-out, frozen policies")
ax.legend(fontsize=7.6, loc="upper left", framealpha=0.95)
ax.grid(alpha=0.25, lw=0.6)

ax = axes[1]
diffs = [sub[str(k)]["mean_diff"] for k in K]
colours = ["#16a34a" if v > 0 else "#dc2626" for v in diffs]
bars = ax.bar([str(k) for k in K], diffs, color=colours, alpha=0.85, width=0.6)
ax.axhline(0, color="#0f172a", lw=1.0)
for k, bar, v in zip(K, bars, diffs):
    s = sub[str(k)]
    ax.text(bar.get_x() + bar.get_width() / 2,
            v + (0.9 if v >= 0 else -1.9),
            f"{s['better']}↑ / {s['worse']}↓", ha="center", fontsize=7.4,
            color="#0f172a")
ax.set_xlabel("Populations opened (k)")
ax.set_ylabel("Adaptive − static, net cells (paired)")
ax.set_title("Paired difference over 500 subsamples of held-out")
ax.grid(alpha=0.25, lw=0.6, axis="y")
fig.suptitle("Does reviewer feedback improve where the next judgment goes? "
             "Held-out, 1105 populations", fontsize=10.5)
fig.tight_layout(rect=[0, 0, 1, 0.94])
for ext in ("png", "svg", "pdf"):
    fig.savefig(OUT / f"adaptive-curves.{ext}", dpi=190, bbox_inches="tight")
print("saved figures to", OUT)
