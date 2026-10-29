import json
import numpy as np
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
OUT = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase46-backbone")
OUT.mkdir(parents=True, exist_ok=True)
d = json.loads((HERE / "phase46_results.json").read_text())
M = ["poisson_hybrid", "harmony_gnn", "hero_filter"]
LAB = ["poisson_hybrid\n(current)", "HarmonyGNN\n(ICLR 2026)", "HeroFilter\n(NeurIPS 2025)"]
C = ["#64748b", "#0284c7", "#b45309"]
H = d["held_out"]

fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.5))

ax = axes[0]
x = np.arange(3)
ax.bar(x - 0.2, [H[m]["net"] for m in M], 0.38, color=C, label="Net repairs")
ax.set_ylabel("Net beneficial repairs")
ax.set_ylim(1000, 1160)
for i, m in enumerate(M):
    ax.text(i - 0.2, H[m]["net"] + 3, f"{H[m]['net']}", ha="center", fontsize=8.5)
ax2 = ax.twinx()
ax2.bar(x + 0.2, [H[m]["broken"] for m in M], 0.38, color=C, alpha=0.45, hatch="///")
ax2.set_ylabel("Cells broken (hatched)")
ax2.set_ylim(0, 40)
for i, m in enumerate(M):
    ax2.text(i + 0.2, H[m]["broken"] + 0.8, f"{H[m]['broken']}", ha="center", fontsize=8.5)
ax.set_xticks(x); ax.set_xticklabels(LAB, fontsize=8)
ax.set_title("Held-out: more repair, less damage", fontsize=10)

ax = axes[1]
groups = ["heterogeneous", "two_sided", "homogeneous", "one_sided"]
width = 0.26
for j, m in enumerate(M):
    ax.bar(np.arange(len(groups)) + (j - 1) * width,
           [d["strata"][g][m]["recall_recoverable"] for g in groups], width,
           color=C[j], label=LAB[j].replace("\n", " "))
ax.set_xticks(np.arange(len(groups)))
ax.set_xticklabels([g.replace("_", "\n") for g in groups], fontsize=8.5)
ax.set_ylabel("Recall of recoverable cells")
ax.set_title("Where the backbone can matter", fontsize=10)
ax.legend(fontsize=7.4, loc="upper left")
ax.set_ylim(0, 1.05)

ax = axes[2]
pp = d["per_population"]
for j, m in enumerate(M[1:], start=1):
    diff = sorted([p[m] - p["poisson_hybrid"] for p in pp if p[m] != p["poisson_hybrid"]])
    ax.barh(np.arange(len(diff)) + (j - 1) * 20, diff, color=C[j],
            label=f"{LAB[j].split(chr(10))[0]}  ({len(diff)}/368 populations differ)")
ax.axvline(0, color="#0f172a", lw=1)
ax.set_xlabel("Net repair difference vs poisson_hybrid (per population)")
ax.set_yticks([])
ax.set_title("The backbone changes almost nothing", fontsize=10)
ax.legend(fontsize=7.6, loc="lower right")

fig.suptitle("Phase 46: modern graph backbone vs poisson_hybrid, held-out (368 populations), "
             "R1 authorization frozen", fontsize=11)
fig.tight_layout(rect=[0, 0, 1, 0.93])
for ext in ("png", "svg", "pdf"):
    fig.savefig(OUT / f"backbone-comparison.{ext}", dpi=190, bbox_inches="tight")
print("saved figures to", OUT)
