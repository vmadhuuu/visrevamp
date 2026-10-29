"""Phase 43: does relaxed authorization generalize, and at what damage?

Fixes two problems with a naive sweep:
  * the threshold grid must contain the frozen point exactly (0.95, 0.94), not a neighbour;
  * satisfying the harm cap IN-SAMPLE does not mean satisfying it out of sample, so the cap
    used for fitting is swept and the honest operating point is the one whose OUT-OF-FOLD harm
    rate stays at or below the frozen baseline.

EXPLORATORY, DEVELOPMENT ONLY. Held-out is not opened.
"""
import json, pickle
import numpy as np
from pathlib import Path

HERE = Path(__file__).parent
STEP = 0.01
GRID = np.round(np.arange(0.0, 1.0 + STEP / 2, STEP), 4)          # contains 0.94 and 0.95
FROZEN = (0.95, 0.94)
N = len(GRID)
rows = pickle.loads((HERE / "phase43_gates.pkl").read_bytes())


def index_of(value):
    return int(np.argmin(np.abs(GRID - value)))


def surface(subset):
    """helped/hurt/changed for EVERY (local, relative) pair, via a 2-D reverse cumulative sum.

    A cell with value v passes threshold t iff v >= t, so it contributes to every grid index
    up to floor(v/STEP). Binning then reverse-summing gives the whole surface in one pass.
    """
    totals = np.zeros((N, N, 3))
    const = np.zeros(3)
    for r in subset:
        live = ~r["already"]
        forced = r["forced"] & live
        const += (int((forced & r["after_ok"] & ~r["before_ok"]).sum()),
                  int((forced & r["before_ok"] & ~r["after_ok"]).sum()), int(forced.sum()))
        free = (~r["forced"]) & live & r["structural"]
        if not free.any():
            continue
        li = np.clip(np.floor(r["local"][free] / STEP + 1e-9).astype(int), 0, N - 1)
        ri = np.clip(np.floor(r["relative"][free] / STEP + 1e-9).astype(int), 0, N - 1)
        helped = (r["after_ok"] & ~r["before_ok"])[free].astype(float)
        hurt = (r["before_ok"] & ~r["after_ok"])[free].astype(float)
        for channel, values in enumerate((helped, hurt, np.ones(len(li)))):
            np.add.at(totals[:, :, channel], (li, ri), values)
    surf = totals[::-1, ::-1].cumsum(axis=0).cumsum(axis=1)[::-1, ::-1]
    return surf + const


def at(surf, pair):
    h, u, c = surf[index_of(pair[0]), index_of(pair[1])]
    return {"helped": int(h), "hurt": int(u), "changed": int(c), "net": int(h - u),
            "harm_rate": float(u / c) if c else 0.0, "local": pair[0], "relative": pair[1]}


def totals_of(chosen):
    h = sum(c["helped"] for c in chosen); u = sum(c["hurt"] for c in chosen)
    c_ = sum(c["changed"] for c in chosen)
    return {"helped": h, "hurt": u, "changed": c_, "net": h - u,
            "harm_rate": u / c_ if c_ else 0.0}


def solve(surfaces, cap):
    def pick(lam):
        out = []
        for surf in surfaces:
            h, u, c = surf[..., 0], surf[..., 1], surf[..., 2]
            flat = int(np.argmax((h - u) - lam * (u - cap * c)))
            i, j = divmod(flat, N)
            out.append(at(surf, (GRID[i], GRID[j])))
        return out
    if totals_of(pick(0.0))["harm_rate"] <= cap:
        return pick(0.0)
    low, high = 0.0, 1.0
    while totals_of(pick(high))["harm_rate"] > cap and high < 1e7:
        high *= 4
    for _ in range(50):
        mid = (low + high) / 2
        if totals_of(pick(mid))["harm_rate"] > cap:
            low = mid
        else:
            high = mid
    return pick(high)


def size_band(r):
    return "small" if r["size"] < 20 else "medium" if r["size"] < 100 else "large"


