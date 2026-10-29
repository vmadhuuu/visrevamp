"""Phase 43: the local_consistency x relative_support threshold space, development only.

EXPLORATORY. Every number here is in-sample on the 555 development populations unless it is
explicitly labelled out-of-fold. Held-out is not opened in this phase.
"""
import json, pickle
import numpy as np
from pathlib import Path

HERE = Path(__file__).parent
FROZEN_LOCAL, FROZEN_RELATIVE = 0.95, 0.94
GRID = np.round(np.arange(0.0, 1.0001, 0.02), 4)
rows = pickle.loads((HERE / "phase43_gates.pkl").read_bytes())


def flatten(subset):
    """Constant (forced-teacher) contribution plus per-cell threshold-dependent arrays."""
    const = {"helped": 0, "hurt": 0, "changed": 0}
    local, relative, helped, hurt, changed = [], [], [], [], []
    for r in subset:
        live = ~r["already"]
        forced = r["forced"] & live
        const["changed"] += int(forced.sum())
        const["helped"] += int((forced & r["after_ok"] & ~r["before_ok"]).sum())
        const["hurt"] += int((forced & r["before_ok"] & ~r["after_ok"]).sum())
        free = (~r["forced"]) & live & r["structural"]
        local.append(r["local"][free]); relative.append(r["relative"][free])
        helped.append((r["after_ok"] & ~r["before_ok"])[free])
        hurt.append((r["before_ok"] & ~r["after_ok"])[free])
        changed.append(np.ones(int(free.sum()), dtype=bool))
    return (const, np.concatenate(local), np.concatenate(relative),
            np.concatenate(helped), np.concatenate(hurt), np.concatenate(changed))


def score(flat, lc, rs):
    const, local, relative, helped, hurt, changed = flat
    pick = (local >= lc) & (relative >= rs)
    h = const["helped"] + int(helped[pick].sum())
    u = const["hurt"] + int(hurt[pick].sum())
    c = const["changed"] + int(changed[pick].sum())
    return {"helped": h, "hurt": u, "net": h - u, "changed": c,
            "harm_rate": u / c if c else 0.0}


def best_pair(flat, harm_cap):
    best, grid = None, np.zeros((len(GRID), len(GRID), 2))
    for i, lc in enumerate(GRID):
        for j, rs in enumerate(GRID):
            s = score(flat, lc, rs)
            grid[i, j] = (s["net"], s["harm_rate"])
            if s["harm_rate"] <= harm_cap + 1e-12 and (best is None or s["net"] > best[0]["net"]):
                best = (s, float(lc), float(rs))
    return best, grid


all_flat = flatten(rows)
frozen = score(all_flat, FROZEN_LOCAL, FROZEN_RELATIVE)
print(f"frozen gates ({FROZEN_LOCAL}, {FROZEN_RELATIVE}): net={frozen['net']} "
      f"helped={frozen['helped']} hurt={frozen['hurt']} harm={frozen['harm_rate']:.4f}")
CAP = frozen["harm_rate"]
print(f"harm-rate cap (frozen baseline): {CAP:.4f}\n")

(best, grid) = best_pair(all_flat, CAP)
print(f"best GLOBAL pair: local>={best[1]:.2f} relative>={best[2]:.2f} -> "
      f"net={best[0]['net']} (+{best[0]['net'] - frozen['net']}) "
      f"helped={best[0]['helped']} hurt={best[0]['hurt']} harm={best[0]['harm_rate']:.4f}")

# ---------------------------------------------------- stratified: is one pair enough?
def stratify(name, key, deployable):
    print(f"\n--- stratified by {name} ({'OBSERVABLE' if deployable else 'ORACLE, not deployable'}) ---")
    groups, out = {}, {}
    for r in rows:
        groups.setdefault(key(r), []).append(r)
    total = {"helped": 0, "hurt": 0, "changed": 0}
    for label in sorted(groups, key=str):
        flat = flatten(groups[label])
        fz = score(flat, FROZEN_LOCAL, FROZEN_RELATIVE)
        bp, _ = best_pair(flat, CAP)
        if bp is None:
            bp = (fz, FROZEN_LOCAL, FROZEN_RELATIVE)
        out[str(label)] = {"n_populations": len(groups[label]), "frozen": fz,
                           "best_local": bp[1], "best_relative": bp[2], "best": bp[0]}
        for k in total:
            total[k] += bp[0][k]
        print(f"  {str(label):28s} n={len(groups[label]):4d}  frozen net={fz['net']:5d}  "
              f"best ({bp[1]:.2f}, {bp[2]:.2f}) net={bp[0]['net']:5d}  "
              f"(+{bp[0]['net'] - fz['net']:4d})  harm={bp[0]['harm_rate']:.4f}")
    combined = {"helped": total["helped"], "hurt": total["hurt"], "changed": total["changed"],
                "net": total["helped"] - total["hurt"],
                "harm_rate": total["hurt"] / total["changed"] if total["changed"] else 0.0}
    print(f"  {'COMBINED (per-group gates)':28s}            "
          f"net={combined['net']:5d} (+{combined['net'] - frozen['net']} vs frozen, "
          f"+{combined['net'] - best[0]['net']} vs best global)  harm={combined['harm_rate']:.4f}")
    return {"groups": out, "combined": combined, "deployable": deployable}


def size_band(r):
    return "small (<20)" if r["size"] < 20 else "medium (20-99)" if r["size"] < 100 else "large (100+)"


strata = {
    "evidence_state": stratify("evidence state", lambda r: "one_sided (clamped)"
                               if r["one_sided"] else "two_sided (poisson)", True),
    "population_size": stratify("population size", size_band, True),
    "evidence_x_size": stratify("evidence state x size",
                                lambda r: ("one-sided " if r["one_sided"] else "two-sided ")
                                + size_band(r), True),
    "gold_homogeneity": stratify("gold homogeneity", lambda r: "homogeneous"
                                 if r["n_gold_entities"] == 1 else "heterogeneous", False),
}

payload = {"frozen": frozen, "harm_cap": CAP, "grid_values": GRID.tolist(),
           "grid_net": grid[:, :, 0].tolist(), "grid_harm": grid[:, :, 1].tolist(),
           "best_global": {"local": best[1], "relative": best[2], **best[0]},
           "strata": strata, "n_populations": len(rows)}
(HERE / "phase43_sweep.json").write_text(json.dumps(payload, indent=2, default=float))
print("\nsaved phase43_sweep.json")
