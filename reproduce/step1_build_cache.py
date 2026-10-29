#!/usr/bin/env python
"""Step 1 - build the population cache: graphs, reviewer evidence, gold outcome flags.

Reproduces the exact session protocol used throughout the project: for each normalised mention
with at least 5 occurrences, the reviewer corrects the first wrong cell (canonical order) and
judges one further cell. Stores the graph, the teaching indices and the per-cell flags needed to
score any repair, so later steps never rebuild graphs.

Gold is used only to (a) determine what the simulated reviewer answers and (b) score outcomes.
It is never a graph feature and never an input to inference.

Runtime: ~25 min for 923 populations.  Output: cache.pkl (~12 MB)
"""
import argparse, os, pickle, sys, time
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def main(backend: Path, out: Path):
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{backend}/data/visrevamp.db")
    sys.path.insert(0, str(backend)); sys.path.insert(0, str(backend / "scripts"))
    os.chdir(backend)                      # settings resolve the data dir relative to backend

    import pyarrow.parquet as pq
    from profile_boundary_graph import load_population_cases
    from evaluate_boundary_refinement import order_key
    from app.annotations.grouping import normalize_surface
    from app.boundary_graph.features import runtime_features
    from app.boundary_graph.representation import CHANNELS
    from app.boundary_graph.service import prepare_population
    from app.core.config import get_settings

    root = get_settings().mammotab_data_dir
    bench = root / "benchmark/semtab-2025-round-1"
    gold = pq.read_table(bench / "ground_truth/cea.parquet",
                         columns=["target_id", "accepted_uris", "label_state"]).to_pylist()
    accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                                 else set(r["accepted_uris"])) for r in gold}
    preds = pq.read_table(root / "external_baselines/adfr_grasp_published/predictions.parquet",
                          columns=["target_id", "predicted_entity_uri"]).to_pylist()
    prediction = {f"mammotab25:{r['target_id']}": (r["predicted_entity_uri"] or "")
                  for r in preds}
    inventory = pq.read_table(bench / "targets.parquet", columns=["raw_value"]).to_pylist()
    counts = Counter(normalize_surface(r["raw_value"]) for r in inventory)
    eligible = sorted([m for m, n in counts.items() if n >= 5],
                      key=lambda m: (-counts[m], m))
    print(f"mention populations with >= 5 occurrences: {len(eligible)}", flush=True)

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
        semantic = graph.representation.channels["semantic"].toarray().astype(np.float32)
        n = semantic.shape[0]
        aggregates = []
        for name in (c for c in CHANNELS if c != "semantic"):
            matrix = graph.representation.channels[name].tocsr()
            similarity = (matrix @ matrix.T).toarray()
            np.fill_diagonal(similarity, 0.0)
            aggregates.append(similarity.sum(axis=1) / max(n - 1, 1))
            aggregates.append(similarity.max(axis=1) if n > 1 else np.zeros(n))

        cached[mention] = {
            "ids": ids,
            "indptr": adjacency.indptr.astype(np.int32),
            "indices": adjacency.indices.astype(np.int32),
            "data": adjacency.data.astype(np.float32),
            "positives": [ids.index(i) for i in positives],
            "negatives": [ids.index(i) for i in negatives],
            "seed_index": ids.index(seed),
            "correction": correction,
            "before_ok": np.asarray([prediction.get(i, "") in accepted[i] for i in ids]),
            "after_ok": np.asarray([correction in accepted[i] for i in ids]),
            "already": np.asarray([prediction.get(i, "") == correction for i in ids]),
            "n_gold_entities": len({frozenset(accepted[i]) for i in ids}),
            # node features (adaptation A2): semantic is the only cross-population space
            "semantic": semantic,
            "aux": np.column_stack(aggregates).astype(np.float32),
        }
        if index % 200 == 0:
            print(f"  scanned {index}/{len(eligible)} · cached {len(cached)} · "
                  f"{time.time() - started:.0f}s", flush=True)

    print(f"cached {len(cached)} repair populations; skipped {dict(skipped)}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as handle:
        pickle.dump(cached, handle, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"saved {out} ({out.stat().st_size / 1e6:.1f} MB)")
    if len(cached) != 923:
        print(f"WARNING: expected 923 repair populations, got {len(cached)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", type=Path,
                        default=Path("/Users/madhu/Documents/Projects/visrevamp/backend"))
    parser.add_argument("--out", type=Path, default=HERE / "artifacts/cache.pkl")
    args = parser.parse_args()
    main(args.backend.resolve(), args.out.resolve())
