"""Phase 43: the one interpretable policy the decomposition actually motivates.

Benefit from relaxation is concentrated in ONE-SIDED (clamped) populations (+115 net, +2 broken)
and damage in TWO-SIDED (Poisson) ones (+6 broken for +32 net). There is a structural reason:
relative_support is a cell's support divided by the population peak, and clamped support decays
with population size while Poisson support is already normalized by its own spread. One
threshold cannot mean the same thing in both regimes.

So: relax ONLY the one-sided branch, hold two-sided at the frozen gates, cross-validate over 10
fold assignments. The mirrored control (relax only two-sided) shows whether the asymmetry is real.
"""
import json, pickle
import numpy as np
from pathlib import Path

HERE = Path(__file__).parent
FROZEN = (0.95, 0.94)
STEP = 0.01
GRID = np.round(np.arange(0.0, 1.0 + STEP / 2, STEP), 4)
N = len(GRID)
SEEDS, FOLDS = 10, 5
rows = pickle.loads((HERE / "phase43_gates.pkl").read_bytes())
FI, FJ = int(np.argmin(np.abs(GRID - FROZEN[0]))), int(np.argmin(np.abs(GRID - FROZEN[1])))


def surface(subset):
    totals, const = np.zeros((N, N, 3)), np.zeros(3)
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
        for channel, values in enumerate((
                (r["after_ok"] & ~r["before_ok"])[free].astype(float),
                (r["before_ok"] & ~r["after_ok"])[free].astype(float),
                np.ones(int(free.sum())))):
            np.add.at(totals[:, :, channel], (li, ri), values)
    return totals[::-1, ::-1].cumsum(axis=0).cumsum(axis=1)[::-1, ::-1] + const


def split_branches(subset):
    one = [r for r in subset if r["one_sided"]]
    two = [r for r in subset if not r["one_sided"]]
    return surface(one), surface(two)


def choose(free_surf, fixed_at_frozen, cap):
    """Best (local, relative) for the free branch, with the other branch frozen."""
    h = free_surf[..., 0] + fixed_at_frozen[0]
    u = free_surf[..., 1] + fixed_at_frozen[1]
    c = free_surf[..., 2] + fixed_at_frozen[2]
    harm = np.divide(u, c, out=np.full_like(u, np.inf), where=c > 0)
    net = h - u
    feasible = harm <= cap + 1e-12
    if not feasible.any():
        return FROZEN
    masked = np.where(feasible, net, -np.inf)
    i, j = divmod(int(np.argmax(masked)), N)
    return (float(GRID[i]), float(GRID[j]))


def score(subset, one_pair, two_pair):
    so, st = split_branches(subset)
    i1, j1 = int(np.argmin(np.abs(GRID - one_pair[0]))), int(np.argmin(np.abs(GRID - one_pair[1])))
    i2, j2 = int(np.argmin(np.abs(GRID - two_pair[0]))), int(np.argmin(np.abs(GRID - two_pair[1])))
    h, u, c = so[i1, j1] + st[i2, j2]
    return {"helped": int(h), "hurt": int(u), "changed": int(c), "net": int(h - u),
            "harm_rate": float(u / c) if c else 0.0}


baseline = score(rows, FROZEN, FROZEN)
CAP = baseline["harm_rate"]
print(f"frozen: net={baseline['net']} hurt={baseline['hurt']} changed={baseline['changed']} "
      f"harm={CAP:.4f}\n")

report = {"frozen": baseline, "cap": CAP, "policies": {}}
for name, free in (("relax_one_sided_only", "one"), ("relax_two_sided_only", "two")):
    so, st = split_branches(rows)
    fixed = st[FI, FJ] if free == "one" else so[FI, FJ]
    pair = choose(so if free == "one" else st, fixed, CAP)
    one_pair, two_pair = (pair, FROZEN) if free == "one" else (FROZEN, pair)
    got = score(rows, one_pair, two_pair)
    print(f"{name}")
    print(f"  in-sample: {free}-sided -> local>={pair[0]:.2f} relative>={pair[1]:.2f}   "
          f"net={got['net']} (+{got['net'] - baseline['net']}) hurt={got['hurt']} "
          f"harm={got['harm_rate']:.4f}")
    nets, hurts, harms, feasible = [], [], [], 0
    for seed in range(SEEDS):
        folds = np.array_split(np.random.default_rng(2000 + seed).permutation(len(rows)), FOLDS)
        agg = np.zeros(3)
        for f in range(FOLDS):
            test = set(folds[f].tolist())
            train = [rows[i] for i in range(len(rows)) if i not in test]
            so_t, st_t = split_branches(train)
            fixed_t = st_t[FI, FJ] if free == "one" else so_t[FI, FJ]
            p = choose(so_t if free == "one" else st_t, fixed_t, CAP)
            op, tp = (p, FROZEN) if free == "one" else (FROZEN, p)
            g = score([rows[i] for i in folds[f]], op, tp)
            agg += (g["helped"], g["hurt"], g["changed"])
        nets.append(agg[0] - agg[1]); hurts.append(agg[1]); harms.append(agg[1] / agg[2])
        feasible += agg[1] / agg[2] <= CAP + 1e-12
    print(f"  out-of-fold over {SEEDS} seeds: net={np.mean(nets):.0f}+-{np.std(nets, ddof=1):.0f} "
          f"({np.mean(nets) - baseline['net']:+.0f} vs frozen)  hurt={np.mean(hurts):.1f} "
          f"(frozen {baseline['hurt']})  harm={np.mean(harms):.4f}+-{np.std(harms, ddof=1):.4f}  "
          f"feasible {feasible}/{SEEDS} seeds\n")
    report["policies"][name] = {
        "in_sample_pair": list(pair), "in_sample": got,
        "out_of_fold": {"net_mean": float(np.mean(nets)), "net_sd": float(np.std(nets, ddof=1)),
                        "hurt_mean": float(np.mean(hurts)), "harm_mean": float(np.mean(harms)),
                        "harm_sd": float(np.std(harms, ddof=1)),
                        "seeds_feasible": int(feasible), "seeds": SEEDS}}

(HERE / "phase43_targeted.json").write_text(json.dumps(report, indent=2, default=float))
print("saved phase43_targeted.json")
