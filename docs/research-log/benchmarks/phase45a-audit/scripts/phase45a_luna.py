"""Phase 45A: does LUNA (the project's own second annotation system) raise candidate recall?"""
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
luna = {f"mammotab25:{r['target_id']}": (r["luna_predicted_entity_uri"] or "") for r in
        pq.read_table(root / "external_baselines/adfr_grasp_published/evaluation/targets.parquet",
        columns=["target_id", "luna_predicted_entity_uri"]).to_pylist()}
cands = pickle.loads((HERE / "phase45_candidates.pkl").read_bytes())
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
split = {r["mention"]: r["split"]
         for r in json.loads((HERE / "selector_dataset.json").read_text())}
dev = [m for m in cache if split.get(m) == "development"]

tot = luna_hit = cand_hit = union_hit = reach_union = 0
for m in dev:
    e = cache[m]; A = load_adjacency(e)
    pos, neg = list(e["positives"]), list(e["negatives"])
    inf = run_inference(A, pos, neg); mask = r1_mask(A, inf, pos, neg)
    rep = mask & ~e["already"]
    ok = np.where(rep, e["after_ok"], e["before_ok"])
    modes = Counter()
    for i in np.flatnonzero(~ok):
        cid = e["ids"][i]; fix = accepted.get(cid, set()) - {"NIL"}
        if not fix:
            continue
        tot += 1
        c = {x.get("uri") for x in cands.get(cid, [])}
        l = {luna.get(cid, "")} - {""}
        cand_hit += bool(c & fix); luna_hit += bool(l & fix); union_hit += bool((c | l) & fix)
        for u in fix & (c | l):
            modes[u] += 1
    reach_union += modes.most_common(1)[0][1] if modes else 0

print(f"residual fixable cells (development): {tot}")
print(f"  correct entity in wbsearchentities candidates : {cand_hit:5d} ({cand_hit/tot:5.1%})")
print(f"  correct entity is LUNA's prediction           : {luna_hit:5d} ({luna_hit/tot:5.1%})")
print(f"  union of the two                              : {union_hit:5d} ({union_hit/tot:5.1%})")
print(f"\none-secondary-mode ceiling under the UNION source: +{reach_union} cells "
      f"-> corpus F1 {(64272 + 1865 + reach_union) / 84907:.4f}  (R1-only = 0.7789)")
(HERE / "phase45a_luna.json").write_text(json.dumps(
    {"residual_fixable": tot, "candidates_hit": cand_hit, "luna_hit": luna_hit,
     "union_hit": union_hit, "union_one_mode_cells": reach_union,
     "union_f1": (64272 + 1865 + reach_union) / 84907}, indent=2))
print("saved phase45a_luna.json")
