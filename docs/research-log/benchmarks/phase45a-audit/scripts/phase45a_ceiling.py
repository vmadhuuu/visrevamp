"""Phase 45A: what is actually reachable? Ceiling accounting + candidate recall.

Development only. Gold is used for EVALUATION and ceiling accounting only -- never as a
candidate source, never as a retrieval index.
"""
import json, os, pickle, sys
from collections import Counter, defaultdict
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
from phase42_methods import load_adjacency
from phase44_acquire import r1_mask
from phase42_methods import run_inference

BASELINE_CORRECT, TOTAL = 64272, 84907
root = get_settings().mammotab_data_dir
bench = root / "benchmark/semtab-2025-round-1"
gold_rows = pq.read_table(bench / "ground_truth/cea.parquet",
                          columns=["target_id", "accepted_uris", "label_state"]).to_pylist()
accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                             else set(r["accepted_uris"])) for r in gold_rows}

cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
candidates = pickle.loads((HERE / "phase45_candidates.pkl").read_bytes())
split = {r["mention"]: r["split"]
         for r in json.loads((HERE / "selector_dataset.json").read_text())}
dev = [m for m in cache if split.get(m) == "development"]
print(f"development repair populations: {len(dev)}\n")

stats = Counter()
per_population = {}
residual_cells = []
for mention in dev:
    entry = cache[mention]
    adjacency = load_adjacency(entry)
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    inference = run_inference(adjacency, pos, neg)
    mask = r1_mask(adjacency, inference, pos, neg)
    live = ~entry["already"]
    repaired = mask & live
    # post-R1 correctness of every cell
    correct_after = np.where(repaired, entry["after_ok"], entry["before_ok"])
    residual = ~correct_after
    ids = entry["ids"]
    modes = Counter()
    for i in np.flatnonzero(residual):
        fix = accepted.get(ids[i], set()) - {"NIL"}
        if not fix:
            stats["residual_nil_or_unfixable"] += 1
            continue
        for uri in fix:
            modes[uri] += 1
        residual_cells.append((mention, ids[i], frozenset(fix)))
    ranked = modes.most_common()
    per_population[mention] = {
        "size": len(ids), "residual": int(residual.sum()),
        "distinct_secondary_modes": len(ranked),
        "top1_mode_cells": ranked[0][1] if ranked else 0,
        "top2_mode_cells": sum(c for _, c in ranked[:2]),
        "top1_uri": ranked[0][0] if ranked else None,
        "n_gold_entities": entry["n_gold_entities"],
        "heterogeneous": entry["n_gold_entities"] > 1,
    }
    stats["residual_total"] += int(residual.sum())
    if ranked:
        stats["populations_with_a_secondary_mode"] += 1
    if len(ranked) >= 2:
        stats["populations_with_two_or_more_modes"] += 1

pp = per_population
hetero = [m for m in dev if pp[m]["heterogeneous"]]
print(f"residual incorrect cells after R1: {stats['residual_total']}")
print(f"  of which NIL / unfixable by any single entity: {stats['residual_nil_or_unfixable']}")
print(f"populations with >=1 secondary mode: {stats['populations_with_a_secondary_mode']}/{len(dev)}")
print(f"populations with >=2 secondary modes: {stats['populations_with_two_or_more_modes']}/{len(dev)}")
print(f"heterogeneous populations: {len(hetero)}; "
      f"of those with a secondary mode: {sum(1 for m in hetero if pp[m]['top1_mode_cells'])}")

one = sum(pp[m]["top1_mode_cells"] for m in dev)
two = sum(pp[m]["top2_mode_cells"] for m in dev)
print(f"\nCEILING (perfect proposal, perfect boundary, zero damage, oracle acceptance):")
print(f"  one secondary mode per population:  +{one} cells  -> corpus F1 "
      f"{(BASELINE_CORRECT + one) / TOTAL:.4f} (from development populations alone)")
print(f"  two secondary modes per population: +{two} cells  -> corpus F1 "
      f"{(BASELINE_CORRECT + two) / TOTAL:.4f}")
print(f"  (these add to the R1 first-repair contribution, not replace it)")

# ------------------------------------------------- candidate recall on residual cells
covered = sum(1 for _, cid, _ in residual_cells if cid in candidates)
hit_any = hit_top1 = hit_top3 = 0
rank_positions = []
for _, cid, fix in residual_cells:
    cands = candidates.get(cid)
    if not cands:
        continue
    uris = [c.get("uri") for c in sorted(cands, key=lambda c: -(c.get("ranker_score") or 0))]
    matched = [i for i, u in enumerate(uris) if u in fix]
    if matched:
        hit_any += 1
        rank_positions.append(matched[0])
        hit_top1 += matched[0] == 0
        hit_top3 += matched[0] < 3
n = len(residual_cells)
print(f"\nCANDIDATE RETRIEVAL on the {n} fixable residual cells:")
print(f"  cells with any candidate list: {covered} ({covered/n:.1%})")
print(f"  correct entity present in the list (recall@8): {hit_any} ({hit_any/n:.1%} of all, "
      f"{hit_any/covered:.1%} of covered)")
print(f"  correct entity ranked first by the existing ranker:  {hit_top1} ({hit_top1/n:.1%})")
print(f"  correct entity in the existing ranker's top 3:       {hit_top3} ({hit_top3/n:.1%})")
if rank_positions:
    print(f"  median rank of the correct entity when present: "
          f"{np.median(rank_positions):.0f} (0-indexed)")

(HERE / "phase45a_ceiling.json").write_text(json.dumps({
    "n_development": len(dev), "stats": dict(stats),
    "ceiling_one_mode": one, "ceiling_two_modes": two,
    "f1_one_mode": (BASELINE_CORRECT + one) / TOTAL,
    "f1_two_modes": (BASELINE_CORRECT + two) / TOTAL,
    "baseline_f1": BASELINE_CORRECT / TOTAL,
    "residual_fixable_cells": n, "candidate_covered": covered,
    "recall_at_8": hit_any / n if n else 0.0,
    "ranker_top1": hit_top1 / n if n else 0.0, "ranker_top3": hit_top3 / n if n else 0.0,
    "per_population": pp}, indent=2, default=float))
print("\nsaved phase45a_ceiling.json")
