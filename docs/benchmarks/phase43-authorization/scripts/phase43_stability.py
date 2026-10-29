"""Phase 43: is any relaxed authorization point stable, or is the frontier noise?

Repeats the cross-validated fit-cap sweep over 10 independent fold assignments and reports the
mean and spread of out-of-fold net benefit and harm rate. A point is only meaningful if it is
feasible across seeds, not in one lucky split.
"""
import json, pickle
import numpy as np
from pathlib import Path

from phase43_frontier import (CAP, FROZEN, GRID, KEYS, apply, at, baseline, fit, rows,
                              surface)

HERE = Path(__file__).parent
SEEDS, FOLDS = 10, 5
FIT_CAPS = [round(CAP * f, 5) for f in np.arange(0.30, 1.21, 0.05)]

print(f"frozen: net={baseline['net']} hurt={baseline['hurt']} harm={CAP:.4f}")
print(f"{SEEDS} seeds x {FOLDS} folds x {len(FIT_CAPS)} caps\n")

results = {}
for name, key in KEYS.items():
    results[name] = []
    for cap in FIT_CAPS:
        nets, harms, hurts = [], [], []
        for seed in range(SEEDS):
            folds = np.array_split(np.random.default_rng(1000 + seed).permutation(len(rows)), FOLDS)
            agg = {"helped": 0, "hurt": 0, "changed": 0}
            for f in range(FOLDS):
                test = set(folds[f].tolist())
                train = [rows[i] for i in range(len(rows)) if i not in test]
                got = apply([rows[i] for i in folds[f]], key, fit(train, key, cap))
                for k in agg:
                    agg[k] += got[k]
            nets.append(agg["helped"] - agg["hurt"])
            hurts.append(agg["hurt"])
            harms.append(agg["hurt"] / agg["changed"])
        entry = {"fit_cap": cap, "net_mean": float(np.mean(nets)), "net_sd": float(np.std(nets, ddof=1)),
                 "harm_mean": float(np.mean(harms)), "harm_sd": float(np.std(harms, ddof=1)),
                 "hurt_mean": float(np.mean(hurts)),
                 "seeds_feasible": int(sum(h <= CAP + 1e-12 for h in harms))}
        results[name].append(entry)
    print(f"--- {name} ---")
    print(f"{'fit cap':>9}{'OOF net':>12}{'OOF hurt':>10}{'OOF harm':>18}{'seeds feasible':>16}")
    for e in results[name]:
        print(f"{e['fit_cap']:9.4f}{e['net_mean']:8.0f}+-{e['net_sd']:<3.0f}{e['hurt_mean']:10.1f}"
              f"{e['harm_mean']:12.4f}+-{e['harm_sd']:.4f}{e['seeds_feasible']:>10d}/{SEEDS}")

print("\n=== points feasible in ALL seeds, ranked by out-of-fold net ===")
stable = []
for name, entries in results.items():
    for e in entries:
        if e["seeds_feasible"] == SEEDS:
            stable.append({"policy": name, **e})
stable.sort(key=lambda e: -e["net_mean"])
if stable:
    for e in stable[:8]:
        print(f"  {e['policy']:26s} cap={e['fit_cap']:.4f} net={e['net_mean']:7.0f} "
              f"({e['net_mean'] - baseline['net']:+.0f} vs frozen)  harm={e['harm_mean']:.4f}")
else:
    print("  none")

(HERE / "phase43_stability.json").write_text(json.dumps(
    {"frozen": baseline, "cap": CAP, "seeds": SEEDS, "folds": FOLDS,
     "results": results, "stable_points": stable}, indent=2, default=float))
print("\nsaved phase43_stability.json")
