"""Phase 43: candidate authorization policies under a GLOBAL harm-rate constraint.

The objective is: maximize total net beneficial repairs subject to
    total_hurt / total_changed <= frozen baseline harm rate.
Equivalently sum_g (hurt_g - CAP * changed_g) <= 0, which is a multiple-choice knapsack.
It is solved exactly by a Lagrangian sweep: for a multiplier lambda each stratum picks its own
threshold pair independently, and lambda is raised until the global constraint binds.

EXPLORATORY, DEVELOPMENT ONLY. In-sample figures are reported alongside 5-fold out-of-fold
figures so the overfitting in a 2,601-point grid search is visible.
"""
import json, pickle
import numpy as np
from pathlib import Path

HERE = Path(__file__).parent
FROZEN = (0.95, 0.94)
GRID = np.round(np.arange(0.0, 1.0001, 0.02), 4)
rows = pickle.loads((HERE / "phase43_gates.pkl").read_bytes())


def cells(subset):
    const = np.zeros(3)
    local, relative, helped, hurt, changed = [], [], [], [], []
    for r in subset:
        live = ~r["already"]
        forced = r["forced"] & live
        const += (int((forced & r["after_ok"] & ~r["before_ok"]).sum()),
                  int((forced & r["before_ok"] & ~r["after_ok"]).sum()), int(forced.sum()))
        free = (~r["forced"]) & live & r["structural"]
        local.append(r["local"][free]); relative.append(r["relative"][free])
        helped.append((r["after_ok"] & ~r["before_ok"])[free])
        hurt.append((r["before_ok"] & ~r["after_ok"])[free])
        changed.append(np.ones(int(free.sum()), dtype=bool))
    return {"const": const, "local": np.concatenate(local), "relative": np.concatenate(relative),
            "helped": np.concatenate(helped).astype(float),
            "hurt": np.concatenate(hurt).astype(float),
            "changed": np.concatenate(changed).astype(float)}


def surface(data):
    """helped / hurt / changed for every (local, relative) pair on the grid."""
    out = np.zeros((len(GRID), len(GRID), 3))
    for i, lc in enumerate(GRID):
        keep_local = data["local"] >= lc
        for j, rs in enumerate(GRID):
            pick = keep_local & (data["relative"] >= rs)
            out[i, j] = (data["helped"][pick].sum(), data["hurt"][pick].sum(),
                         data["changed"][pick].sum())
    return out + data["const"]


def at(surf, pair):
    i = int(np.argmin(np.abs(GRID - pair[0]))); j = int(np.argmin(np.abs(GRID - pair[1])))
    h, u, c = surf[i, j]
    return {"helped": int(h), "hurt": int(u), "changed": int(c), "net": int(h - u),
            "harm_rate": float(u / c) if c else 0.0, "local": float(GRID[i]),
            "relative": float(GRID[j])}


def totals(chosen):
    h = sum(c["helped"] for c in chosen); u = sum(c["hurt"] for c in chosen)
    c_ = sum(c["changed"] for c in chosen)
    return {"helped": h, "hurt": u, "changed": c_, "net": h - u,
            "harm_rate": u / c_ if c_ else 0.0}


def solve(surfaces, cap):
    """Lagrangian sweep over the global harm constraint."""
    def pick(lam):
        chosen = []
        for surf in surfaces:
            h, u, c = surf[..., 0], surf[..., 1], surf[..., 2]
            objective = (h - u) - lam * (u - cap * c)
            flat = int(np.argmax(objective))
            i, j = divmod(flat, len(GRID))
            chosen.append(at(surf, (GRID[i], GRID[j])))
        return chosen
    low, high = 0.0, 1.0
    if totals(pick(0.0))["harm_rate"] <= cap:
        return pick(0.0)
    while totals(pick(high))["harm_rate"] > cap and high < 1e6:
        high *= 4
    for _ in range(60):
        mid = (low + high) / 2
        if totals(pick(mid))["harm_rate"] > cap:
            low = mid
        else:
            high = mid
    return pick(high)


