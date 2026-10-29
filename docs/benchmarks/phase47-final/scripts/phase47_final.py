"""Phase 47: final end-to-end corpus evaluation. Nothing is tuned; the system is frozen.

Materialises a prediction for every one of the 84,907 CEA targets and scores it with the same
evaluator convention the GRASP baseline was scored with (coverage 1.0, P = R = F1 = correct/total).
"""
import json, os, pickle, sys, time
from collections import Counter
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).parent
BACKEND = Path("/Users/madhu/Documents/Projects/visrevamp/backend")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{BACKEND}/data/visrevamp.db")
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "scripts"))

import pyarrow.parquet as pq
from phase42_methods import decision_include, load_adjacency, run_inference
from phase44_acquire import r1_mask
from phase46_data import build, load_all
from phase46_eval import model_mask
from phase46_infer import prototype_support
from phase46_models import HarmonyGNN

TAU = 0.9                                   # frozen in Phase 46
ROOT = BACKEND / "data/mammotab25"
BENCH = ROOT / "benchmark/semtab-2025-round-1"

# ------------------------------------------------------------------ corpus and baseline
gold_rows = pq.read_table(BENCH / "ground_truth/cea.parquet",
                          columns=["target_id", "accepted_uris", "label_state"]).to_pylist()
accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                             else set(r["accepted_uris"])) for r in gold_rows}
pred_rows = pq.read_table(ROOT / "external_baselines/adfr_grasp_published/predictions.parquet",
                          columns=["target_id", "predicted_entity_uri"]).to_pylist()
baseline = {f"mammotab25:{r['target_id']}": (r["predicted_entity_uri"] or "") for r in pred_rows}
TOTAL = len(accepted)


def score(predictions):
    submitted = sum(1 for v in predictions.values() if v)
    correct = sum(1 for k, v in predictions.items() if v and v in accepted.get(k, set()))
    precision = correct / submitted if submitted else 0.0
    recall = correct / TOTAL
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {"total": TOTAL, "submitted": submitted, "correct": correct,
            "incorrect": TOTAL - correct, "precision": precision, "recall": recall,
            "f1": f1, "accuracy": correct / TOTAL, "coverage": submitted / TOTAL}


base_score = score(baseline)
print(f"GRASP baseline reproduced: correct={base_score['correct']} "
      f"F1={base_score['f1']:.7f} coverage={base_score['coverage']:.4f}")
assert base_score["correct"] == 64272, "baseline did not reproduce"

# ------------------------------------------------------------------ frozen pipeline
cache, feats, split = load_all()
mentions = [m for m in cache if m in feats]
print(f"eligible repair populations: {len(mentions)} "
      f"({sum(1 for m in mentions if split.get(m) == 'development')} development / "
      f"{sum(1 for m in mentions if split.get(m) == 'held_out')} held-out)")

stats = torch.load(HERE / "phase46_standardiser.pt")
mean, std = stats["mean"], stats["std"]
probe = build(mentions[0], cache, feats)
harmony = HarmonyGNN((probe["x"].shape[1]), channels=128)
harmony.load_state_dict(torch.load(HERE / "phase46_harmony.pt"))
harmony.eval()

VARIANTS = ["previous_frozen_poisson", "poisson_hybrid_r1", "harmony_r1"]
edits = {v: {} for v in VARIANTS}
attempted = Counter()
per_population = {}
seen_cells = Counter()
started = time.time()

for index, mention in enumerate(mentions, 1):
    entry = cache[mention]
    adjacency = load_adjacency(entry)
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    ids, correction = entry["ids"], entry["correction"]
    for cell in ids:
        seen_cells[cell] += 1

    reference = run_inference(adjacency, pos, neg)
    masks = {
        # released Phase 36 point: both gates applied on both branches
        "previous_frozen_poisson": decision_include(adjacency, reference, pos, neg),
        "poisson_hybrid_r1": r1_mask(adjacency, reference, pos, neg),
    }
    graph = build(mention, cache, feats)
    graph["x"] = (graph["x"] - mean) / std
    with torch.no_grad():
        embedding = harmony.embed(graph["x"], graph["edge_index"],
                                  graph["edge_weight"], graph["degree"])
    signed = prototype_support(embedding, pos, neg)
    masks["harmony_r1"], _ = model_mask(entry, adjacency, signed, TAU)

    record = {"split": split.get(mention), "size": len(ids),
              "heterogeneous": entry["n_gold_entities"] > 1,
              "one_sided": bool(reference.one_sided)}
    for variant, mask in masks.items():
        changed = mask & (~entry["already"])
        attempted[variant] += int(changed.sum())
        for i in np.flatnonzero(changed):
            edits[variant][ids[i]] = correction
        record[variant] = {
            "changed": int(changed.sum()),
            "helped": int((changed & entry["after_ok"] & ~entry["before_ok"]).sum()),
            "hurt": int((changed & entry["before_ok"] & ~entry["after_ok"]).sum())}
    per_population[mention] = record
    if index % 200 == 0:
        print(f"  {index}/{len(mentions)} · {time.time() - started:.0f}s", flush=True)

