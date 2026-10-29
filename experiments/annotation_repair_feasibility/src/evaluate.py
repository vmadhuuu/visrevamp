"""Scoring (reads gold), dev-only calibration, and the budget x trial runner for arms B/C/D.

Run: python -I src/evaluate.py calibrate s2abel aida
     python -I src/evaluate.py run s2abel aida          # free arms, pools 'llm' and 'full'
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, OUT, write_json
from methods import ARMS, Outcome
from protocol import Reviewer, gold_labels, pool, seed_order

CALIBRATION = OUT / "calibration_frozen.json"
GRIDS = {"D1p": [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95], "D1g": [0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95],
         "D2": [0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7], "D2n": [0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7]}
CAL_ARM = {"D1p": "D1p_emb_threshold_population", "D1g": "D1g_emb_threshold_global", "D2": "D2_knn_lp_posonly", "D2n": "D2n_knn_lp_posneg"}


def score(frame: pd.DataFrame, outcome: Outcome, gold: dict[str, str], judgments_used: int) -> dict:
    ev = frame[frame.mention_id.map(gold) != "UNMAPPED"]
    before = dict(zip(ev.mention_id, ev.initial, strict=True))
    wrong = {m for m, a in before.items() if a != gold[m]}
    b_direct = b_prop = damage = wrong_to_wrong = changed_prop = 0
    for m, new in outcome.changes.items():
        if m not in before or new == before[m]:
            continue
        right_before, right_after = before[m] == gold[m], new == gold[m]
        is_direct = m in outcome.direct
        changed_prop += not is_direct
        if not right_before and right_after:
            b_direct += is_direct
            b_prop += not is_direct
        elif right_before and not right_after:
            damage += 1
        else:
            wrong_to_wrong += 1
    flagged = {m for m in outcome.changes if m in before and outcome.changes[m] != before[m]} | (outcome.abstained & set(before))
    benefit = b_direct + b_prop
    after_wrong = sum((outcome.changes.get(m, a) != gold[m]) for m, a in before.items())
    n = max(judgments_used, 1)
    return {
        "eval_mentions": len(before), "initial_errors": len(wrong),
        "initial_accuracy": round(1 - len(wrong) / max(len(before), 1), 4),
        "final_accuracy": round(1 - after_wrong / max(len(before), 1), 4),
        "benefit_direct": b_direct, "benefit_propagated": b_prop, "benefit": benefit, "damage": damage,
        "wrong_to_wrong": wrong_to_wrong, "net_gain": benefit - damage, "net_gain_propagated": b_prop - damage,
        "propagated_changes": changed_prop,
        "propagation_precision": round(b_prop / changed_prop, 4) if changed_prop else None,
        "recall_repairable_errors": round(benefit / len(wrong), 4) if wrong else None,
        "errors_unresolved_frac": round(after_wrong / max(len(before), 1), 4),
        "abstained": len(outcome.abstained & set(before)),
        "detection_precision": round(len(flagged & wrong) / len(flagged), 4) if flagged else None,
        "detection_recall": round(len(flagged & wrong) / len(wrong), 4) if wrong else None,
        "propagated_repairs_per_judgment": round(b_prop / n, 4), "damage_per_judgment": round(damage / n, 4),
        "harm_rate": round(damage / (benefit + damage), 4) if benefit + damage else None,
        "harm_rate_propagated": round(damage / (b_prop + damage), 4) if b_prop + damage else None,
    }


def judgments_for(ds: str, frame: pd.DataFrame, seed: int, budget: int):
    reviewer = Reviewer(ds)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    order = seed_order(frame, seed)[:budget]
    return [reviewer.judge(m, initial[m]) for m in order]


def oracle_authorization(frame: pd.DataFrame, outcome: Outcome, gold: dict[str, str]) -> Outcome:
    """SIMULATED-ORACLE ceiling: a reviewer inspects each population's proposed bulk change (one
    extra judgment per population) and authorizes it iff it is net-positive on reference labels."""
    key_of = dict(zip(frame.mention_id, frame.key, strict=True))
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    by_pop = defaultdict(list)
    for m in outcome.changes:
        if m not in outcome.direct:
            by_pop[key_of[m]].append(m)
    kept = Outcome(changes={m: outcome.changes[m] for m in outcome.direct}, direct=set(outcome.direct), abstained=set(outcome.abstained))
    for ms in by_pop.values():
        net = sum((outcome.changes[m] == gold[m]) - (initial[m] == gold[m]) for m in ms if gold[m] != "UNMAPPED")
        if net > 0:
            kept.changes.update({m: outcome.changes[m] for m in ms})
    kept.extra_judgments = len(by_pop)
    return kept


def calibrate(ds: str, budget: int = 20, seeds: tuple[int, ...] = (101, 102, 103)) -> dict:
    """Thresholds chosen on the DEV split only (max mean net propagated gain), then frozen."""
    frame = pool(ds, "dev", "full")
    gold = gold_labels(ds)
    result = {}
    for name, grid in GRIDS.items():
        curve = []
        for tau in grid:
            nets = []
            for s in seeds:
                j = judgments_for(ds, frame, s, budget)
                o = ARMS[CAL_ARM[name]](ds, frame, j, defaultdict(lambda tau=tau: tau))
                nets.append(score(frame, o, gold, budget)["net_gain_propagated"])
            curve.append((tau, float(np.mean(nets))))
        best = max(curve, key=lambda c: (c[1], c[0]))  # ties -> stricter threshold
        result[name] = {"tau": best[0], "dev_mean_net_propagated": best[1], "curve": curve}
    return result


def run(ds: str, pools: tuple[str, ...] = ("llm", "full")) -> list[dict]:
    cal = json.loads(CALIBRATION.read_text())[ds]
    taus = {k: v["tau"] for k, v in cal.items()}
    gold = gold_labels(ds)
    rows = []
    for pool_kind in pools:
        frame = pool(ds, "test", pool_kind)
        for seed in CONFIG["seeds"]:
            for budget in CONFIG["budgets"]:
                j = judgments_for(ds, frame, seed, budget)
                for arm, fn in ARMS.items():
                    start = time.perf_counter()
                    outcome = fn(ds, frame, j, taus)
                    elapsed = time.perf_counter() - start
                    variants = [(arm, outcome)]
                    if arm == "C3_harmony_posneg_scope":
                        variants.append(("C3o_harmony_scope+ORACLE_authorization", oracle_authorization(frame, outcome, gold)))
                    for name, o in variants:
                        used = budget + o.extra_judgments
                        rows.append({"dataset": ds, "pool": pool_kind, "split": "test", "arm": name, "budget": budget,
                                     "judgments_used": used, "trial_seed": seed, "feedback": "simulated_oracle_from_reference_labels",
                                     **score(frame, o, gold, used), "runtime_s": round(elapsed, 3),
                                     "llm_calls": 0, "llm_cost_usd": 0.0, "notes": json.dumps(o.notes) if o.notes else ""})
                print(ds, pool_kind, seed, budget, flush=True)
    return rows


if __name__ == "__main__":
    command, *names = sys.argv[1:]
    if command == "calibrate":
        cal = json.loads(CALIBRATION.read_text()) if CALIBRATION.exists() else {}
        for name in names:
            cal[name] = calibrate(name)
            print(name, {k: v["tau"] for k, v in cal[name].items()})
        write_json(CALIBRATION, cal)
    elif command == "run":
        (OUT / "runs").mkdir(parents=True, exist_ok=True)
        for name in names:
            pd.DataFrame(run(name)).to_csv(OUT / "runs" / f"free_arms_{name}.csv", index=False)