KEYS = {
    "P1_single_global_pair": lambda r: "all",
    "P2_by_evidence_state": lambda r: "one_sided" if r["one_sided"] else "two_sided",
    "P3_by_population_size": size_band,
    "P4_evidence_x_size": lambda r: ("one_sided" if r["one_sided"] else "two_sided") + "/" + size_band(r),
}


def grouped(subset, key):
    groups = {}
    for r in subset:
        groups.setdefault(key(r), []).append(r)
    return groups


def fit(subset, key, cap):
    groups = grouped(subset, key)
    labels = sorted(groups)
    chosen = solve([surface(groups[label]) for label in labels], cap)
    return {label: (c["local"], c["relative"]) for label, c in zip(labels, chosen)}


def apply(subset, key, thresholds):
    return totals_of([at(surface(members), thresholds.get(label, FROZEN))
                      for label, members in grouped(subset, key).items()])


whole = surface(rows)
baseline = at(whole, FROZEN)
CAP = baseline["harm_rate"]
print(f"frozen Phase 36 gates (0.95, 0.94): net={baseline['net']} helped={baseline['helped']} "
      f"hurt={baseline['hurt']} changed={baseline['changed']} harm={CAP:.4f}")

folds = np.array_split(np.random.default_rng(43).permutation(len(rows)), 5)
FIT_CAPS = [round(CAP * f, 5) for f in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)]
print(f"\nsweeping the FIT cap; the honest operating point is the largest out-of-fold net "
      f"whose out-of-fold harm rate stays <= {CAP:.4f}\n")
print(f"{'policy':26s}{'fit cap':>9}{'OOF net':>9}{'OOF hurt':>10}{'OOF harm':>10}  feasible")
frontier = {}
for name, key in KEYS.items():
    frontier[name] = []
    for cap in FIT_CAPS:
        agg = {"helped": 0, "hurt": 0, "changed": 0}
        for f in range(5):
            test = set(folds[f].tolist())
            train = [rows[i] for i in range(len(rows)) if i not in test]
            got = apply([rows[i] for i in folds[f]], key, fit(train, key, cap))
            for k in agg:
                agg[k] += got[k]
        agg["net"] = agg["helped"] - agg["hurt"]
        agg["harm_rate"] = agg["hurt"] / agg["changed"]
        ok = agg["harm_rate"] <= CAP + 1e-12
        frontier[name].append({"fit_cap": cap, **agg, "feasible": bool(ok)})
        print(f"{name:26s}{cap:9.4f}{agg['net']:9d}{agg['hurt']:10d}{agg['harm_rate']:10.4f}"
              f"  {'yes' if ok else 'NO'}")

print(f"\n{'policy':26s}{'best OOF net':>14}{'vs frozen':>11}{'OOF hurt':>10}{'fit cap':>9}")
best = {}
for name, entries in frontier.items():
    feasible = [e for e in entries if e["feasible"]]
    if feasible:
        pick = max(feasible, key=lambda e: e["net"])
        best[name] = pick
        print(f"{name:26s}{pick['net']:14d}{pick['net'] - baseline['net']:+11d}"
              f"{pick['hurt']:10d}{pick['fit_cap']:9.4f}")
    else:
        best[name] = None
        print(f"{name:26s}{'none feasible out of fold':>44s}")

payload = {"frozen": baseline, "cap": CAP, "fit_caps": FIT_CAPS,
           "frontier": frontier, "best_feasible": best,
           "grid_net": (whole[..., 0] - whole[..., 1]).tolist(),
           "grid_harm": np.divide(whole[..., 1], whole[..., 2],
                                  out=np.zeros_like(whole[..., 1]),
                                  where=whole[..., 2] > 0).tolist(),
           "grid_values": GRID.tolist()}
(HERE / "phase43_frontier.json").write_text(json.dumps(payload, indent=2, default=float))
print("\nsaved phase43_frontier.json")
