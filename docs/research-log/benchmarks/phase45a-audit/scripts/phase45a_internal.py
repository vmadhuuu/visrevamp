"""Phase 45A: corpus-internal candidate sources -- free, observable, provider-free.

Pool A: entities GRASP already predicts for OTHER cells in the same population.
Pool B: A + the wbsearchentities candidate lists of other cells in the same population.
Pool C: B + this cell's own candidate list (the Phase 45 baseline source).
"""
import json, os, pickle, sys
from collections import Counter
from pathlib import Path
import numpy as np

HERE = Path(__file__).parent
BACKEND = Path("/Users/madhu/Documents/Projects/visrevamp/backend")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{BACKEND}/data/visrevamp.db")
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "scripts"))
os.chdir(BACKEND)

import pyarrow.parquet as pq
from app.core.config import get_settings
from phase42_methods import load_adjacency, run_inference
from phase44_acquire import r1_mask

root = get_settings().mammotab_data_dir
accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                             else set(r["accepted_uris"]))
            for r in pq.read_table(root / "benchmark/semtab-2025-round-1/ground_truth/cea.parquet",
            columns=["target_id", "accepted_uris", "label_state"]).to_pylist()}
cands = pickle.loads((HERE / "phase45_candidates.pkl").read_bytes())
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
seeds = pickle.loads((HERE / "phase44_seeds.pkl").read_bytes())
split = {r["mention"]: r["split"]
         for r in json.loads((HERE / "selector_dataset.json").read_text())}
dev = [m for m in cache if split.get(m) == "development"]

hits = Counter(); tot = 0
ceiling = Counter()
for m in dev:
    e = cache[m]; A = load_adjacency(e)
    pos, neg = list(e["positives"]), list(e["negatives"])
    inf = run_inference(A, pos, neg); mask = r1_mask(A, inf, pos, neg)
    rep = mask & ~e["already"]
    ok = np.where(rep, e["after_ok"], e["before_ok"])
    ids = e["ids"]; predicted = seeds[m]["predicted"]
    pool_pred = {p for p in predicted if p}
    pool_pop_cands = set()
    for cid in ids:
        pool_pop_cands |= {x.get("uri") for x in cands.get(cid, [])}
    modes = {k: Counter() for k in ("A", "B", "C")}
    for i in np.flatnonzero(~ok):
        cid = ids[i]; fix = accepted.get(cid, set()) - {"NIL"}
        if not fix:
            continue
        tot += 1
        own = {x.get("uri") for x in cands.get(cid, [])}
        pools = {"A": pool_pred, "B": pool_pred | pool_pop_cands, "C": pool_pred | pool_pop_cands | own,
                 "own_only": own}
        for k, pool in pools.items():
            if fix & pool:
                hits[k] += 1
            if k in modes:
                for u in fix & pool:
                    modes[k][u] += 1
    for k in modes:
        ceiling[k] += modes[k].most_common(1)[0][1] if modes[k] else 0

print(f"residual fixable cells (development): {tot}\n")
print(f"{'candidate pool':56s}{'recall':>9}{'1-mode cells':>14}{'corpus F1':>12}")
labels = {"own_only": "this cell's own wbsearchentities list (Phase 45 spec)",
          "A": "entities GRASP predicts elsewhere in the population",
          "B": "A + candidate lists of other cells in the population",
          "C": "B + this cell's own list (everything free & observable)"}
for k in ("own_only", "A", "B", "C"):
    c = ceiling.get(k)
    f1 = (64272 + 1865 + c) / 84907 if c is not None else None
    print(f"{labels[k]:56s}{hits[k]/tot:9.1%}"
          + (f"{c:14d}{f1:12.4f}" if c is not None else f"{'-':>14}{'-':>12}"))
print(f"\nR1 only = 0.7789   perfect-retrieval 1-mode ceiling = 0.7919")
(HERE / "phase45a_internal.json").write_text(json.dumps(
    {"residual_fixable": tot, "recall": {k: hits[k] / tot for k in hits},
     "one_mode_cells": dict(ceiling),
     "f1": {k: (64272 + 1865 + v) / 84907 for k, v in ceiling.items()}}, indent=2))
print("saved phase45a_internal.json")
