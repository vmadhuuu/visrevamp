"""Phase 45A: the RETRIEVAL-LIMITED ceiling -- what is reachable given the candidates that exist."""
import json, os, pickle, sys
from collections import Counter
from pathlib import Path
import numpy as np

os.environ.setdefault("DATABASE_URL",
                      "sqlite:////Users/madhu/Documents/Projects/visrevamp/backend/data/visrevamp.db")
BACKEND = Path("/Users/madhu/Documents/Projects/visrevamp/backend")
sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "scripts"))
HERE = Path(__file__).parent
os.chdir(BACKEND)

import pyarrow.parquet as pq
from app.core.config import get_settings
from phase42_methods import load_adjacency, run_inference
from phase44_acquire import r1_mask

BASELINE_CORRECT, TOTAL = 64272, 84907
root = get_settings().mammotab_data_dir
accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                             else set(r["accepted_uris"]))
            for r in pq.read_table(root / "benchmark/semtab-2025-round-1/ground_truth/cea.parquet",
                                   columns=["target_id", "accepted_uris", "label_state"]).to_pylist()}
cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
cands = pickle.loads((HERE / "phase45_candidates.pkl").read_bytes())
split = {r["mention"]: r["split"]
         for r in json.loads((HERE / "selector_dataset.json").read_text())}
dev = [m for m in cache if split.get(m) == "development"]

r1_net = 0
oracle_one = oracle_two = reach_one = reach_two = 0
pops_reachable = 0
for mention in dev:
    entry = cache[mention]
    adjacency = load_adjacency(entry)
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    inference = run_inference(adjacency, pos, neg)
    mask = r1_mask(adjacency, inference, pos, neg)
    live = ~entry["already"]
    repaired = mask & live
    r1_net += int((repaired & entry["after_ok"] & ~entry["before_ok"]).sum()) \
        - int((repaired & entry["before_ok"] & ~entry["after_ok"]).sum())
    correct_after = np.where(repaired, entry["after_ok"], entry["before_ok"])
    ids = entry["ids"]
    oracle_modes, reachable_modes = Counter(), Counter()
    for i in np.flatnonzero(~correct_after):
        fix = accepted.get(ids[i], set()) - {"NIL"}
        if not fix:
            continue
        for uri in fix:
            oracle_modes[uri] += 1
        # RETRIEVAL-LIMITED: the entity must actually appear in this cell's candidate list
        retrieved = {c.get("uri") for c in cands.get(ids[i], [])}
        for uri in fix & retrieved:
            reachable_modes[uri] += 1
    oracle_one += oracle_modes.most_common(1)[0][1] if oracle_modes else 0
    oracle_two += sum(c for _, c in oracle_modes.most_common(2))
    reach_one += reachable_modes.most_common(1)[0][1] if reachable_modes else 0
    reach_two += sum(c for _, c in reachable_modes.most_common(2))
    pops_reachable += bool(reachable_modes)

def f1(extra):
    return (BASELINE_CORRECT + r1_net + extra) / TOTAL

print(f"development populations: {len(dev)}")
print(f"R1 first-repair contribution on development: +{r1_net} cells\n")
print(f"{'scenario':52s}{'cells':>8}{'corpus F1':>12}{'vs R1 only':>13}")
print(f"{'GRASP baseline':52s}{0:>8}{BASELINE_CORRECT / TOTAL:12.4f}{'':>13}")
print(f"{'R1 only (confirmed)':52s}{r1_net:>8}{f1(0):12.4f}{'':>13}")
print(f"{'+ 1 secondary mode, PERFECT retrieval':52s}{oracle_one:>8}{f1(oracle_one):12.4f}"
      f"{f1(oracle_one) - f1(0):+13.4f}")
print(f"{'+ 2 secondary modes, PERFECT retrieval':52s}{oracle_two:>8}{f1(oracle_two):12.4f}"
      f"{f1(oracle_two) - f1(0):+13.4f}")
print(f"{'+ 1 secondary mode, ACTUAL retrieval':52s}{reach_one:>8}{f1(reach_one):12.4f}"
      f"{f1(reach_one) - f1(0):+13.4f}")
print(f"{'+ 2 secondary modes, ACTUAL retrieval':52s}{reach_two:>8}{f1(reach_two):12.4f}"
      f"{f1(reach_two) - f1(0):+13.4f}")
print(f"\npopulations where ANY correct secondary entity was retrieved: "
      f"{pops_reachable}/{len(dev)} ({pops_reachable/len(dev):.1%})")
print(f"retrieval-limited fraction of the one-mode ceiling: "
      f"{reach_one / oracle_one:.1%}" if oracle_one else "")
print(f"\nNOTE: the ACTUAL-retrieval rows still assume a PERFECT reranker, PERFECT grouping,")
print(f"PERFECT boundary and oracle acceptance. They are an upper bound on Phase 45, not a forecast.")

(HERE / "phase45a_reachable.json").write_text(json.dumps({
    "n_development": len(dev), "r1_net": r1_net,
    "oracle_one_mode": oracle_one, "oracle_two_modes": oracle_two,
    "reachable_one_mode": reach_one, "reachable_two_modes": reach_two,
    "populations_with_retrieved_secondary": pops_reachable,
    "f1": {"baseline": BASELINE_CORRECT / TOTAL, "r1_only": f1(0),
           "oracle_one": f1(oracle_one), "oracle_two": f1(oracle_two),
           "reachable_one": f1(reach_one), "reachable_two": f1(reach_two)}},
    indent=2, default=float))
print("saved phase45a_reachable.json")
