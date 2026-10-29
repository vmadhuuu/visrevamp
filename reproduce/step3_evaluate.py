#!/usr/bin/env python
"""Step 3 - apply the frozen system to all 923 populations and score the whole corpus.

Materialises a prediction for every one of the 84,907 CEA targets and scores it with the same
evaluator convention used for the published GRASP baseline (coverage 1.0, so
precision = recall = F1 = accuracy). Runs the sanity checks that catch double-counting,
out-of-scope edits and accounting drift.

Runtime: ~2 min.  Output: results.json, final-predictions.parquet
"""
import argparse, json, os, sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from data import build, load_cache, load_split
from harmony_gnn import HarmonyGNN
from visrevamp_repair import (decision_include, harmony_mask, load_adjacency,
                              prototype_support, r1_mask, run_inference)

HERE = Path(__file__).resolve().parent
EXPECTED = {"baseline_correct": 64272, "final_correct": 67241, "net": 2969,
            "f1": 0.791937, "populations": 923, "repairs": 3185}


def main(args):
    sys.path.insert(0, str(args.backend))
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{args.backend}/data/visrevamp.db")
    import pyarrow as pa
    import pyarrow.parquet as pq

    root = args.backend / "data/mammotab25"
    bench = root / "benchmark/semtab-2025-round-1"
    gold = pq.read_table(bench / "ground_truth/cea.parquet",
                         columns=["target_id", "accepted_uris", "label_state"]).to_pylist()
    accepted = {f"mammotab25:{r['target_id']}": ({"NIL"} if r["label_state"] == "NIL"
                                                 else set(r["accepted_uris"])) for r in gold}
    rows = pq.read_table(root / "external_baselines/adfr_grasp_published/predictions.parquet",
                         columns=["target_id", "predicted_entity_uri"]).to_pylist()
    baseline = {f"mammotab25:{r['target_id']}": (r["predicted_entity_uri"] or "") for r in rows}
    total = len(accepted)

    def score(predictions):
        submitted = sum(1 for v in predictions.values() if v)
        correct = sum(1 for k, v in predictions.items() if v and v in accepted.get(k, set()))
        precision = correct / submitted if submitted else 0.0
        recall = correct / total
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        return {"total": total, "submitted": submitted, "correct": correct,
                "incorrect": total - correct, "precision": precision, "recall": recall,
                "f1": f1, "coverage": submitted / total}

    base = score(baseline)
    print(f"GRASP baseline: correct={base['correct']} F1={base['f1']:.6f} "
          f"coverage={base['coverage']:.4f}")
    assert base["correct"] == EXPECTED["baseline_correct"], "baseline did not reproduce"

    cache, split = load_cache(args.cache), load_split(args.split)
    mentions = sorted(cache)
    stats = torch.load(args.artifacts / "standardiser.pt")
    mean, std = stats["mean"], stats["std"]
    probe = build(mentions[0], cache)
    model = HarmonyGNN(probe["x"].shape[1], channels=args.channels)
    model.load_state_dict(torch.load(args.artifacts / "harmony.pt"))
    model.eval()
    print(f"populations: {len(mentions)}  tau={args.tau}")

    edits, reference_edits, seen, records = {}, {}, Counter(), {}
    for mention in mentions:
        entry = cache[mention]
        adjacency = load_adjacency(entry)
        pos, neg = list(entry["positives"]), list(entry["negatives"])
        for cell in entry["ids"]:
            seen[cell] += 1
        inference = run_inference(adjacency, pos, neg)
        graph = build(mention, cache)
        graph["x"] = (graph["x"] - mean) / std
        with torch.no_grad():
            embedding = model.embed(graph["x"], graph["edge_index"],
                                    graph["edge_weight"], graph["degree"])
        signed = prototype_support(embedding, pos, neg)
        mask = harmony_mask(entry, adjacency, signed, args.tau)
        ref_mask = r1_mask(adjacency, inference, pos, neg)
        changed = mask & (~entry["already"])
        for i in np.flatnonzero(changed):
            edits[entry["ids"][i]] = entry["correction"]
        for i in np.flatnonzero(ref_mask & (~entry["already"])):
            reference_edits[entry["ids"][i]] = entry["correction"]
        records[mention] = {
            "split": split.get(mention), "size": len(entry["ids"]),
            "heterogeneous": entry["n_gold_entities"] > 1,
            "one_sided": bool(inference.one_sided),
            "changed": int(changed.sum()),
            "helped": int((changed & entry["after_ok"] & ~entry["before_ok"]).sum()),
            "hurt": int((changed & entry["before_ok"] & ~entry["after_ok"]).sum())}

    final = dict(baseline)
    final.update(edits)
    s = score(final)
    helped = sum(1 for k, v in final.items()
                 if v in accepted.get(k, set()) and baseline[k] not in accepted.get(k, set()))
    hurt = sum(1 for k, v in final.items()
               if v not in accepted.get(k, set()) and baseline[k] in accepted.get(k, set()))
    eligible = set(seen)
    checks = {
        "one_prediction_per_target": len(final) == total and s["coverage"] == 1.0,
        "no_cell_in_two_populations": not any(n > 1 for n in seen.values()),
        "no_changes_outside_eligible": not any(k not in eligible and v != baseline[k]
                                               for k, v in final.items()),
        "arithmetic_reconciles": s["correct"] == base["correct"] + helped - hurt,
        "denominator_matches_baseline": s["total"] == base["total"],
    }
    print("\nSANITY CHECKS")
    for key, value in checks.items():
        print(f"  {key:34s} {'PASS' if value else 'FAIL'}")

    judgments = 2 * len(mentions)
    print(f"\n{'':26s}{'correct':>9}{'net':>7}{'F1':>11}{'dF1':>10}{'err.red':>9}")
    print(f"{'GRASP baseline':26s}{base['correct']:9d}{0:7d}{base['f1']:11.6f}"
          f"{0.0:10.6f}{0.0:9.2%}")
    print(f"{'VisRevamp HarmonyGNN+R1':26s}{s['correct']:9d}{helped - hurt:7d}{s['f1']:11.6f}"
          f"{s['f1'] - base['f1']:+10.6f}{(helped - hurt) / base['incorrect']:9.2%}")
    print(f"\nrepairs {len(edits)}  wrong->correct {helped}  correct->wrong {hurt}  "
          f"sessions {len(mentions)}  judgments {judgments}  "
          f"net/judgment {(helped - hurt) / judgments:.3f}")

    def bucket(fn):
        out = {}
        for r in records.values():
            d = out.setdefault(str(fn(r)), {"populations": 0, "helped": 0, "hurt": 0})
            d["populations"] += 1; d["helped"] += r["helped"]; d["hurt"] += r["hurt"]
        for d in out.values():
            d["net"] = d["helped"] - d["hurt"]
        return out

    report = {
        "baseline": base, "final": s, "wrong_to_correct": helped, "correct_to_wrong": hurt,
        "net": helped - hurt, "repairs": len(edits), "sessions": len(mentions),
        "judgments": judgments, "tau": args.tau, "checks": checks,
        "delta_f1": s["f1"] - base["f1"],
        "error_reduction": (helped - hurt) / base["incorrect"],
        "reference_poisson_r1_repairs": len(reference_edits),
        "breakdown": {"split": bucket(lambda r: r["split"]),
                      "structure": bucket(lambda r: "heterogeneous" if r["heterogeneous"]
                                          else "homogeneous"),
                      "evidence": bucket(lambda r: "one-sided" if r["one_sided"]
                                         else "two-sided")},
        "per_population": records,
    }
    out = args.out or args.artifacts
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, default=float))
    pq.write_table(pa.Table.from_pylist([
        {"target_id": r["target_id"],
         "grasp_predicted_entity_uri": r["predicted_entity_uri"] or "",
         "visrevamp_predicted_entity_uri": final[f"mammotab25:{r['target_id']}"],
         "repaired": final[f"mammotab25:{r['target_id']}"] != (r["predicted_entity_uri"] or "")}
        for r in rows]), out / "final-predictions.parquet")

    print("\nREPRODUCTION CHECK vs the recorded Phase 47 result")
    got = {"baseline_correct": base["correct"], "final_correct": s["correct"],
           "net": helped - hurt, "f1": round(s["f1"], 6),
           "populations": len(mentions), "repairs": len(edits)}
    for key, want in EXPECTED.items():
        ok = got[key] == want
        print(f"  {key:18s} expected {want:<10} got {got[key]:<10} "
              f"{'MATCH' if ok else 'DIFFERS'}")
    if all(got[k] == v for k, v in EXPECTED.items()):
        print("\nExact reproduction.")
    else:
        print("\nNumbers differ. Torch/BLAS versions change SSL training slightly; the "
              "frozen checkpoint in artifacts/ reproduces exactly. Do not retune.")
    print(f"saved {out}/results.json and final-predictions.parquet")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--backend", type=Path,
                   default=Path("/Users/madhu/Documents/Projects/visrevamp/backend"))
    p.add_argument("--cache", type=Path, default=HERE / "artifacts/cache.pkl")
    p.add_argument("--split", type=Path, default=HERE / "split.json")
    p.add_argument("--artifacts", type=Path, default=HERE / "artifacts",
                   help="directory holding harmony.pt and standardiser.pt")
    p.add_argument("--out", type=Path, default=None,
                   help="where to write results (default: --artifacts)")
    p.add_argument("--tau", type=float, default=0.9)     # frozen in Phase 46
    p.add_argument("--channels", type=int, default=128)
    main(p.parse_args())
