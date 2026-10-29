"""Summarise the W1a selection runs (outputs/selection/runs_*.csv). No API calls.

Writes outputs/selection/summary.csv (mean and standard error per strategy x propagator x budget),
outputs/selection/paired.csv (boundary vs each other strategy, paired by trial seed) and
outputs/selection/llm_pool_vs_E.csv (the cached LLM-rules arm, which exists only for the
pps_roundrobin order on the LLM pool, next to every free strategy on that pool).

Run: python -I src/selection_summary.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT

SEL = OUT / "selection"
KEYS = ["dataset", "pool", "strategy", "propagator", "budget"]


def load() -> pd.DataFrame:
    runs = pd.concat([pd.read_csv(p) for p in sorted(SEL.glob("runs_*.csv"))], ignore_index=True)
    runs["repairs_per_judgment"] = runs.benefit / runs.judgments_used
    runs["net_per_judgment"] = runs.net_gain / runs.judgments_used
    return runs


def summary(runs: pd.DataFrame) -> pd.DataFrame:
    g = runs.groupby(KEYS)
    out = g.agg(trials=("trial_seed", "nunique"), net_gain=("net_gain", "mean"), net_gain_se=("net_gain", "sem"),
                benefit=("benefit", "mean"), damage=("damage", "mean"), propagated_changes=("propagated_changes", "mean"),
                propagation_precision=("propagation_precision", "mean"), repairs_per_judgment=("repairs_per_judgment", "mean"),
                net_per_judgment=("net_per_judgment", "mean"), errors_found_by_reviewer=("errors_found_by_reviewer", "mean"))
    return out.round(3).reset_index()


def paired(runs: pd.DataFrame, focus: str = "boundary") -> pd.DataFrame:
    wide = runs.pivot_table(index=["dataset", "pool", "propagator", "budget", "trial_seed"], columns="strategy", values="net_gain")
    rows = []
    for other in [s for s in wide.columns if s != focus]:
        d = (wide[focus] - wide[other]).groupby(level=[0, 1, 2, 3])
        rows.append(pd.DataFrame({"versus": other, "mean_diff": d.mean(), "se": d.sem(), "wins": d.apply(lambda s: int((s > 0).sum())),
                                  "ties": d.apply(lambda s: int((s == 0).sum())), "losses": d.apply(lambda s: int((s < 0).sum()))}))
    return pd.concat(rows).round(3).reset_index()


def llm_pool_vs_e(summ: pd.DataFrame) -> pd.DataFrame:
    llm = pd.read_csv(OUT / "runs" / "llm_arms.csv")
    e = llm[llm.arm == "E_llm_inferred_rules"].groupby(["dataset", "budget"]).agg(
        trials=("trial_seed", "nunique"), net_gain=("net_gain", "mean"), damage=("damage", "mean"),
        propagation_precision=("propagation_precision", "mean"), llm_cost_usd=("llm_cost_usd", "sum")).reset_index()
    e["strategy"], e["propagator"] = "pps_roundrobin", "E_llm_inferred_rules (cached)"
    free = summ[summ.pool == "llm"][["dataset", "strategy", "propagator", "budget", "trials", "net_gain", "damage", "propagation_precision"]]
    return pd.concat([free, e], ignore_index=True).round(3)


if __name__ == "__main__":
    runs = load()
    summ = summary(runs)
    summ.to_csv(SEL / "summary.csv", index=False)
    pair = paired(runs)
    pair.to_csv(SEL / "paired.csv", index=False)
    llm_pool_vs_e(summ).to_csv(SEL / "llm_pool_vs_E.csv", index=False)
    pd.set_option("display.width", 250)
    for pool_kind in ("full", "llm"):
        t = summ[(summ.pool == pool_kind) & (summ.budget == 20)]
        print(f"\n== {pool_kind} pool, budget 20: mean net gain ==")
        print(t.pivot_table(index=["dataset", "strategy"], columns="propagator", values="net_gain").round(1).to_string())
