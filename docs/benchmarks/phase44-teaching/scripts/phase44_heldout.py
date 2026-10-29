"""Phase 44: all acquisition policies at budgets 2/3/5, held-out, R1 frozen."""
import json, pickle, sys, time
import numpy as np
from pathlib import Path
from scipy.sparse.csgraph import connected_components

from phase42_methods import load_adjacency
from phase44_acquire import choose, kernel, simulate

HERE = Path(__file__).parent
BASELINE_CORRECT, TOTAL = 64272, 84907
BUDGETS = {2: 1, 3: 2, 5: 4}
ALPHA, HOPS = 2.0, 2                              # frozen on development
RANDOM_SEEDS = 10
SPLIT = sys.argv[1] if len(sys.argv) > 1 else "held_out"

cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
seeds = pickle.loads((HERE / "phase44_seeds.pkl").read_bytes())
features = {r["mention"]: r for r in json.loads((HERE / "selector_dataset.json").read_text())}
mentions = [m for m in cache if features.get(m, {}).get("split") == SPLIT]
print(f"{SPLIT}: {len(mentions)} populations  (UHerding frozen at alpha={ALPHA}, hops={HOPS})")

POLICIES = ["hash_order", "teach_next", "uncertainty_only", "maxherding", "uherding",
            "confirmatory", "random", "oracle"]
prepared = {}
for m in mentions:
    adjacency = load_adjacency(cache[m])
    n_components, labels = connected_components(adjacency, directed=False)
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    prepared[m] = {"adjacency": adjacency, "K": kernel(adjacency, HOPS),
                   "seed": seeds[m]["seed_index"], "components": labels,
                   "degree_rank": (np.argsort(np.argsort(degree)) / max(len(degree) - 1, 1)),
                   "predicted": np.asarray(seeds[m]["predicted"]),
                   "hash_order": seeds[m]["hash_order"]}

recoverable = sum(cache[m]["recoverable"] for m in mentions)
homogeneous = {m: cache[m]["n_gold_entities"] == 1 for m in mentions}
report, started = {}, time.time()

for policy in POLICIES:
    runs = range(RANDOM_SEEDS) if policy == "random" else [0]
    per_budget = {b: [] for b in BUDGETS}
    for run in runs:
        rng = np.random.default_rng(4400 + run)
        agg = {b: {"helped": 0, "hurt": 0, "changed": 0, "one_sided": 0,
                   "distinct_components": 0, "distinct_predictions": 0,
                   "distinct_gold_modes": 0, "degree_rank": [], "counterexamples": 0}
               for b in BUDGETS}
        for m in mentions:
            entry, p = cache[m], prepared[m]
            picks = choose(entry, p["adjacency"], p["seed"], policy, max(BUDGETS.values()),
                           K=p["K"], alpha=ALPHA, rng=rng, hash_order=p["hash_order"])
            for budget, extras in BUDGETS.items():
                got = simulate(entry, p["adjacency"], p["seed"], picks[:extras])
                a = agg[budget]
                for k in ("helped", "hurt", "changed"):
                    a[k] += got[k]
                a["one_sided"] += int(got["one_sided"])
                a["counterexamples"] += got["n_counterexamples"]
                selected = [p["seed"]] + picks[:extras]
                a["distinct_components"] += len(set(p["components"][selected]))
                a["distinct_predictions"] += len({p["predicted"][i] for i in selected})
                gold_modes = {frozenset(np.flatnonzero(
                    entry["after_ok"] == entry["after_ok"][i])[:0]) for i in selected}
                a["distinct_gold_modes"] += len({bool(entry["after_ok"][i]) for i in selected})
                a["degree_rank"].extend(p["degree_rank"][i] for i in picks[:extras])
        for b in BUDGETS:
            per_budget[b].append(agg[b])
    summary = {}
    for b in BUDGETS:
        runs_b = per_budget[b]
        mean = lambda key: float(np.mean([r[key] for r in runs_b]))
        helped, hurt, changed = mean("helped"), mean("hurt"), mean("changed")
        summary[b] = {
            "newly_correct": helped, "broken": hurt, "net": helped - hurt, "changed": changed,
            "harm_rate": hurt / changed if changed else 0.0,
            "net_per_judgment": (helped - hurt) / (b * len(mentions)),
            "f1": (BASELINE_CORRECT + helped - hurt) / TOTAL,
            "ceiling_recovered": helped / recoverable,
            "one_sided_fraction": mean("one_sided") / len(mentions),
            "counterexamples_per_population": mean("counterexamples") / len(mentions),
            "distinct_components_per_session": mean("distinct_components") / len(mentions),
            "distinct_predictions_per_session": mean("distinct_predictions") / len(mentions),
            "mean_degree_percentile_of_queries": float(np.mean(
                [np.mean(r["degree_rank"]) for r in runs_b])),
        }
    report[policy] = summary
    print(f"  {policy:18s}" + "  ".join(
        f"B{b}: net={summary[b]['net']:7.1f} harm={summary[b]['harm_rate']:.4f}"
        for b in BUDGETS) + f"   [{time.time() - started:.0f}s]", flush=True)

# --------------------------------------------------- stratified by gold structure
strata = {}
for policy in POLICIES:
    if policy == "random":
        continue
    strata[policy] = {}
    rng = np.random.default_rng(4400)
    for label, keep in (("homogeneous", True), ("heterogeneous", False)):
        members = [m for m in mentions if homogeneous[m] == keep]
        rec = sum(cache[m]["recoverable"] for m in members)
        agg = {b: {"helped": 0, "hurt": 0, "changed": 0} for b in BUDGETS}
        for m in members:
            entry, p = cache[m], prepared[m]
            picks = choose(entry, p["adjacency"], p["seed"], policy, max(BUDGETS.values()),
                           K=p["K"], alpha=ALPHA, rng=rng, hash_order=p["hash_order"])
            for budget, extras in BUDGETS.items():
                got = simulate(entry, p["adjacency"], p["seed"], picks[:extras])
                for k in ("helped", "hurt", "changed"):
                    agg[budget][k] += got[k]
        strata[policy][label] = {
            str(b): {"populations": len(members), "recoverable": rec,
                     "newly_correct": agg[b]["helped"], "broken": agg[b]["hurt"],
                     "net": agg[b]["helped"] - agg[b]["hurt"],
                     "harm_rate": agg[b]["hurt"] / agg[b]["changed"] if agg[b]["changed"] else 0.0,
                     "ceiling_recovered": agg[b]["helped"] / rec if rec else 0.0}
            for b in BUDGETS}

(HERE / f"phase44_{SPLIT}.json").write_text(json.dumps(
    {"split": SPLIT, "n_populations": len(mentions), "recoverable": recoverable,
     "alpha": ALPHA, "hops": HOPS, "random_seeds": RANDOM_SEEDS,
     "policies": {p: {str(b): v for b, v in s.items()} for p, s in report.items()},
     "strata": strata}, indent=2, default=float))
print(f"saved phase44_{SPLIT}.json")
