"""Attribute every recoverable-but-unrepaired cell to the gate that blocked it, then plot."""
import json, pickle
import numpy as np
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from phase42_methods import (LOCAL_CONSISTENCY, LOCAL_EVIDENCE_DOMINANCE,
                             MINIMUM_RELATIVE_SUPPORT, NEIGHBORS, ONE_SIDED_CONNECTION,
                             load_adjacency, run_inference)

HERE = Path(__file__).parent
OUT = Path("/Users/madhu/Documents/Projects/visrevamp/docs/benchmarks/phase42-operators")
OUT.mkdir(parents=True, exist_ok=True)
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
results = json.loads((HERE / "phase42_results.json").read_text())
subsets = json.loads((HERE / "phase42_subsets.json").read_text())


def gate_breakdown(entry):
    adjacency = load_adjacency(entry); n = len(entry["ids"])
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    inf = run_inference(adjacency, pos, neg)
    include = inf.support[:, 0]; mass = inf.support.sum(axis=1)
    dominance = np.divide(include, mass, out=np.zeros(n), where=mass > 0)
    positive_class = inf.base_include & (dominance >= LOCAL_EVIDENCE_DOMINANCE)
    taught = np.zeros(n, dtype=bool); taught[pos + neg] = True
    reachable = (inf.positive_connection > 0) | (inf.negative_connection > 0)
    free = (~taught) & reachable
    peak = float(include[free].max()) if free.any() else 0.0
    relative = include / peak if peak > 0 else np.zeros(n)
    relative[taught] = 1.0
    local = np.zeros(n); count = np.zeros(n, dtype=int)
    for i in range(n):
        s, e = adjacency.indptr[i:i + 2]
        nb, w = adjacency.indices[s:e], adjacency.data[s:e]
        r = np.lexsort((nb, -w))[:NEIGHBORS]; nb, w = nb[r], w[r]
        count[i] = len(nb); t = float(w.sum())
        if t:
            local[i] = float(w[positive_class[nb]].sum()) / t
    minimum = ONE_SIDED_CONNECTION if inf.one_sided else 0.75
    gates = {
        "propagation (base_include)": inf.base_include,
        "connection": inf.positive_connection >= minimum,
        "local_consistency": local >= LOCAL_CONSISTENCY,
        "relative_support": relative >= MINIMUM_RELATIVE_SUPPORT,
        "has_neighbors": count > 0,
    }
    final = np.ones(n, dtype=bool)
    for g in gates.values():
        final &= g
    final[pos] = True
    blocked = (~entry["before_ok"]) & entry["after_ok"] & (~entry["already"]) & ~final
    return gates, blocked


tally, only, total = {}, {}, 0
for mention, entry in cache.items():
    gates, blocked = gate_breakdown(dict(entry))
    total += int(blocked.sum())
    failures = {n: (blocked & ~g) for n, g in gates.items()}
    stacked = np.vstack([failures[n] for n in gates])
    lone = stacked.sum(axis=0) == 1
    for name in gates:
        tally[name] = tally.get(name, 0) + int(failures[name].sum())
        only[name] = only.get(name, 0) + int((failures[name] & lone).sum())
attribution = {"total_blocked": total, "failing_gate": tally, "sole_cause": only}
print(f"recoverable-but-blocked cells: {total}")
for name in sorted(tally, key=lambda n: -tally[n]):
    print(f"  {name:28s} fails {tally[name]:5d} ({tally[name]/total:6.1%})   "
          f"sole cause {only[name]:5d} ({only[name]/total:6.1%})")
(HERE / "phase42_gate_attribution.json").write_text(json.dumps(attribution, indent=2))

# ------------------------------------------------------------------ figure
METHODS = ["baseline_poisson_hybrid", "gated", "signed_heterophily", "twotrack_adaptive_order"]
LABELS = ["Frozen\npoisson_hybrid", "Gated\n(selective MP)", "Signed\n(heterophily)", "Two-track\n(adaptive order)"]
COLOURS = ["#64748b", "#0284c7", "#7c3aed", "#b45309"]
held = results["held_out"]

fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.5))
ax = axes[0]
x = np.arange(len(METHODS))
ax.bar(x - 0.2, [held[m]["recall_recoverable"] for m in METHODS], 0.38,
       color=COLOURS, label="Recall of recoverable cells")
ax2 = ax.twinx()
ax2.bar(x + 0.2, [held[m]["harm_rate"] for m in METHODS], 0.38,
        color=COLOURS, alpha=0.4, hatch="///", label="Harm rate")
ax.axhline(held["baseline_poisson_hybrid"]["recall_recoverable"], color="#0f172a",
           ls=":", lw=1.2)
ax.set_xticks(x); ax.set_xticklabels(LABELS, fontsize=7.6)
ax.set_ylabel("Recall of recoverable cells (solid)")
ax2.set_ylabel("Harm rate (hatched)")
ax.set_title("Held-out, frozen operators")
for i, m in enumerate(METHODS):
    ax.text(i - 0.2, held[m]["recall_recoverable"] + 0.012,
            f"{held[m]['recall_recoverable']:.3f}", ha="center", fontsize=7.4)
ax.set_ylim(0, 1.0)

ax = axes[1]
groups = [("homogeneous", "Homogeneous\n(one gold entity)"),
          ("heterogeneous", "Heterogeneous\n(multiple gold entities)"),
          ("weak_or_disconnected", "Weak / disconnected\ncomponents")]
width = 0.2
for j, m in enumerate(METHODS):
    ax.bar(np.arange(len(groups)) + (j - 1.5) * width,
           [subsets[g][m]["recall"] for g, _ in groups], width,
           color=COLOURS[j], label=LABELS[j].replace("\n", " "))
ax.set_xticks(np.arange(len(groups)))
ax.set_xticklabels([label for _, label in groups], fontsize=7.6)
ax.set_ylabel("Recall of recoverable cells")
ax.set_title("Where the difference comes from")
ax.legend(fontsize=6.8, loc="upper right")
ax.set_ylim(0, 1.05)

ax = axes[2]
names = sorted(tally, key=lambda n: -tally[n])
ax.barh(range(len(names)), [tally[n] / total for n in names], color="#cbd5e1",
        label="Fails this gate")
ax.barh(range(len(names)), [only[n] / total for n in names], color="#dc2626",
        height=0.5, label="Sole cause")
ax.set_yticks(range(len(names)))
ax.set_yticklabels(names, fontsize=7.6)
ax.invert_yaxis()
ax.set_xlabel(f"Share of the {total} recoverable-but-unrepaired cells")
ax.set_title("What actually blocks a recoverable cell")
ax.legend(fontsize=7.4, loc="lower right")
fig.suptitle("Phase 42: does a modern propagation operator beat frozen poisson_hybrid?",
             fontsize=11)
fig.tight_layout(rect=[0, 0, 1, 0.93])
for ext in ("png", "svg", "pdf"):
    fig.savefig(OUT / f"operator-comparison.{ext}", dpi=190, bbox_inches="tight")
print("saved figures to", OUT)
