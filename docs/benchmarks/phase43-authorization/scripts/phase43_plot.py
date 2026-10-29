import json
import numpy as np
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
OUT = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase43-authorization")
OUT.mkdir(parents=True, exist_ok=True)
front = json.loads((HERE / "phase43_frontier.json").read_text())
dec = json.loads((HERE / "phase43_decompose.json").read_text())
stab = json.loads((HERE / "phase43_stability.json").read_text())
grid = np.array(front["grid_values"])
net = np.array(front["grid_net"])
harm = np.array(front["grid_harm"])
CAP = front["cap"]
frozen = front["frozen"]

fixed = json.loads((HERE / "phase43_fixed_rules.json").read_text())
fig, axes = plt.subplots(2, 2, figsize=(12.6, 9.0))
axes = axes.ravel()

# ---- A: the threshold surface
ax = axes[0]
mesh = ax.pcolormesh(grid, grid, net.T, cmap="viridis", shading="auto")
fig.colorbar(mesh, ax=ax, label="Net beneficial repairs (development)")
ax.contour(grid, grid, harm.T, levels=[CAP], colors="#dc2626", linewidths=1.8)
ax.plot(frozen["local"], frozen["relative"], "o", ms=10, mfc="none", mec="#ffffff", mew=2.2)
ax.plot(frozen["local"], frozen["relative"], "o", ms=10, mfc="none", mec="#dc2626", mew=1.3)
rl, rr = dec["relaxed_pair"]
ax.plot(rl, rr, "*", ms=16, color="#fbbf24", mec="#0f172a", mew=0.7)
ax.annotate(f"frozen Phase 36\n({frozen['local']:.2f}, {frozen['relative']:.2f})\nnet {frozen['net']}",
            (frozen["local"], frozen["relative"]), textcoords="offset points",
            xytext=(-96, -34), fontsize=7.6, color="#ffffff")
ax.annotate(f"best in-sample\n({rl:.2f}, {rr:.2f})  net {dec['relaxed']['net']}",
            (rl, rr), textcoords="offset points", xytext=(8, 10), fontsize=7.6, color="#ffffff")
ax.set_xlabel("local_consistency threshold")
ax.set_ylabel("relative_support threshold")
ax.set_title("Authorization threshold space\n(red contour = frozen harm rate)", fontsize=9.5)

# ---- B: where benefit and damage land
ax = axes[1]
groups = ["evidence_state", "size"]
labels, gains, damage = [], [], []
for g in groups:
    for k, v in dec["attribution"][g].items():
        labels.append(k); gains.append(v["helped"]); damage.append(-v["hurt"])
y = np.arange(len(labels))
ax.barh(y, gains, color="#16a34a", label="Newly correct")
ax.barh(y, damage, color="#dc2626", label="Newly broken")
ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=7.8)
ax.invert_yaxis()
ax.axvline(0, color="#0f172a", lw=1)
ax.set_xlabel("Cells, relative to frozen gates")
ax.set_title("Relaxing the gates: where benefit\nand damage land", fontsize=9.5)
ax.legend(fontsize=7.6, loc="lower right")

# ---- C: does it generalize?
ax = axes[2]
colours = {"P1_single_global_pair": "#0284c7", "P2_by_evidence_state": "#7c3aed",
           "P3_by_population_size": "#059669", "P4_evidence_x_size": "#b45309"}
for name, entries in stab["results"].items():
    caps = [e["fit_cap"] for e in entries]
    means = [e["harm_mean"] for e in entries]
    sds = [e["harm_sd"] for e in entries]
    ax.errorbar(caps, means, yerr=sds, marker="o", ms=3.4, lw=1.4, capsize=2,
                color=colours[name], label=name.split("_", 1)[1].replace("_", " "))
ax.axhline(CAP, color="#dc2626", ls="--", lw=1.6, label="frozen harm rate (the constraint)")
ax.set_xlabel("Harm cap used for fitting")
ax.set_ylabel("Out-of-fold harm rate")
ax.set_title(f"Does the harm control generalize?\n{stab['seeds']} seeds x {stab['folds']} folds",
             fontsize=9.5)
ax.legend(fontsize=6.8, loc="upper left")
fig.suptitle("Phase 43: can the authorization gates be calibrated better? "
             "(development only, 555 populations)", fontsize=12)

# ---- D: pre-specified, parameter-free rules
ax = axes[3]
names = list(fixed["rules"])
short = [n.split(" ", 1)[0] for n in names]
nets = [fixed["rules"][n]["net"] for n in names]
hurts = [fixed["rules"][n]["hurt"] for n in names]
ok = [fixed["rules"][n]["within_frozen_harm_rate"] for n in names]
colours = ["#16a34a" if o else "#dc2626" for o in ok]
colours[0] = "#64748b"
ax.scatter(hurts, nets, c=colours, s=110, zorder=3, edgecolor="#0f172a", linewidth=0.6)
for n, h, v in zip(short, hurts, nets):
    ax.annotate(n, (h, v), textcoords="offset points", xytext=(7, -3), fontsize=8.2)
ax.axhline(fixed["rules"][names[0]]["net"], color="#64748b", ls=":", lw=1.2)
ax.axvline(fixed["rules"][names[0]]["hurt"], color="#64748b", ls=":", lw=1.2)
cap = fixed["cap"]
xs = np.linspace(min(hurts) * 0.9, max(hurts) * 1.05, 50)
ax.set_xlabel("Cells broken (damage)")
ax.set_ylabel("Net beneficial repairs")
ax.set_title("Pre-specified rules, nothing fitted\n(green = within frozen harm rate)", fontsize=9.5)
ax.grid(alpha=0.25, lw=0.6)

fig.tight_layout(rect=[0, 0, 1, 0.94])
for ext in ("png", "svg", "pdf"):
    fig.savefig(OUT / f"authorization-calibration.{ext}", dpi=190, bbox_inches="tight")
print("saved figures to", OUT)
