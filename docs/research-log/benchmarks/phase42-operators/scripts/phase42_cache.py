"""Phase 42 pass A: cache everything that does not depend on the propagation operator.

Reproduces the EXACT Phase 40/41 session setup (same seed cell, same correction, same second
teaching judgment) so every operator is compared under identical reviewer evidence. Stores the
graph, its per-channel edge similarities, and the gold-derived per-cell outcome flags, so the
operator benchmark can run many times without rebuilding graphs.
"""
import os, sys, json, pickle, time
from collections import Counter
from pathlib import Path

import numpy as np

os.environ.setdefault("DATABASE_URL",
                      "sqlite:////Users/madhu/Documents/Projects/visrevamp/backend/data/visrevamp.db")
BACKEND = Path("/Users/madhu/Documents/Projects/visrevamp/backend")
sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "scripts"))
os.chdir(BACKEND)  # settings resolve the mammotab data dir relative to the backend root

import pyarrow.parquet as pq
from profile_boundary_graph import load_population_cases
from evaluate_boundary_refinement import order_key
from app.annotations.grouping import normalize_surface
from app.boundary_graph.features import runtime_features
from app.boundary_graph.representation import CHANNELS
from app.boundary_graph.service import prepare_population
from app.core.config import get_settings

HERE = Path(__file__).parent
root = get_settings().mammotab_data_dir
bench = root / "benchmark/semtab-2025-round-1"
gold = pq.read_table(bench / "ground_truth/cea.parquet",
                     columns=["target_id", "accepted_uris", "label_state"]).to_pylist()
accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                             else set(r["accepted_uris"])) for r in gold}
preds = pq.read_table(root / "external_baselines/adfr_grasp_published/predictions.parquet",
                      columns=["target_id", "predicted_entity_uri"]).to_pylist()
prediction = {f"mammotab25:{r['target_id']}": (r["predicted_entity_uri"] or "") for r in preds}
inv = pq.read_table(bench / "targets.parquet", columns=["raw_value"]).to_pylist()
pops = Counter(normalize_surface(r["raw_value"]) for r in inv)
eligible = sorted([m for m, n in pops.items() if n >= 5], key=lambda m: (-pops[m], m))
print(f"eligible populations: {len(eligible)}", flush=True)

cached, skipped, started = {}, Counter(), time.time()
for index, mention in enumerate(eligible, 1):
    try:
        cases = load_population_cases(root, mention)
        feats = tuple(runtime_features(c) for c in cases)
    except Exception:
        skipped["load"] += 1
        continue
    ids = [f.case_id for f in feats]
    if len(ids) < 5 or any(i not in accepted for i in ids):
        skipped["ineligible"] += 1
        continue
    wrong = [i for i in sorted(ids, key=order_key)
             if prediction.get(i) and prediction[i] not in accepted[i]]
    if not wrong:
        skipped["no_error"] += 1
        continue
    seed = wrong[0]
    correction = sorted(accepted[seed])[0]
    if correction == "NIL":
        skipped["nil_correction"] += 1
        continue
    pool = sorted((i for i in ids if i != seed), key=lambda i: order_key(f"{seed}:{i}"))
    if not pool:
        skipped["no_pool"] += 1
        continue
    second = pool[0]
    positives = sorted(i for i in {seed, second} if correction in accepted[i])
    negatives = sorted({seed, second} - set(positives))
    if not positives:
        skipped["no_positive"] += 1
        continue
    try:
        graph, _ = prepare_population(feats)
    except Exception:
        skipped["graph"] += 1
        continue

    adjacency = graph.adjacency.tocsr()
    rows = np.repeat(np.arange(adjacency.shape[0]), np.diff(adjacency.indptr))
    cols = adjacency.indices
    channel_sims = {}
    for name in CHANNELS:
        matrix = graph.representation.channels[name].tocsr()
        channel_sims[name] = np.asarray(
            matrix[rows].multiply(matrix[cols]).sum(axis=1)).ravel().astype(np.float32)

    pred = np.asarray([prediction.get(i, "") for i in ids])
    before_ok = np.asarray([prediction.get(i, "") in accepted[i] for i in ids])
    after_ok = np.asarray([correction in accepted[i] for i in ids])
    already = np.asarray([prediction.get(i, "") == correction for i in ids])
    # Cells a single correction of this entity could theoretically fix.
    recoverable = int(((~before_ok) & after_ok & (~already)).sum())
    # Shared-gold compatibility for each edge: used only as a DEVELOPMENT training label.
    gold_sets = [accepted[i] for i in ids]
    compatible = np.asarray([len(gold_sets[a] & gold_sets[b]) > 0
                             for a, b in zip(rows, cols)], dtype=bool)

    cached[mention] = {
        "ids": ids,
        "indptr": adjacency.indptr.astype(np.int32),
        "indices": adjacency.indices.astype(np.int32),
        "data": adjacency.data.astype(np.float32),
        "edge_rows": rows.astype(np.int32),
        "channels": channel_sims,
        "edge_compatible": compatible,
        "positives": [ids.index(i) for i in positives],
        "negatives": [ids.index(i) for i in negatives],
        "correction": correction,
        "before_ok": before_ok,
        "after_ok": after_ok,
        "already": already,
        "recoverable": recoverable,
        "n_gold_entities": len({frozenset(s) for s in gold_sets}),
    }
    if index % 400 == 0:
        print(f"  {index}/{len(eligible)} · cached {len(cached)} · "
              f"{time.time() - started:.0f}s", flush=True)

print(f"cached {len(cached)} populations; skipped {dict(skipped)}", flush=True)
with (HERE / "phase42_cache.pkl").open("wb") as handle:
    pickle.dump(cached, handle, protocol=pickle.HIGHEST_PROTOCOL)
print(f"saved phase42_cache.pkl ({(HERE / 'phase42_cache.pkl').stat().st_size / 1e6:.1f} MB)")
