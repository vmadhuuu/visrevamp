"""Recover the seed cell (the one the reviewer corrects first) for each cached population."""
import os, sys, json, pickle
from pathlib import Path

os.environ.setdefault("DATABASE_URL",
                      "sqlite:////Users/madhu/Documents/Projects/visrevamp/backend/data/visrevamp.db")
BACKEND = Path("/Users/madhu/Documents/Projects/visrevamp/backend")
sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "scripts"))
os.chdir(BACKEND)

import pyarrow.parquet as pq
from evaluate_boundary_refinement import order_key
from app.core.config import get_settings

HERE = Path("/private/tmp/claude-501/-Users-madhu-Documents-Projects-visrevamp/"
            "47ffb780-b9c2-4e69-9439-7cb8176b1089/scratchpad")
root = get_settings().mammotab_data_dir
bench = root / "benchmark/semtab-2025-round-1"
gold = pq.read_table(bench / "ground_truth/cea.parquet",
                     columns=["target_id", "accepted_uris", "label_state"]).to_pylist()
accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                             else set(r["accepted_uris"])) for r in gold}
preds = pq.read_table(root / "external_baselines/adfr_grasp_published/predictions.parquet",
                      columns=["target_id", "predicted_entity_uri"]).to_pylist()
prediction = {f"mammotab25:{r['target_id']}": (r["predicted_entity_uri"] or "") for r in preds}

cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
out, mismatched = {}, 0
for mention, entry in cache.items():
    ids = entry["ids"]
    wrong = [i for i in sorted(ids, key=order_key)
             if prediction.get(i) and prediction[i] not in accepted[i]]
    seed = wrong[0]
    index = ids.index(seed)
    pool = sorted((i for i in ids if i != seed), key=lambda i: order_key(f"{seed}:{i}"))
    out[mention] = {"seed_index": index,
                    "hash_order": [ids.index(i) for i in pool],
                    "predicted": [prediction.get(i, "") for i in ids]}
    if index not in set(entry["positives"]) | set(entry["negatives"]):
        mismatched += 1
print(f"recovered seeds for {len(out)} populations; "
      f"seeds not in the cached teaching set: {mismatched}")
with (HERE / "phase44_seeds.pkl").open("wb") as handle:
    pickle.dump(out, handle, protocol=pickle.HIGHEST_PROTOCOL)
print("saved phase44_seeds.pkl")
