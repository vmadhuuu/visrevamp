"""Single frozen evaluation on held-out. Nothing here is tuned."""
import json
import numpy as np
from pathlib import Path
from sklearn.preprocessing import StandardScaler

from adaptive_core import (ALL_FEATURES, StaticModels, neighbour_order, realized,
                           simulate, weights_from_order)
from selector_fit import matrix

HERE = Path(__file__).parent
RNG = np.random.default_rng(4141)
K = [1, 2, 3, 5, 10, 25]
PERMUTATIONS, SUBSAMPLES, SUBSAMPLE_FRAC = 2000, 500, 0.8
BASELINE_CORRECT, TOTAL = 64272, 84907

frozen = json.loads((HERE / "adaptive_dev.json").read_text())
ALPHA, NEIGHBOURS, SIGNAL = eval(frozen["best"])          # frozen on development
print(f"frozen adaptive config from development: alpha={ALPHA} "
      f"neighbours={NEIGHBOURS} signal={SIGNAL}")

rows = json.loads((HERE / "selector_dataset.json").read_text())
dev = [r for r in rows if r["split"] == "development"]
hel = [r for r in rows if r["split"] == "held_out"]
print(f"held-out populations: {len(hel)}")

models = StaticModels(dev)                                 # frozen Phase 40 model
static = models.score(hel)
pw, er = models.p_wrong(hel), models.expected_region(hel)
Z = StandardScaler().fit(matrix(dev, ALL_FEATURES)).transform(matrix(hel, ALL_FEATURES))
W = weights_from_order(neighbour_order(Z), NEIGHBOURS)

size_scores = np.array([r["size"] for r in hel], dtype=float)
orders = {
    "static_phase40": simulate(hel, static, W, pw, er, max(K), 0.0, SIGNAL),
    "adaptive": simulate(hel, static, W, pw, er, max(K), ALPHA, SIGNAL),
    "size_descending": list(np.argsort(-size_scores, kind="stable")[:max(K)]),
    "oracle": list(np.argsort(-np.array([r["y_net"] for r in hel]), kind="stable")[:max(K)]),
}
curves = {name: realized(hel, o, K) for name, o in orders.items()}

nets = np.array([r["y_net"] for r in hel], dtype=float)
draws = {k: np.empty(PERMUTATIONS) for k in K}
for p in range(PERMUTATIONS):
    cum = np.cumsum(nets[RNG.permutation(len(nets))])
    for k in K:
        draws[k][p] = cum[k - 1]
rand = {k: {"mean": float(draws[k].mean()), "sd": float(draws[k].std(ddof=1)),
            "ci95": [float(np.percentile(draws[k], 2.5)), float(np.percentile(draws[k], 97.5))]}
        for k in K}

print(f"\n{'policy':18s}" + "".join(f"{k:>8}" for k in K))
print(f"{'random (mean)':18s}" + "".join(f"{rand[k]['mean']:8.1f}" for k in K))
for name in ("size_descending", "static_phase40", "adaptive", "oracle"):
    print(f"{name:18s}" + "".join(f"{curves[name][k]:8.0f}" for k in K))

print(f"\n{'policy':18s}" + "".join(f"{'k='+str(k):>10}" for k in K) + "   (net per judgment)")
for name in ("size_descending", "static_phase40", "adaptive", "oracle"):
    print(f"{name:18s}" + "".join(f"{curves[name][k] / (2 * k):10.3f}" for k in K))

print(f"\n{'policy':18s}" + "".join(f"{'k='+str(k):>10}" for k in K) + "   (CEA F1 over 84,907)")
f1 = {}
for name in ("size_descending", "static_phase40", "adaptive", "oracle"):
    f1[name] = {k: (BASELINE_CORRECT + curves[name][k]) / TOTAL for k in K}
    print(f"{name:18s}" + "".join(f"{f1[name][k]:10.4f}" for k in K))
print(f"{'GRASP baseline':18s}" + "".join(f"{BASELINE_CORRECT / TOTAL:10.4f}" for k in K))

