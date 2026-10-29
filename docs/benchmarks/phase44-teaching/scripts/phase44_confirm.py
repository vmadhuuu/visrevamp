"""Phase 44 step 1: the single pre-declared held-out confirmation of R1.

R1 = apply local_consistency and relative_support only when the reviewer's evidence is
two-sided; authorize one-sided (clamped) evidence on the structural gates alone.

Declared before running: if R1's held-out harm rate exceeds the frozen held-out harm rate,
R1 is rejected and not modified. One pass, no retuning.
"""
import json, pickle
import numpy as np
from pathlib import Path

from phase42_methods import (INCLUDE_CONNECTION, LOCAL_CONSISTENCY, LOCAL_EVIDENCE_DOMINANCE,
                             MINIMUM_RELATIVE_SUPPORT, NEIGHBORS, ONE_SIDED_CONNECTION,
                             load_adjacency, run_inference)

HERE = Path(__file__).parent
BASELINE_CORRECT, TOTAL = 64272, 84907
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
split = {r["mention"]: r["split"]
         for r in json.loads((HERE / "selector_dataset.json").read_text())}
held = {m: e for m, e in cache.items() if split.get(m) == "held_out"}
print(f"held-out repair populations: {len(held)}  (opened once, no retuning)")


def gate_quantities(entry):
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
        count[i] = len(nb); total = float(w.sum())
        if total:
            local[i] = float(w[positive_class[nb]].sum()) / total
    minimum = ONE_SIDED_CONNECTION if inf.one_sided else INCLUDE_CONNECTION
    structural = inf.base_include & (inf.positive_connection >= minimum) & (count > 0)
    forced = np.isin(np.arange(n), pos)
    return {"one_sided": bool(inf.one_sided), "structural": structural, "local": local,
            "relative": relative, "forced": forced}


def outcome(entry, g, lc, rs):
    live = ~entry["already"]
    mask = ((g["structural"] & (g["local"] >= lc) & (g["relative"] >= rs)) | g["forced"]) & live
    return (int((mask & entry["after_ok"] & ~entry["before_ok"]).sum()),
            int((mask & entry["before_ok"] & ~entry["after_ok"]).sum()), int(mask.sum()))


gates = {m: gate_quantities(e) for m, e in held.items()}
print(f"  one-sided: {sum(g['one_sided'] for g in gates.values())} / {len(gates)}")


def evaluate(rule):
    h = u = c = 0
    per = {}
    for m, e in held.items():
        lc, rs = rule(gates[m])
        a, b, d = outcome(e, gates[m], lc, rs)
        per[m] = {"helped": a, "hurt": b, "changed": d, "net": a - b}
        h += a; u += b; c += d
    recoverable = sum(e["recoverable"] for e in held.values())
    return {"newly_correct": h, "broken": u, "changed": c, "net": h - u,
            "harm_rate": u / c if c else 0.0, "precision": h / c if c else 0.0,
            "recall_recoverable": h / recoverable, "recoverable": recoverable,
            "f1": (BASELINE_CORRECT + h - u) / TOTAL}, per


FROZEN = (LOCAL_CONSISTENCY, MINIMUM_RELATIVE_SUPPORT)
frozen, frozen_per = evaluate(lambda g: FROZEN)
r1, r1_per = evaluate(lambda g: (0.0, 0.0) if g["one_sided"] else FROZEN)

print(f"\n{'':22s}{'newly correct':>15}{'broken':>9}{'net':>7}{'harm rate':>12}"
      f"{'precision':>11}{'recall':>9}{'corpus F1':>12}")
for name, s in (("frozen Phase 36", frozen), ("R1 (one-sided ungated)", r1)):
    print(f"{name:22s}{s['newly_correct']:15d}{s['broken']:9d}{s['net']:7d}"
          f"{s['harm_rate']:12.4f}{s['precision']:11.4f}{s['recall_recoverable']:9.4f}"
          f"{s['f1']:12.4f}")

passes = r1["harm_rate"] <= frozen["harm_rate"] + 1e-12
print(f"\nPRE-DECLARED TEST: R1 harm rate {r1['harm_rate']:.4f} vs frozen "
      f"{frozen['harm_rate']:.4f}  ->  {'PASS' if passes else 'FAIL'}")
print(f"  net benefit {frozen['net']} -> {r1['net']} ({r1['net'] - frozen['net']:+d})")
print(f"  broken      {frozen['broken']} -> {r1['broken']} ({r1['broken'] - frozen['broken']:+d})")
print(f"  corpus F1   {frozen['f1']:.4f} -> {r1['f1']:.4f} ({r1['f1'] - frozen['f1']:+.4f})")

gains = sorted(((r1_per[m]["net"] - frozen_per[m]["net"], m) for m in held), reverse=True)
print(f"\n  populations improved: {sum(1 for g, _ in gains if g > 0)}; "
      f"worsened: {sum(1 for g, _ in gains if g < 0)}")
print("  largest gains: " + ", ".join(f"{m} (+{g})" for g, m in gains[:6] if g > 0))
losses = [(g, m) for g, m in gains if g < 0]
print("  losses: " + (", ".join(f"{m} ({g})" for g, m in losses) if losses else "none"))

(HERE / "phase44_r1_confirmation.json").write_text(json.dumps(
    {"n_held_out": len(held), "frozen": frozen, "R1": r1, "passes": bool(passes),
     "per_population": {m: {"frozen": frozen_per[m], "R1": r1_per[m],
                            "one_sided": gates[m]["one_sided"]} for m in held}},
    indent=2, default=float))
print("\nsaved phase44_r1_confirmation.json")
