import json
import numpy as np
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
OUT = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase44-teaching")
OUT.mkdir(parents=True, exist_ok=True)
d = json.loads((HERE / "phase44_held_out.json").read_text())
conf = json.loads((HERE / "phase44_r1_confirmation.json").read_text())
P, BUD = d["policies"], ["2", "3", "5"]
ORDER = ["oracle", "teach_next", "uherding", "maxherding", "hash_order", "random",
         "uncertainty_only"]
ORDER = [p for p in ORDER if p in P]
COLOUR = {"oracle": "#0f172a", "teach_next": "#0284c7", "uherding": "#dc2626",
          "maxherding": "#f97316", "hash_order": "#64748b", "random": "#94a3b8",
          "uncertainty_only": "#7c3aed", "confirmatory": "#059669"}

fig, axes = plt.subplots(2, 2, figsize=(12.6, 8.8))
ax = axes[0, 0]
x = [2, 3, 5]
for p in ORDER:
    ax.plot(x, [P[p][b]["net"] for b in BUD], marker="o", ms=5, lw=1.9,
            color=COLOUR[p], ls="--" if p == "oracle" else "-",
            label=p.replace("_", " "))
ax.set_xlabel("Reviewer judgments per session")
ax.set_ylabel("Net beneficial repairs (held-out)")
ax.set_title("Acquisition policies at small budgets", fontsize=10)
ax.set_xticks(x)
ax.legend(fontsize=7.4, loc="center right")
ax.grid(alpha=0.25, lw=0.6)

ax = axes[0, 1]
for p in ORDER:
    ax.plot(x, [P[p][b]["f1"] for b in BUD], marker="o", ms=5, lw=1.9, color=COLOUR[p],
            ls="--" if p == "oracle" else "-")
ax.axhline(64272 / 84907, color="#b45309", ls=":", lw=1.6)
ax.annotate("GRASP baseline 0.7570", (2.05, 64272 / 84907 + 0.0004), fontsize=8,
            color="#b45309")
ax.set_xlabel("Reviewer judgments per session")
ax.set_ylabel("Corpus CEA F1 over 84,907 targets")
ax.set_title("The same thing on the scale that matters", fontsize=10)
ax.set_xticks(x)
ax.grid(alpha=0.25, lw=0.6)

ax = axes[1, 0]
labels = [p.replace("_", "\n") for p in ORDER]
hub = [P[p]["3"]["mean_degree_percentile_of_queries"] for p in ORDER]
bars = ax.bar(range(len(ORDER)), hub, color=[COLOUR[p] for p in ORDER])
ax.axhline(0.5, color="#0f172a", ls=":", lw=1.4)
ax.annotate("no hub bias", (len(ORDER) - 0.6, 0.515), fontsize=7.6)
ax.set_xticks(range(len(ORDER))); ax.set_xticklabels(labels, fontsize=7.2)
ax.set_ylabel("Mean degree percentile of queried cells")
ax.set_title("Hub bias of the queries (budget 3)", fontsize=10)
ax.set_ylim(0, 0.85)

ax = axes[1, 1]
width = 0.36
homog = [d["strata"][p]["homogeneous"]["3"]["ceiling_recovered"] for p in ORDER if p in d["strata"]]
heter = [d["strata"][p]["heterogeneous"]["3"]["ceiling_recovered"] for p in ORDER if p in d["strata"]]
names = [p for p in ORDER if p in d["strata"]]
pos = np.arange(len(names))
ax.bar(pos - width / 2, homog, width, color="#0284c7", label="Homogeneous populations")
ax.bar(pos + width / 2, heter, width, color="#dc2626", label="Heterogeneous populations")
ax.set_xticks(pos)
ax.set_xticklabels([n.replace("_", "\n") for n in names], fontsize=7.2)
ax.set_ylabel("Fraction of oracle ceiling recovered")
ax.set_title("All the headroom is in heterogeneous populations (budget 3)", fontsize=10)
ax.legend(fontsize=7.6, loc="lower left")
ax.set_ylim(0, 1.05)

fig.suptitle("Phase 44: can uncertainty-aware coverage buy more repair at 2-5 judgments? "
             f"Held-out, {d['n_populations']} populations, R1 frozen", fontsize=11)
fig.tight_layout(rect=[0, 0, 1, 0.94])
for ext in ("png", "svg", "pdf"):
    fig.savefig(OUT / f"teaching-acquisition.{ext}", dpi=190, bbox_inches="tight")
print("saved figures to", OUT)
