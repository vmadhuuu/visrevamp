"""Select the adaptive method on DEVELOPMENT only, over repeated population pools.

Two corrections over a naive setup:
  * Static scores on development are OUT OF FOLD. Scoring development pools with a
    model fit on those same populations is in-sample and makes the static policy look
    near-perfect, which would hide any adaptive effect.
  * Every candidate is scored over 200 independent pools of held-out size, so the
    development comparison is not dominated by the three-population noise that made
    Phase 40's k=3 measurement unresolvable.
"""
import json
import numpy as np
from pathlib import Path
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

from adaptive_core import (ALL_FEATURES, StaticModels, neighbour_order, realized,
                           simulate, weights_from_order)
from selector_fit import matrix

HERE = Path(__file__).parent
RNG = np.random.default_rng(41)
POOLS, POOL_SIZE, FOLDS = 200, 1105, 5
K = [1, 2, 3, 5, 10, 25]
ALPHAS = [0.0, 0.5, 1.0, 2.0, 4.0]
NEIGHBOURS = [5, 15, 50]
SIGNALS = ["wrong", "region", "both"]

rows = json.loads((HERE / "selector_dataset.json").read_text())
dev = [r for r in rows if r["split"] == "development"]
n = len(dev)
print(f"development populations: {n}")

print("building out-of-fold static scores...")
static_all, pwrong_all, region_all = np.zeros(n), np.zeros(n), np.zeros(n)
for train_idx, test_idx in KFold(n_splits=FOLDS, shuffle=True, random_state=7).split(np.arange(n)):
    fold_models = StaticModels([dev[i] for i in train_idx])
    test_rows = [dev[i] for i in test_idx]
    static_all[test_idx] = fold_models.score(test_rows)
    pwrong_all[test_idx] = fold_models.p_wrong(test_rows)
    region_all[test_idx] = fold_models.expected_region(test_rows)

# neighbour space only: unsupervised standardization, no target involved
Z_all = StandardScaler().fit_transform(matrix(dev, ALL_FEATURES))

configs = [(a, nb, sg) for a in ALPHAS for nb in NEIGHBOURS for sg in SIGNALS
           if not (a == 0.0 and (nb != NEIGHBOURS[0] or sg != SIGNALS[0]))]
totals = {c: {k: [] for k in K} for c in configs}

for pool_index in range(POOLS):
    idx = RNG.choice(n, size=POOL_SIZE, replace=False)
    pool = [dev[i] for i in idx]
    static, pw, er = static_all[idx], pwrong_all[idx], region_all[idx]
    order = neighbour_order(Z_all[idx])
    cache = {nb: weights_from_order(order, nb) for nb in NEIGHBOURS}
    for alpha, nb, signal in configs:
        chosen = simulate(pool, static, cache[nb], pw, er, max(K), alpha, signal)
        got = realized(pool, chosen, K)
        for k in K:
            totals[(alpha, nb, signal)][k].append(got[k])
    if (pool_index + 1) % 50 == 0:
        print(f"  {pool_index + 1}/{POOLS} pools", flush=True)

summary = {str(c): {str(k): {"mean": float(np.mean(v)), "sd": float(np.std(v, ddof=1))}
                    for k, v in per_k.items()} for c, per_k in totals.items()}
static_key = str((0.0, NEIGHBOURS[0], SIGNALS[0]))

# paired comparison against the static policy on identical pools
paired = {}
for c, per_k in totals.items():
    diffs = {k: np.array(per_k[k]) - np.array(totals[(0.0, NEIGHBOURS[0], SIGNALS[0])][k]) for k in K}
    paired[str(c)] = {str(k): {"mean_diff": float(d.mean()),
                               "sd_diff": float(d.std(ddof=1)),
                               "pools_better": int((d > 0).sum()),
                               "pools_worse": int((d < 0).sum())} for k, d in diffs.items()}

print(f"\n{'config':28s}" + "".join(f"{k:>9}" for k in K) + "   d(k=3)   d(k=5)")
ordered = sorted(summary.items(), key=lambda kv: -(kv[1]["3"]["mean"] + kv[1]["5"]["mean"]))
for name, s in ordered[:14] + [(static_key, summary[static_key])]:
    tag = "  <- STATIC" if name == static_key else ""
    print(f"{name:28s}" + "".join(f"{s[str(k)]['mean']:9.2f}" for k in K) +
          f"{paired[name]['3']['mean_diff']:9.2f}{paired[name]['5']['mean_diff']:9.2f}" + tag)

best = ordered[0][0]
sk = summary[static_key]
print(f"\nstatic k=3+5: {sk['3']['mean'] + sk['5']['mean']:.2f}")
print(f"best   k=3+5: {ordered[0][1]['3']['mean'] + ordered[0][1]['5']['mean']:.2f}  ({best})")
if best != static_key:
    p = paired[best]
    print(f"paired vs static: k=3 {p['3']['mean_diff']:+.2f} "
          f"(better in {p['3']['pools_better']}/{POOLS} pools, worse in {p['3']['pools_worse']}) | "
          f"k=5 {p['5']['mean_diff']:+.2f} "
          f"(better {p['5']['pools_better']}, worse {p['5']['pools_worse']})")
print(f"development {'PREFERS ADAPTIVE' if best != static_key else 'PREFERS STATIC'}")

(HERE / "adaptive_dev.json").write_text(json.dumps(
    {"summary": summary, "paired_vs_static": paired, "best": best,
     "static_key": static_key, "pools": POOLS, "pool_size": POOL_SIZE,
     "k_values": K, "out_of_fold": True}, indent=2))
print("saved adaptive_dev.json")
