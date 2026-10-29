"""Phase 43: where does extra benefit come from, what new damage appears, and is rpi recovered?"""
import json, pickle
import numpy as np
from pathlib import Path

HERE = Path(__file__).parent
FROZEN = (0.95, 0.94)
rows = pickle.loads((HERE / "phase43_gates.pkl").read_bytes())
by_mention = {r["mention"]: r for r in rows}


def outcome(r, lc, rs):
    live = ~r["already"]
    mask = r["structural"] & (r["local"] >= lc) & (r["relative"] >= rs)
    mask = (mask | r["forced"]) & live
    return {"helped": int((mask & r["after_ok"] & ~r["before_ok"]).sum()),
            "hurt": int((mask & r["before_ok"] & ~r["after_ok"]).sum()),
            "changed": int(mask.sum())}


def total(lc, rs):
    o = [outcome(r, lc, rs) for r in rows]
    h, u, c = (sum(x[k] for x in o) for k in ("helped", "hurt", "changed"))
    return {"helped": h, "hurt": u, "changed": c, "net": h - u,
            "harm_rate": u / c if c else 0.0}


base = total(*FROZEN)
CAP = base["harm_rate"]
print(f"frozen {FROZEN}: net={base['net']} hurt={base['hurt']} harm={CAP:.4f}")

grid = np.round(np.arange(0.0, 1.001, 0.01), 4)
best = None
for lc in grid:
    for rs in grid:
        t = total(lc, rs)
        if t["harm_rate"] <= CAP + 1e-12 and (best is None or t["net"] > best[0]["net"]):
            best = (t, float(lc), float(rs))
RELAXED = (best[1], best[2])
print(f"best in-sample global pair: local>={RELAXED[0]:.2f} relative>={RELAXED[1]:.2f} "
      f"net={best[0]['net']} (+{best[0]['net'] - base['net']}) hurt={best[0]['hurt']} "
      f"harm={best[0]['harm_rate']:.4f}")

# ----------------------------------------------------------- who gains, who breaks
gains, breaks = [], []
for r in rows:
    a, b = outcome(r, *FROZEN), outcome(r, *RELAXED)
    dn = (b["helped"] - b["hurt"]) - (a["helped"] - a["hurt"])
    dh = b["hurt"] - a["hurt"]
    if dn > 0:
        gains.append((dn, r["mention"], r["size"], r["one_sided"], r["n_gold_entities"]))
    if dh > 0:
        breaks.append((dh, r["mention"], r["size"], r["one_sided"], r["n_gold_entities"]))
gains.sort(reverse=True); breaks.sort(reverse=True)
print(f"\npopulations that gain: {len(gains)}  (total +{sum(g[0] for g in gains)} net)")
print(f"populations that newly break cells: {len(breaks)}  (total +{sum(b[0] for b in breaks)} broken)")
print(f"\n{'top gains':38s}{'size':>6}{'evidence':>12}{'gold sets':>11}{'net gain':>10}")
for dn, m, size, one, gold in gains[:10]:
    print(f"  {m[:34]:36s}{size:6d}{'one-sided' if one else 'two-sided':>12}{gold:11d}{dn:10d}")
print(f"\n{'new damage':38s}{'size':>6}{'evidence':>12}{'gold sets':>11}{'broken':>10}")
for dh, m, size, one, gold in breaks[:10]:
    print(f"  {m[:34]:36s}{size:6d}{'one-sided' if one else 'two-sided':>12}{gold:11d}{dh:10d}")

# ----------------------------------------------------------- stratified attribution
print("\nwhere the extra benefit and damage land:")
def strata(label, key):
    buckets = {}
    for r in rows:
        a, b = outcome(r, *FROZEN), outcome(r, *RELAXED)
        k = key(r)
        d = buckets.setdefault(k, {"net": 0, "hurt": 0, "helped": 0})
        d["net"] += (b["helped"] - b["hurt"]) - (a["helped"] - a["hurt"])
        d["hurt"] += b["hurt"] - a["hurt"]
        d["helped"] += b["helped"] - a["helped"]
    print(f"  by {label}:")
    for k in sorted(buckets, key=str):
        d = buckets[k]
        print(f"    {str(k):28s} net {d['net']:+5d}   newly correct {d['helped']:+5d}   "
              f"newly broken {d['hurt']:+4d}")
    return buckets

attribution = {
    "evidence_state": strata("evidence state", lambda r: "one-sided (clamped)" if r["one_sided"] else "two-sided (poisson)"),
    "size": strata("population size", lambda r: "small (<20)" if r["size"] < 20 else "medium (20-99)" if r["size"] < 100 else "large (100+)"),
    "gold_homogeneity": strata("gold homogeneity [ORACLE]", lambda r: "homogeneous" if r["n_gold_entities"] == 1 else "heterogeneous"),
}

# ----------------------------------------------------------- the named case
r = by_mention["rpi"]
print(f"\nrpi: size={r['size']} recoverable={r['recoverable']} "
      f"evidence={'one-sided' if r['one_sided'] else 'two-sided'} gold_sets={r['n_gold_entities']}")
for label, pair in (("frozen", FROZEN), ("relaxed", RELAXED)):
    o = outcome(r, *pair)
    print(f"  {label:8s} ({pair[0]:.2f}, {pair[1]:.2f})  helped={o['helped']:3d} "
          f"hurt={o['hurt']} changed={o['changed']:3d}  of {r['recoverable']} recoverable")
blocked = r["structural"] & ~r["already"] & ~r["before_ok"] & r["after_ok"] & ~(
    (r["local"] >= FROZEN[0]) & (r["relative"] >= FROZEN[1]))
print(f"  blocked recoverable cells under frozen: {int(blocked.sum())}; "
      f"their local_consistency = {r['local'][blocked].min():.3f}-{r['local'][blocked].max():.3f}, "
      f"relative_support = {r['relative'][blocked].min():.3f}-{r['relative'][blocked].max():.3f}")
threshold_needed = float(r["relative"][blocked].min())
print(f"  relative_support would have to drop to <= {threshold_needed:.3f} to recover all of them")

(HERE / "phase43_decompose.json").write_text(json.dumps(
    {"frozen": base, "relaxed_pair": RELAXED, "relaxed": best[0],
     "n_gaining": len(gains), "n_breaking": len(breaks),
     "top_gains": [{"net_gain": g[0], "mention": g[1], "size": g[2], "one_sided": g[3],
                    "gold_sets": g[4]} for g in gains[:25]],
     "top_breaks": [{"newly_broken": b[0], "mention": b[1], "size": b[2], "one_sided": b[3],
                     "gold_sets": b[4]} for b in breaks[:25]],
     "attribution": attribution,
     "rpi": {"frozen": outcome(r, *FROZEN), "relaxed": outcome(r, *RELAXED),
             "recoverable": r["recoverable"], "size": r["size"],
             "blocked_under_frozen": int(blocked.sum()),
             "relative_support_needed": threshold_needed}}, indent=2, default=float))
print("\nsaved phase43_decompose.json")