# ------------------------------------------------------------------ sanity checks
checks = {}
duplicated = [c for c, n in seen_cells.items() if n > 1]
checks["cells_in_multiple_populations"] = len(duplicated)
eligible_cells = set(seen_cells)
checks["eligible_cells"] = len(eligible_cells)

final = {}
for variant in VARIANTS:
    predictions = dict(baseline)
    for cell, uri in edits[variant].items():
        predictions[cell] = uri
    assert len(predictions) == TOTAL
    outside_changed = sum(1 for k, v in predictions.items()
                          if k not in eligible_cells and v != baseline[k])
    edited_twice = len(edits[variant]) - len(set(edits[variant]))
    s = score(predictions)
    helped = sum(1 for k, v in predictions.items()
                 if v in accepted.get(k, set()) and baseline[k] not in accepted.get(k, set()))
    hurt = sum(1 for k, v in predictions.items()
               if v not in accepted.get(k, set()) and baseline[k] in accepted.get(k, set()))
    final[variant] = {"score": s, "attempted_repairs": attempted[variant],
                      "cells_written": len(edits[variant]),
                      "wrong_to_correct": helped, "correct_to_wrong": hurt,
                      "net": helped - hurt,
                      "reconciles": s["correct"] == base_score["correct"] + helped - hurt,
                      "cells_outside_eligible_changed": outside_changed,
                      "duplicate_edits": edited_twice}
    if variant == "harmony_r1":
        predictions_final = predictions

checks["denominator_matches_baseline"] = all(
    final[v]["score"]["total"] == base_score["total"] for v in VARIANTS)
checks["all_reconcile"] = all(final[v]["reconciles"] for v in VARIANTS)
checks["no_outside_changes"] = all(final[v]["cells_outside_eligible_changed"] == 0
                                   for v in VARIANTS)
checks["coverage_preserved"] = all(final[v]["score"]["coverage"] == 1.0 for v in VARIANTS)

print("\nSANITY CHECKS")
for key, value in checks.items():
    print(f"  {key:38s} {value}")

# ------------------------------------------------------------------ report
print(f"\n{'system':34s}{'correct':>9}{'net':>7}{'F1':>11}{'dF1':>10}{'err.red':>10}")
print(f"{'GRASP baseline':34s}{base_score['correct']:9d}{0:7d}{base_score['f1']:11.4f}"
      f"{0.0:10.4f}{0.0:10.1%}")
errors0 = TOTAL - base_score["correct"]
labels = {"previous_frozen_poisson": "VisRevamp poisson_hybrid (pre-R1)",
          "poisson_hybrid_r1": "VisRevamp poisson_hybrid + R1",
          "harmony_r1": "VisRevamp HarmonyGNN + R1 (FINAL)"}
for variant in VARIANTS:
    f = final[variant]; s = f["score"]
    print(f"{labels[variant]:34s}{s['correct']:9d}{f['net']:7d}{s['f1']:11.4f}"
          f"{s['f1'] - base_score['f1']:+10.4f}{f['net'] / errors0:10.1%}")

judgments = 2 * len(mentions)
print(f"\nreviewer sessions: {len(mentions)}   judgments: {judgments}")
for variant in VARIANTS:
    print(f"  {labels[variant]:34s} net/judgment {final[variant]['net'] / judgments:.3f}")

print("\nFINAL SYSTEM breakdown (HarmonyGNN + R1)")
def bucket(key, fn):
    groups = {}
    for mention, r in per_population.items():
        groups.setdefault(fn(r), []).append(r)
    print(f"  by {key}:")
    out = {}
    for name, rows in sorted(groups.items(), key=str):
        helped = sum(r["harmony_r1"]["helped"] for r in rows)
        hurt = sum(r["harmony_r1"]["hurt"] for r in rows)
        out[str(name)] = {"populations": len(rows), "helped": helped, "hurt": hurt,
                          "net": helped - hurt}
        print(f"    {str(name):18s} populations {len(rows):4d}  helped {helped:5d}  "
              f"hurt {hurt:4d}  net {helped - hurt:5d}")
    return out

breakdown = {
    "split": bucket("split", lambda r: r["split"]),
    "structure": bucket("structure", lambda r: "heterogeneous" if r["heterogeneous"] else "homogeneous"),
    "evidence": bucket("evidence", lambda r: "one-sided" if r["one_sided"] else "two-sided"),
}

(HERE / "phase47_final.json").write_text(json.dumps(
    {"baseline": base_score, "variants": final, "checks": checks,
     "sessions": len(mentions), "judgments": judgments, "breakdown": breakdown,
     "tau": TAU, "per_population": per_population}, indent=2, default=float))
with (HERE / "phase47_predictions.pkl").open("wb") as handle:
    pickle.dump(predictions_final, handle, protocol=pickle.HIGHEST_PROTOCOL)
print("\nsaved phase47_final.json and phase47_predictions.pkl")
