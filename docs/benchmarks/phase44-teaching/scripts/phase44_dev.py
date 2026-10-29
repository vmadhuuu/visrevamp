"""Phase 44: select the two UHerding knobs on DEVELOPMENT only, then freeze."""
import json, pickle, time
import numpy as np
from pathlib import Path

from phase42_methods import load_adjacency
from phase44_acquire import choose, kernel, simulate

HERE = Path(__file__).parent
BUDGETS = {2: 1, 3: 2, 5: 4}                      # judgments -> extra queries after the seed
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
seeds = pickle.loads((HERE / "phase44_seeds.pkl").read_bytes())
split = {r["mention"]: r["split"]
         for r in json.loads((HERE / "selector_dataset.json").read_text())}
dev = [m for m in cache if split.get(m) == "development"]
print(f"development populations: {len(dev)}")

ALPHAS, HOPS = [0.5, 1.0, 2.0], [1, 2]
results, started = {}, time.time()
for hops in HOPS:
    kernels = {m: kernel(load_adjacency(cache[m]), hops) for m in dev}
    for alpha in ALPHAS:
        agg = {b: {"helped": 0, "hurt": 0, "changed": 0} for b in BUDGETS}
        for m in dev:
            entry, adjacency = cache[m], load_adjacency(cache[m])
            seed = seeds[m]["seed_index"]
            picks = choose(entry, adjacency, seed, "uherding", max(BUDGETS.values()),
                           K=kernels[m], alpha=alpha)
            for budget, extras in BUDGETS.items():
                got = simulate(entry, adjacency, seed, picks[:extras])
                for k in agg[budget]:
                    agg[budget][k] += got[k]
        for b in agg:
            agg[b]["net"] = agg[b]["helped"] - agg[b]["hurt"]
            agg[b]["harm_rate"] = agg[b]["hurt"] / agg[b]["changed"] if agg[b]["changed"] else 0.0
        results[f"alpha={alpha},hops={hops}"] = agg
        print(f"  alpha={alpha:<4} hops={hops}  " + "  ".join(
            f"B{b}: net={agg[b]['net']:5d} harm={agg[b]['harm_rate']:.4f}" for b in BUDGETS)
            + f"   [{time.time() - started:.0f}s]", flush=True)

best = max(results, key=lambda k: results[k][3]["net"])
print(f"\nfrozen on development (selected by net benefit at budget 3): {best}")
(HERE / "phase44_dev.json").write_text(json.dumps(
    {"grid": results, "frozen": best, "budgets": BUDGETS, "n_development": len(dev)},
    indent=2, default=float))
print("saved phase44_dev.json")
