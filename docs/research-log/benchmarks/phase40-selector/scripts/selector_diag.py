"""Diagnostics: is the small-budget failure real, and is there any signal at all?"""
import json
import numpy as np
from pathlib import Path
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

from selector_fit import (FAMILIES, K_VALUES, ExpectedRepairUtility, cumulative_net,
                          matrix, rank_by)

HERE = Path(__file__).parent
ALL = [n for fam in FAMILIES.values() for n in fam]

rows = json.loads((HERE / "selector_dataset.json").read_text())
dev = [r for r in rows if r["split"] == "development"]
hel = [r for r in rows if r["split"] == "held_out"]
Xdev, Xhel = matrix(dev, ALL), matrix(hel, ALL)
ydev = np.array([r["y_net"] for r in dev])
yhel = np.array([r["y_net"] for r in hel])
out = {}

# -------------------------------------------------- 1. seed sensitivity
print("== seed sensitivity of the frozen architecture (robustness, not selection) ==")
curves = {k: [] for k in K_VALUES}
for seed in range(20):
    model = ExpectedRepairUtility("gbm", seed=seed).fit(Xdev, ydev)
    order = rank_by(hel, model.predict(Xhel))
    c = cumulative_net(hel, order, K_VALUES)
    for k in K_VALUES:
        curves[k].append(c[k])
out["seed_sensitivity"] = {}
print(f"  {'k':>3} {'min':>6} {'median':>7} {'max':>6} {'mean':>7}")
for k in K_VALUES:
    a = np.array(curves[k])
    out["seed_sensitivity"][str(k)] = {"min": float(a.min()), "median": float(np.median(a)),
                                       "max": float(a.max()), "mean": float(a.mean()),
                                       "sd": float(a.std(ddof=1)), "values": a.tolist()}
    print(f"  {k:3d} {a.min():6.0f} {np.median(a):7.1f} {a.max():6.0f} {a.mean():7.1f}")

# -------------------------------------------------- 2. is there any signal?
print("\n== discrimination on held-out ==")
model = ExpectedRepairUtility("gbm", seed=0).fit(Xdev, ydev)
score = model.predict(Xhel)
has = (yhel > 0).astype(int)
auc_utility = roc_auc_score(has, score)
p_session = model.clf.predict_proba(model.scaler.transform(Xhel))[:, 1]
auc_session = roc_auc_score(has, p_session)
rho_all = spearmanr(score, yhel)
pos = yhel > 0
rho_pos = spearmanr(score[pos], yhel[pos])
out["discrimination"] = {
    "auc_has_session_from_utility": float(auc_utility),
    "auc_has_session_from_classifier_stage": float(auc_session),
    "spearman_score_vs_net_all": [float(rho_all.statistic), float(rho_all.pvalue)],
    "spearman_score_vs_net_positives_only": [float(rho_pos.statistic), float(rho_pos.pvalue)],
    "n_positives": int(pos.sum()), "n_held_out": len(hel),
}
print(f"  AUC, does a repair exist (classifier stage): {auc_session:.3f}")
print(f"  AUC, does a repair exist (full utility):     {auc_utility:.3f}")
print(f"  Spearman score vs net, all populations:      {rho_all.statistic:.3f} (p={rho_all.pvalue:.2g})")
print(f"  Spearman score vs net, yielding only:        {rho_pos.statistic:.3f} (p={rho_pos.pvalue:.2g})")

# ------------------------------- 3. single-feature rankers (is anything simpler better?)
print("\n== best single-feature rankers on held-out (diagnostic only) ==")
single = {}
for name in ALL:
    col = matrix(hel, [name])[:, 0]
    for sign, tag in ((1.0, "desc"), (-1.0, "asc")):
        order = rank_by(hel, sign * col)
        c = cumulative_net(hel, order, [3, 5, 25])
        single[f"{name}:{tag}"] = {str(k): v for k, v in c.items()}
ranked = sorted(single.items(), key=lambda kv: -(kv[1]["3"] + kv[1]["5"]))
out["single_feature_rankers"] = dict(ranked)
for name, c in ranked[:8]:
    print(f"  {name:38s} k=3:{c['3']:6.0f}  k=5:{c['5']:6.0f}  k=25:{c['25']:6.0f}")

# -------------------------------- 4. how concentrated is the available yield?
print("\n== concentration of held-out yield ==")
srt = np.sort(yhel)[::-1]
total = srt[srt > 0].sum()
out["concentration"] = {
    "total_positive_net": float(total),
    "net_all": float(yhel.sum()),
    "n_yielding": int((yhel > 0).sum()),
    "n_harmful": int((yhel < 0).sum()),
    "share_top_5": float(srt[:5].sum() / total),
    "share_top_25": float(srt[:25].sum() / total),
    "share_top_100": float(srt[:100].sum() / total),
}
print(f"  {int((yhel>0).sum())} of {len(hel)} populations yield anything; "
      f"{int((yhel<0).sum())} do net harm")
print(f"  top 5 populations hold {srt[:5].sum()/total:.1%} of all positive yield; "
      f"top 25 hold {srt[:25].sum()/total:.1%}")

(HERE / "selector_diagnostics.json").write_text(json.dumps(out, indent=2))
print("\nsaved selector_diagnostics.json")