def size_band(r):
    return "small" if r["size"] < 20 else "medium" if r["size"] < 100 else "large"


POLICIES = {
    "P0_frozen_phase36": None,
    "P1_single_global_pair": lambda r: "all",
    "P2_by_evidence_state": lambda r: "one_sided" if r["one_sided"] else "two_sided",
    "P3_by_population_size": size_band,
    "P4_evidence_x_size": lambda r: ("one_sided" if r["one_sided"] else "two_sided") + "/" + size_band(r),
    "P5_ORACLE_by_gold_homogeneity": lambda r: "homogeneous" if r["n_gold_entities"] == 1 else "heterogeneous",
}
DEPLOYABLE = {"P0_frozen_phase36": True, "P1_single_global_pair": True,
              "P2_by_evidence_state": True, "P3_by_population_size": True,
              "P4_evidence_x_size": True, "P5_ORACLE_by_gold_homogeneity": False}


def fit(subset, key, cap):
    if key is None:
        return {"all": FROZEN}
    groups = {}
    for r in subset:
        groups.setdefault(key(r), []).append(r)
    labels = sorted(groups)
    chosen = solve([surface(cells(groups[label])) for label in labels], cap)
    return {label: (c["local"], c["relative"]) for label, c in zip(labels, chosen)}


def apply(subset, key, thresholds):
    groups = {}
    for r in subset:
        groups.setdefault("all" if key is None else key(r), []).append(r)
    chosen = []
    for label, members in groups.items():
        pair = thresholds.get(label, FROZEN)
        chosen.append(at(surface(cells(members)), pair))
    return totals(chosen)


baseline = apply(rows, None, {"all": FROZEN})
CAP = baseline["harm_rate"]
print(f"frozen Phase 36 gates {FROZEN}: net={baseline['net']} helped={baseline['helped']} "
      f"hurt={baseline['hurt']} changed={baseline['changed']} harm={CAP:.4f}")
print(f"global harm-rate cap: {CAP:.4f}\n")

report = {"frozen": baseline, "cap": CAP, "policies": {}}
for name, key in POLICIES.items():
    thresholds = fit(rows, key, CAP)
    insample = apply(rows, key, thresholds)
    folds = np.array_split(np.random.default_rng(43).permutation(len(rows)), 5)
    oof = []
    for f in range(5):
        test_idx = folds[f]
        train = [rows[i] for i in range(len(rows)) if i not in set(test_idx.tolist())]
        oof.append(apply([rows[i] for i in test_idx], key, fit(train, key, CAP)))
    out_of_fold = {k: sum(o[k] for o in oof) for k in ("helped", "hurt", "changed")}
    out_of_fold["net"] = out_of_fold["helped"] - out_of_fold["hurt"]
    out_of_fold["harm_rate"] = out_of_fold["hurt"] / out_of_fold["changed"]
    report["policies"][name] = {"deployable": DEPLOYABLE[name],
                                "thresholds": {k: list(v) for k, v in thresholds.items()},
                                "in_sample": insample, "out_of_fold": out_of_fold}
    flag = "" if DEPLOYABLE[name] else "   [ORACLE - not deployable]"
    print(f"{name:32s} in-sample net={insample['net']:5d} (+{insample['net']-baseline['net']:4d}) "
          f"harm={insample['harm_rate']:.4f} | out-of-fold net={out_of_fold['net']:5d} "
          f"(+{out_of_fold['net']-baseline['net']:4d}) harm={out_of_fold['harm_rate']:.4f}{flag}")
    for label, pair in sorted(thresholds.items()):
        print(f"     {label:24s} local>={pair[0]:.2f}  relative>={pair[1]:.2f}")

(HERE / "phase43_policies.json").write_text(json.dumps(report, indent=2, default=float))
print("\nsaved phase43_policies.json")
