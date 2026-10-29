"""Phase 42: does a modern propagation operator beat frozen poisson_hybrid?

Development selects every alternative's thresholds under a fixed rule; each is then frozen
and held-out is opened once. The baseline is the Phase 36 frozen point, unchanged.
"""
import json
import pickle
import time
from pathlib import Path

import numpy as np

from phase42_methods import (INCLUDE_CONNECTION, LOCAL_CONSISTENCY,
                             MINIMUM_RELATIVE_SUPPORT, decision_include, load_adjacency,
                             outcome, run_inference)
from phase42_variants import (EdgeCompatibility, TwoTrackPropagation, gated_inference,
                              hop_features, signed_inference)
from phase42_methods import Inference
from phase42_variants import _suggestions

HERE = Path(__file__).parent
BASELINE_CORRECT, TOTAL = 64272, 84907


def aggregate(results, entries):
    helped = sum(r["helped"] for r in results)
    hurt = sum(r["hurt"] for r in results)
    changed = sum(r["changed"] for r in results)
    recoverable = sum(e["recoverable"] for e in entries)
    return {
        "populations": len(results),
        "newly_correct": helped, "broken": hurt, "net": helped - hurt, "changed": changed,
        "harm_rate": hurt / changed if changed else 0.0,
        "precision": helped / changed if changed else 0.0,
        "recall_recoverable": helped / recoverable if recoverable else 0.0,
        "recoverable": recoverable,
        "missed_recoverable": recoverable - helped,
        "f1": (BASELINE_CORRECT + helped - hurt) / TOTAL,
        "ceiling_recovery": helped / recoverable if recoverable else 0.0,
    }


# ------------------------------------------------------------------ methods
def method_baseline(entry, adjacency, pos, neg, models, params):
    inference = run_inference(adjacency, pos, neg)
    return decision_include(adjacency, inference, pos, neg)


def method_gated(entry, adjacency, pos, neg, models, params):
    inference, gated = gated_inference(entry, adjacency, pos, neg, models["edge"],
                                       tau=params["tau"], mode=params["mode"])
    return decision_include(gated, inference, pos, neg)


def method_signed(entry, adjacency, pos, neg, models, params):
    inference = signed_inference(entry, adjacency, pos, neg, models["edge"],
                                 scale=params["scale"])
    return decision_include(adjacency, inference, pos, neg)


def method_twotrack(entry, adjacency, pos, neg, models, params):
    support, pc, nc, count = models["twotrack"].infer(adjacency, pos, neg)
    inference = _suggestions(support, pc, nc, pos, neg, count,
                             include_dominance=params["dominance"])
    return decision_include(adjacency, inference, pos, neg,
                            minimum_relative_support=params["relative"])


METHODS = {"baseline_poisson_hybrid": method_baseline, "gated": method_gated,
           "signed_heterophily": method_signed, "twotrack_adaptive_order": method_twotrack}


def evaluate(entries, method, models, params):
    results, elapsed = [], 0.0
    for entry in entries:
        adjacency = load_adjacency(entry)
        pos, neg = list(entry["positives"]), list(entry["negatives"])
        start = time.perf_counter()
        mask = METHODS[method](entry, adjacency, pos, neg, models, params)
        elapsed += time.perf_counter() - start
        results.append(outcome(entry, mask))
    summary = aggregate(results, entries)
    summary["runtime_ms_per_population"] = 1000 * elapsed / max(len(entries), 1)
    return summary, results


