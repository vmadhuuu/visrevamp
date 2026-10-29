"""Would development alone have chosen the simple rule and the seed-averaged model?

Both questions must be answered using development only, to keep the held-out
evaluation honest.
"""
import json
import numpy as np
from pathlib import Path
from sklearn.model_selection import KFold

from selector_fit import (FAMILIES, K_VALUES, ExpectedRepairUtility, cumulative_net,
                          matrix, rank_by, random_curve)

HERE = Path(__file__).parent
ALL = [n for fam in FAMILIES.values() for n in fam]
rows = json.loads((HERE / "selector_dataset.json").read_text())
dev = [r for r in rows if r["split"] == "development"]
hel = [r for r in rows if r["split"] == "held_out"]
Xdev, Xhel = matrix(dev, ALL), matrix(hel, ALL)
ydev = np.array([r["y_net"] for r in dev])
out = {}

# ------------------------------------- 1. single-feature selection on development
print("== single-feature rankers scored on DEVELOPMENT (5-fold, k=3 and k=5) ==")
kf = list(KFold(n_splits=5, shuffle=True, random_state=7).split(Xdev))
scored = {}
for name in ALL:
    for sign, tag in ((1.0, "desc"), (-1.0, "asc")):
        folds = []
        for _, test_idx in kf:
            fold = [dev[i] for i in test_idx]
            col = matrix(fold, [name])[:, 0]
            c = cumulative_net(fold, rank_by(fold, sign * col), [3, 5])
            folds.append((c[3] + c[5]) / 2.0)
        scored[f"{name}:{tag}"] = float(np.mean(folds))
best_simple = max(scored, key=scored.get)
for name, s in sorted(scored.items(), key=lambda kv: -kv[1])[:6]:
    print(f"  {name:38s} dev {s:7.2f}")
print(f"  -> development would freeze: {best_simple}")
out["simple_rule_dev_scores"] = scored
out["simple_rule_frozen_by_development"] = best_simple

name, tag = best_simple.rsplit(":", 1)
sign = 1.0 if tag == "desc" else -1.0
order = rank_by(hel, sign * matrix(hel, [name])[:, 0])
simple_curve = cumulative_net(hel, order, K_VALUES)
out["simple_rule_held_out"] = {str(k): v for k, v in simple_curve.items()}

# ----------------------------- 2. does development prefer seed averaging?
print("\n== seed averaging, scored on DEVELOPMENT ==")
seed_results = {}
for n_seeds in (1, 20):
    folds = []
    for train_idx, test_idx in kf:
        fold = [dev[i] for i in test_idx]
        preds = np.zeros(len(test_idx))
        for seed in range(n_seeds):
            model = ExpectedRepairUtility("gbm", seed=seed).fit(Xdev[train_idx], ydev[train_idx])
            r = model.predict(Xdev[test_idx])
            preds += np.argsort(np.argsort(-r))  # average of ranks, scale-free
        c = cumulative_net(fold, rank_by(fold, -preds), [3, 5])
        folds.append((c[3] + c[5]) / 2.0)
    seed_results[n_seeds] = float(np.mean(folds))
    print(f"  {n_seeds:2d} seed(s): dev {seed_results[n_seeds]:7.2f}")
out["seed_averaging_dev"] = seed_results
use_ensemble = seed_results[20] > seed_results[1]
print(f"  -> development prefers {'20-seed rank averaging' if use_ensemble else 'a single seed'}")
out["development_prefers_ensemble"] = bool(use_ensemble)

preds = np.zeros(len(hel))
for seed in range(20):
    model = ExpectedRepairUtility("gbm", seed=seed).fit(Xdev, ydev)
    preds += np.argsort(np.argsort(-model.predict(Xhel)))
ens_curve = cumulative_net(hel, rank_by(hel, -preds), K_VALUES)
out["ensemble_held_out"] = {str(k): v for k, v in ens_curve.items()}

# --------------------------------------------------------- 3. joint comparison
rand = random_curve(hel, K_VALUES)
oracle = cumulative_net(hel, rank_by(hel, [r["y_net"] for r in hel]), K_VALUES)
print(f"\n== held-out comparison ==")
print(f"  {'k':>3} {'random':>7} {'simple':>7} {'ens':>6} {'oracle':>7} {'simple%':>8} {'ens%':>7}")
table = {}
for k in K_VALUES:
    head = oracle[k] - rand[k]["mean"]
    s_pct = (simple_curve[k] - rand[k]["mean"]) / head
    e_pct = (ens_curve[k] - rand[k]["mean"]) / head
    table[str(k)] = {"random_mean": rand[k]["mean"], "random_sd": rand[k]["sd"],
                     "simple": simple_curve[k], "ensemble": ens_curve[k], "oracle": oracle[k],
                     "simple_recovery": s_pct, "ensemble_recovery": e_pct}
    print(f"  {k:3d} {rand[k]['mean']:7.1f} {simple_curve[k]:7.0f} {ens_curve[k]:6.0f} "
          f"{oracle[k]:7.0f} {s_pct:7.1%} {e_pct:6.1%}")
out["comparison"] = table
(HERE / "selector_simple.json").write_text(json.dumps(out, indent=2))
print("\nsaved selector_simple.json")
