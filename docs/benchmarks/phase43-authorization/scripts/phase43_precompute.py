"""Phase 43: cache every per-cell gate quantity on the 555 development populations.

local_consistency and relative_support do not depend on the thresholds being swept
(local_consistency derives from base_include and dominance, both fixed), so they can be
computed once and the entire threshold space explored by mask arithmetic.
"""
import json, pickle
import numpy as np
from pathlib import Path

from phase42_methods import (INCLUDE_CONNECTION, LOCAL_EVIDENCE_DOMINANCE, NEIGHBORS,
                             ONE_SIDED_CONNECTION, load_adjacency, run_inference)

HERE = Path(__file__).parent
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
features = {r["mention"]: r for r in json.loads((HERE / "selector_dataset.json").read_text())}
split = {m: r["split"] for m, r in features.items()}
dev = {m: e for m, e in cache.items() if split.get(m) == "development"}
print(f"development repair populations: {len(dev)}")

rows = []
for mention, entry in dev.items():
    adjacency = load_adjacency(entry)
    n = len(entry["ids"])
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    inf = run_inference(adjacency, pos, neg)
    include = inf.support[:, 0]
    mass = inf.support.sum(axis=1)
    dominance = np.divide(include, mass, out=np.zeros(n), where=mass > 0)
    positive_class = inf.base_include & (dominance >= LOCAL_EVIDENCE_DOMINANCE)
    taught = np.zeros(n, dtype=bool); taught[pos + neg] = True
    reachable = (inf.positive_connection > 0) | (inf.negative_connection > 0)
    free = (~taught) & reachable
    peak = float(include[free].max()) if free.any() else 0.0
    relative = include / peak if peak > 0 else np.zeros(n)
    relative[taught] = 1.0
    local = np.zeros(n); count = np.zeros(n, dtype=int)
    for i in range(n):
        s, e = adjacency.indptr[i:i + 2]
        nb, w = adjacency.indices[s:e], adjacency.data[s:e]
        r = np.lexsort((nb, -w))[:NEIGHBORS]; nb, w = nb[r], w[r]
        count[i] = len(nb); total = float(w.sum())
        if total:
            local[i] = float(w[positive_class[nb]].sum()) / total
    minimum = ONE_SIDED_CONNECTION if inf.one_sided else INCLUDE_CONNECTION
    structural = (inf.base_include & (inf.positive_connection >= minimum) & (count > 0))
    feat = features.get(mention, {})
    rows.append({
        "mention": mention, "size": n, "one_sided": bool(inf.one_sided),
        "n_gold_entities": entry["n_gold_entities"],
        "pred_distinct": feat.get("pred_distinct"),
        "recoverable": entry["recoverable"],
        "teacher": taught, "forced": np.isin(np.arange(n), pos),
        "structural": structural, "local": local, "relative": relative,
        "before_ok": entry["before_ok"], "after_ok": entry["after_ok"],
        "already": entry["already"],
    })

print(f"cells: {sum(len(r['local']) for r in rows)}")
print(f"one-sided (clamped) populations: {sum(r['one_sided'] for r in rows)} / {len(rows)}")
with (HERE / "phase43_gates.pkl").open("wb") as handle:
    pickle.dump(rows, handle, protocol=pickle.HIGHEST_PROTOCOL)
print("saved phase43_gates.pkl")