def main():
    cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
    print(f"cached repair populations: {len(cache)}")
    split = {r["mention"]: r["split"]
             for r in json.loads((HERE / "selector_dataset.json").read_text())}
    dev = [e | {"mention": m} for m, e in cache.items() if split.get(m) == "development"]
    hel = [e | {"mention": m} for m, e in cache.items() if split.get(m) == "held_out"]
    print(f"development {len(dev)} · held-out {len(hel)} · unsplit {len(cache) - len(dev) - len(hel)}")

    # -------------------------------------------------- 1. reproduce the frozen baseline
    known = json.loads((HERE / "fullcorpus.json").read_text())
    expected = {s["mention"]: s for s in known["sessions"]}
    allrows = dev + hel
    base_summary, base_results = evaluate(allrows, "baseline_poisson_hybrid", {}, {})
    mismatch = [e["mention"] for e, r in zip(allrows, base_results)
                if expected.get(e["mention"], {}).get("net") != r["net"]]
    print(f"\nbaseline reproduction: net={base_summary['net']} "
          f"(corpus scan recorded {sum(s['net'] for s in known['sessions'])}); "
          f"per-population mismatches: {len(mismatch)}/{len(allrows)}")
    if mismatch[:5]:
        print(f"  first mismatches: {mismatch[:5]}")

    # -------------------------------------------------- 2. fit on development only
    print("\nfitting edge-compatibility model on development edges...")
    edge = EdgeCompatibility().fit(dev)
    print(f"  development edge compatibility base rate: {edge.base_rate:.3f}")
    print("fitting two-track propagation on development cells...")
    samples, labels = [], []
    for entry in dev:
        adjacency = load_adjacency(entry)
        pos, neg = list(entry["positives"]), list(entry["negatives"])
        taught = np.zeros(len(entry["ids"]), dtype=bool)
        taught[pos + neg] = True
        features = hop_features(adjacency, pos, neg)
        samples.append(features[~taught])
        labels.append(entry["after_ok"][~taught])
    twotrack = TwoTrackPropagation().fit(samples, labels)
    models = {"edge": edge, "twotrack": twotrack}

    # -------------------------------------------------- 3. development threshold selection
    grids = {
        "gated": [{"mode": m, "tau": t} for m in ("hard", "soft")
                  for t in ((0.3, 0.5, 0.7) if m == "hard" else (0.0,))],
        "signed_heterophily": [{"scale": s} for s in (0.5, 1.0, 2.0)],
        "twotrack_adaptive_order": [{"dominance": d, "relative": r}
                                    for d in (0.50, 0.70, 0.90, 0.95)
                                    for r in (0.0, 0.50, 0.94)],
    }
    dev_baseline, _ = evaluate(dev, "baseline_poisson_hybrid", models, {})
    print(f"\ndevelopment baseline: net={dev_baseline['net']} "
          f"harm_rate={dev_baseline['harm_rate']:.4f} recall={dev_baseline['recall_recoverable']:.4f}")
    print("\nSELECTION RULE (declared before held-out): maximize development net benefit "
          "subject to harm rate <= baseline harm rate.")
    frozen, dev_grids = {}, {}
    for method, grid in grids.items():
        rows = []
        for params in grid:
            summary, _ = evaluate(dev, method, models, params)
            rows.append({"params": params, **summary})
            print(f"  {method:24s} {str(params):40s} net={summary['net']:6d} "
                  f"harm={summary['harm_rate']:.4f} recall={summary['recall_recoverable']:.4f}")
        feasible = [r for r in rows if r["harm_rate"] <= dev_baseline["harm_rate"] + 1e-12]
        pick = max(feasible or rows, key=lambda r: r["net"])
        frozen[method] = pick["params"]
        dev_grids[method] = rows
        print(f"  -> frozen {method}: {pick['params']} "
              f"{'(no config met the harm constraint; best net used)' if not feasible else ''}")

    # -------------------------------------------------- 4. held-out, once, no retuning
    print("\n=== HELD-OUT (frozen, single pass) ===")
    heldout = {}
    for method in METHODS:
        params = frozen.get(method, {})
        summary, results = evaluate(hel, method, models, params)
        heldout[method] = {"params": params, **summary}
        print(f"{method:26s} newly_correct={summary['newly_correct']:5d} "
              f"broken={summary['broken']:4d} net={summary['net']:5d} "
              f"harm={summary['harm_rate']:.4f} prec={summary['precision']:.4f} "
              f"recall={summary['recall_recoverable']:.4f} F1={summary['f1']:.4f} "
              f"ms={summary['runtime_ms_per_population']:.1f}")
        heldout[method]["per_population"] = [
            {"mention": e["mention"], **r} for e, r in zip(hel, results)]

    (HERE / "phase42_results.json").write_text(json.dumps(
        {"baseline_reproduction": {"net": base_summary["net"],
                                   "corpus_scan_net": sum(s["net"] for s in known["sessions"]),
                                   "mismatches": len(mismatch), "populations": len(allrows)},
         "development_baseline": dev_baseline, "development_grids": dev_grids,
         "frozen_params": frozen, "held_out": heldout,
         "n_development": len(dev), "n_held_out": len(hel)}, indent=2, default=str))
    print("\nsaved phase42_results.json")


if __name__ == "__main__":
    main()
