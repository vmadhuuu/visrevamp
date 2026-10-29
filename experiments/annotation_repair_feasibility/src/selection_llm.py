"""Paid arm E (LLM-inferred rules) under the W1a selection strategies, on the LLM pool.

E receives exactly the judgments a free propagation arm receives for the same order (selection.py
builds the order; the simulated reviewer answers it). Boundary and error x size orders are
deterministic apart from ties, so one trial seed is run per budget. Spend is capped by
configs/experiment.json (llm.budget_usd) through the LLM client's guard; cached prompts cost $0.

Run: python -I src/selection_llm.py run s2abel aida aidaclean cweb wnedwiki
     python -I src/selection_llm.py score s2abel aida aidaclean cweb wnedwiki
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, LLM, OUT, BudgetExceeded, total_spent
from evaluate import CALIBRATION, score
from evaluate_llm import outcome_E
from protocol import Reviewer, gold_labels, pool
from selection import _features, error_model, orders

STRATEGIES = ("boundary", "error_x_size_one_per_pop")
SEED = 11


def judged_orders(ds: str) -> tuple[pd.DataFrame, dict[str, list]]:
    taus = {k: v["tau"] for k, v in json.loads(CALIBRATION.read_text())[ds].items()}
    model, base_rate, _ = error_model(ds)
    frame = pool(ds, "test", "llm")
    q0 = model.predict_proba(_features(ds, frame))[:, 1]
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    out = {}
    for strategy, order in orders(ds, frame, taus["D1p"], q0, base_rate, SEED).items():
        if strategy in STRATEGIES:
            reviewer = Reviewer(ds)
            out[strategy] = [reviewer.judge(m, initial[m]) for m in order]
    return frame, out


def run(names: list[str]) -> None:
    from llm_arms import run_E

    llm = LLM()
    try:
        for strategy in STRATEGIES:
            for ds in names:
                _, answers = judged_orders(ds)
                for budget in CONFIG["budgets"]:
                    o = run_E(llm, ds, SEED, budget, answers[strategy][:budget], strategy=strategy)
                    print(ds, strategy, budget, o.notes, f"spent ${total_spent():.2f}", flush=True)
    except BudgetExceeded as exc:
        print("STOPPED:", exc, flush=True)


def scores(names: list[str]) -> pd.DataFrame:
    rows = []
    for ds in names:
        frame, answers = judged_orders(ds)
        gold = gold_labels(ds)
        for strategy, ans in answers.items():
            for budget in CONFIG["budgets"]:
                o = outcome_E(ds, frame, SEED, budget, ans[:budget], strategy=strategy)
                if o is not None:
                    rows.append({"dataset": ds, "pool": "llm", "strategy": strategy, "propagator": "E_llm_inferred_rules", "budget": budget,
                                 "trial_seed": SEED, **score(frame, o, gold, budget), **o.notes})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    command, *names = sys.argv[1:]
    if command == "run":
        run(names)
    else:
        result = scores(names)
        result.to_csv(OUT / "selection" / "llm_E_by_strategy.csv", index=False)
        print(result[["dataset", "strategy", "budget", "net_gain", "damage", "llm_calls", "llm_cost_usd"]].to_string(index=False))
