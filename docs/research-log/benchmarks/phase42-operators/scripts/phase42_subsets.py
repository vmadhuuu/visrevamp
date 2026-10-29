"""Phase 42: do the alternatives fix the ACTUAL failure modes, or just move aggregates?"""
import json
import pickle
import numpy as np
from pathlib import Path

HERE = Path(__file__).parent
results = json.loads((HERE / "phase42_results.json").read_text())
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
features = {r["mention"]: r for r in json.loads((HERE / "selector_dataset.json").read_text())}
RNG = np.random.default_rng(42)
METHODS = list(results["held_out"])

per = {m: {r["mention"]: r for r in results["held_out"][m]["per_population"]} for m in METHODS}
mentions = list(per["baseline_poisson_hybrid"])


def subset_summary(members, label):
    print(f"\n### {label}  (n={len(members)})")
    recoverable = sum(cache[m]["recoverable"] for m in members)
    print(f"{'method':26s}{'newly':>7}{'broken':>8}{'net':>7}{'harm':>8}{'prec':>8}"
          f"{'recall':>8}{'missed':>8}")
    rows = {}
    for method in METHODS:
        helped = sum(per[method][m]["helped"] for m in members)
        hurt = sum(per[method][m]["hurt"] for m in members)
        changed = sum(per[method][m]["changed"] for m in members)
        rows[method] = {
            "newly_correct": helped, "broken": hurt, "net": helped - hurt, "changed": changed,
            "harm_rate": hurt / changed if changed else 0.0,
            "precision": helped / changed if changed else 0.0,
            "recall": helped / recoverable if recoverable else 0.0,
            "missed_recoverable": recoverable - helped, "recoverable": recoverable,
            "populations": len(members),
        }
        r = rows[method]
        print(f"{method:26s}{helped:7d}{hurt:8d}{r['net']:7d}{r['harm_rate']:8.4f}"
              f"{r['precision']:8.4f}{r['recall']:8.4f}{r['missed_recoverable']:8d}")
    return rows


out = {}
homogeneous = [m for m in mentions if cache[m]["n_gold_entities"] == 1]
under = [m for m in homogeneous
         if per["baseline_poisson_hybrid"][m]["helped"] < cache[m]["recoverable"]]
heterogeneous = [m for m in mentions if cache[m]["n_gold_entities"] > 1]
damaged = [m for m in heterogeneous if per["baseline_poisson_hybrid"][m]["hurt"] > 0]
weak = [m for m in mentions
        if (features.get(m, {}).get("graph_components", 1) or 1) > 1
        or (features.get(m, {}).get("graph_isolated_frac", 0) or 0) > 0]

out["homogeneous"] = subset_summary(homogeneous, "Homogeneous populations (one gold entity)")
out["homogeneous_under_propagated"] = subset_summary(
    under, "Homogeneous populations the BASELINE under-propagates")
out["heterogeneous"] = subset_summary(heterogeneous, "Heterogeneous populations (multiple gold entities)")
out["heterogeneous_damaging"] = subset_summary(
    damaged, "Heterogeneous populations where the BASELINE causes damage")
out["weak_or_disconnected"] = subset_summary(weak, "Weak / disconnected graph components")

# ------------------------------------------------ paired bootstrap over held-out populations
print("\n### Paired bootstrap over held-out populations (2000 resamples)")
nets = {m: np.array([per[m][x]["net"] for x in mentions], dtype=float) for m in METHODS}
base = nets["baseline_poisson_hybrid"]
boot = {}
for method in METHODS:
    if method == "baseline_poisson_hybrid":
        continue
    diffs = np.empty(2000)
    delta = nets[method] - base
    for i in range(2000):
        diffs[i] = delta[RNG.integers(0, len(delta), len(delta))].sum()
    boot[method] = {"observed": float(delta.sum()), "mean": float(diffs.mean()),
                    "ci95": [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))],
                    "p_worse_than_baseline": float((diffs <= 0).mean()),
                    "populations_better": int((delta > 0).sum()),
                    "populations_worse": int((delta < 0).sum())}
    b = boot[method]
    print(f"{method:26s} net difference {b['observed']:+6.0f}  "
          f"95% CI [{b['ci95'][0]:+.0f}, {b['ci95'][1]:+.0f}]  "
          f"P(no gain)={b['p_worse_than_baseline']:.3f}  "
          f"better/worse populations {b['populations_better']}/{b['populations_worse']}")
out["paired_bootstrap"] = boot

# ------------------------------------------------ the named case
print("\n### Named case: rpi")
for split_name, pool in (("held_out", mentions), ("development", [])):
    if "rpi" in pool:
        entry = cache["rpi"]
        print(f"  rpi is in {split_name}: population={len(entry['ids'])} "
              f"recoverable={entry['recoverable']} gold_entities={entry['n_gold_entities']}")
        for method in METHODS:
            r = per[method]["rpi"]
            print(f"    {method:26s} helped={r['helped']:3d} hurt={r['hurt']:2d} "
                  f"changed={r['changed']:3d}")
        out["rpi"] = {m: per[m]["rpi"] for m in METHODS} | {
            "recoverable": entry["recoverable"], "population": len(entry["ids"]),
            "split": split_name}
if "rpi" not in mentions:
    where = "development" if "rpi" in cache else "not a repair population"
    print(f"  rpi is {where}; held-out figures above do not include it.")
    out["rpi"] = {"note": where}

(HERE / "phase42_subsets.json").write_text(json.dumps(out, indent=2))
print("\nsaved phase42_subsets.json")
