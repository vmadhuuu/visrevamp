"""Run the pre-review selector experiment end to end."""
import csv
import json
import numpy as np
from pathlib import Path

from selector_fit import (BUDGETS, FAMILIES, K_VALUES, ExpectedRepairUtility,
                          SingleStage, cumulative_net, dev_cv_score, matrix,
                          random_curve, rank_by)

HERE = Path(__file__).parent
ALL_FEATURES = [name for family in FAMILIES.values() for name in family]

CANDIDATES = {
    "ridge_single": lambda: SingleStage("ridge"),
    "gbm_single": lambda: SingleStage("gbm"),
    "linear_two_stage": lambda: ExpectedRepairUtility("linear"),
    "gbm_two_stage": lambda: ExpectedRepairUtility("gbm"),
}


def grasp_risk_scores(rows, variant):
    if variant == "unsafe_first":
        return [1.0 - float(r.get("safe_to_propagate_rate") or 0.0) for r in rows]
    if variant == "low_homogeneity_first":
        return [1.0 - float(r.get("ctx_homogeneity_mean") or 0.0) for r in rows]
    raise ValueError(variant)


def main() -> None:
    rows = json.loads((HERE / "selector_dataset.json").read_text())
    dev = [r for r in rows if r["split"] == "development"]
    hel = [r for r in rows if r["split"] == "held_out"]
    report = {"n_development": len(dev), "n_held_out": len(hel),
              "budgets_judgments": BUDGETS, "populations_opened": K_VALUES,
              "judgments_per_population": 2}

    # ---------------------------------------------------------------- 1. select
    print("== development model selection (cross-validated within development) ==")
    selection = {}
    for name, factory in CANDIDATES.items():
        mean, folds = dev_cv_score(dev, ALL_FEATURES, factory)
        selection[name] = {"dev_cv_mean_net_at_3_and_5": mean, "folds": folds}
        print(f"  {name:18s} {mean:8.2f}")
    best = max(selection, key=lambda n: selection[n]["dev_cv_mean_net_at_3_and_5"])
    print(f"  -> frozen model: {best}")
    report["model_selection"] = selection
    report["frozen_model"] = best
    report["frozen_features"] = ALL_FEATURES

    # ------------------------------------------------------- 2. freeze and fit
    Xdev, ydev = matrix(dev, ALL_FEATURES), np.array([r["y_net"] for r in dev])
    frozen = CANDIDATES[best]().fit(Xdev, ydev)

    # ------------------------------------------- 3. held-out evaluation (once)
    print("\n== held-out evaluation (no retuning) ==")
    Xhel = matrix(hel, ALL_FEATURES)
    learned_scores = frozen.predict(Xhel)

    rankings = {
        "learned_selector": rank_by(hel, learned_scores),
        "size_descending": rank_by(hel, [r["size"] for r in hel]),
        "grasp_unsafe_first": rank_by(hel, grasp_risk_scores(hel, "unsafe_first")),
        "grasp_low_homogeneity_first": rank_by(hel, grasp_risk_scores(hel, "low_homogeneity_first")),
        "oracle_ceiling": rank_by(hel, [r["y_net"] for r in hel]),
    }
    curves = {name: cumulative_net(hel, order, K_VALUES) for name, order in rankings.items()}
    rand = random_curve(hel, K_VALUES)
    report["held_out_curves"] = {n: {str(k): v for k, v in c.items()} for n, c in curves.items()}
    report["held_out_random"] = {str(k): v for k, v in rand.items()}

    recovery = {}
    for k in K_VALUES:
        base, ceil = rand[k]["mean"], curves["oracle_ceiling"][k]
        headroom = ceil - base
        recovery[str(k)] = {
            "random_mean": base, "oracle": ceil, "headroom": headroom,
            "learned": curves["learned_selector"][k],
            "learned_over_random": curves["learned_selector"][k] - base,
            "recovery_ratio": (curves["learned_selector"][k] - base) / headroom if headroom > 0 else None,
            "size_recovery_ratio": (curves["size_descending"][k] - base) / headroom if headroom > 0 else None,
            "z_vs_random": ((curves["learned_selector"][k] - base) / rand[k]["sd"]) if rand[k]["sd"] > 0 else None,
        }
    report["recovery"] = recovery

    header = f"  {'k':>3} {'judg':>5} {'random':>9} {'size':>8} {'grasp':>8} {'learned':>8} {'oracle':>8} {'recov':>7}"
    print(header)
    for k, b in zip(K_VALUES, BUDGETS):
        r = recovery[str(k)]
        rr = "n/a" if r["recovery_ratio"] is None else f"{r['recovery_ratio']:.1%}"
        print(f"  {k:3d} {b:5d} {r['random_mean']:9.1f} {curves['size_descending'][k]:8.0f} "
              f"{curves['grasp_unsafe_first'][k]:8.0f} {r['learned']:8.0f} {r['oracle']:8.0f} {rr:>7}")

    # ---------------------------------------------------- 4. feature ablations
    print("\n== feature-family ablations (refit on development; secondary) ==")
    ablations = {}
    for dropped in list(FAMILIES) + ["none"]:
        names = ALL_FEATURES if dropped == "none" else [
            n for fam, cols in FAMILIES.items() if fam != dropped for n in cols]
        model = CANDIDATES[best]().fit(matrix(dev, names), ydev)
        order = rank_by(hel, model.predict(matrix(hel, names)))
        curve = cumulative_net(hel, order, K_VALUES)
        ablations[dropped] = {str(k): v for k, v in curve.items()}
        print(f"  drop {dropped:22s} k=3:{curve[3]:7.0f}  k=5:{curve[5]:7.0f}  k=25:{curve[25]:7.0f}")
    report["ablations"] = ablations

    # ---------------------------------- 5. ranked held-out list and failures
    order = rankings["learned_selector"]
    ranked = []
    for rank, i in enumerate(order, start=1):
        r = hel[i]
        ranked.append({
            "rank": rank, "mention": r["mention"], "size": r["size"],
            "score": float(learned_scores[i]), "y_net": r["y_net"],
            "y_helped": r["y_helped"], "y_hurt": r["y_hurt"],
            "y_changed": r["y_changed"], "has_session": r["y_has_session"],
            "pred_distinct": r.get("pred_distinct"),
            "pred_entropy": r.get("pred_entropy"),
            "ctx_homogeneity_mean": r.get("ctx_homogeneity_mean"),
            "safe_to_propagate_rate": r.get("safe_to_propagate_rate"),
        })
    with (HERE / "selector_heldout_ranked.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(ranked[0]))
        writer.writeheader()
        writer.writerows(ranked)

    report["failure_cases_top50"] = [r for r in ranked[:50] if r["y_net"] <= 0]
    report["top25"] = ranked[:25]
    print(f"\n  top-50 ranked populations that returned nothing or hurt: "
          f"{len(report['failure_cases_top50'])}/50")

    (HERE / "selector_report.json").write_text(json.dumps(report, indent=2))
    print("saved selector_report.json, selector_heldout_ranked.csv")


if __name__ == "__main__":
    main()