# ------------------------------------------- does feedback change the choices?
static_seq, adaptive_seq = orders["static_phase40"], orders["adaptive"]
first_div = next((i for i in range(max(K)) if static_seq[i] != adaptive_seq[i]), None)
overlap = {k: len(set(static_seq[:k]) & set(adaptive_seq[:k])) for k in K}
print(f"\nreranking: first divergence at step {first_div}; "
      f"overlap with static {overlap}")
print(f"\n{'step':>4} {'static pick':30s}{'net':>5}   {'adaptive pick':30s}{'net':>5}")
for i in range(10):
    s, a = hel[static_seq[i]], hel[adaptive_seq[i]]
    print(f"{i+1:>4} {s['mention'][:28]:30s}{s['y_net']:5.0f}   "
          f"{a['mention'][:28]:30s}{a['y_net']:5.0f}")

# ---------------------------- spread under 80% population subsampling (not tuning)
print(f"\nsubsampling spread ({SUBSAMPLES} draws at {SUBSAMPLE_FRAC:.0%} of held-out)...")
m = int(len(hel) * SUBSAMPLE_FRAC)
spread = {name: {k: [] for k in K} for name in ("static_phase40", "adaptive")}
pair_diff = {k: [] for k in K}
for draw in range(SUBSAMPLES):
    idx = RNG.choice(len(hel), size=m, replace=False)
    pool = [hel[i] for i in idx]
    Wp = weights_from_order(neighbour_order(Z[idx]), NEIGHBOURS)
    got = {}
    for name, alpha in (("static_phase40", 0.0), ("adaptive", ALPHA)):
        chosen = simulate(pool, static[idx], Wp, pw[idx], er[idx], max(K), alpha, SIGNAL)
        got[name] = realized(pool, chosen, K)
        for k in K:
            spread[name][k].append(got[name][k])
    for k in K:
        pair_diff[k].append(got["adaptive"][k] - got["static_phase40"][k])
    if (draw + 1) % 100 == 0:
        print(f"  {draw + 1}/{SUBSAMPLES}", flush=True)

print(f"\n{'k':>3} {'static mean':>12} {'adaptive mean':>14} {'paired diff':>12} "
      f"{'better':>7} {'worse':>6} {'tied':>6}")
paired = {}
for k in K:
    d = np.array(pair_diff[k])
    paired[str(k)] = {"mean_diff": float(d.mean()), "sd_diff": float(d.std(ddof=1)),
                      "better": int((d > 0).sum()), "worse": int((d < 0).sum()),
                      "tied": int((d == 0).sum()),
                      "static_mean": float(np.mean(spread["static_phase40"][k])),
                      "adaptive_mean": float(np.mean(spread["adaptive"][k]))}
    p = paired[str(k)]
    print(f"{k:>3} {p['static_mean']:12.2f} {p['adaptive_mean']:14.2f} "
          f"{p['mean_diff']:+12.2f} {p['better']:7d} {p['worse']:6d} {p['tied']:6d}")

payload = {
    "frozen_config": {"alpha": ALPHA, "neighbours": NEIGHBOURS, "signal": SIGNAL},
    "k_values": K, "curves": {n: {str(k): v for k, v in c.items()} for n, c in curves.items()},
    "random": {str(k): v for k, v in rand.items()},
    "f1": {n: {str(k): v for k, v in c.items()} for n, c in f1.items()},
    "baseline_f1": BASELINE_CORRECT / TOTAL,
    "reranking": {"first_divergence_step": first_div,
                  "overlap_with_static": {str(k): v for k, v in overlap.items()}},
    "sequences": {n: [{"mention": hel[i]["mention"], "size": hel[i]["size"],
                       "y_net": hel[i]["y_net"], "y_changed": hel[i]["y_changed"],
                       "has_session": hel[i]["y_has_session"]} for i in o[:25]]
                  for n, o in orders.items()},
    "subsampling": paired, "subsamples": SUBSAMPLES, "subsample_fraction": SUBSAMPLE_FRAC,
}
(HERE / "adaptive_heldout.json").write_text(json.dumps(payload, indent=2))
print("\nsaved adaptive_heldout.json")
