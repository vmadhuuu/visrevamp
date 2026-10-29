"""Score the paid arms from their logged outputs (no API calls) and analyse A's residual errors.

Run: python -I src/evaluate_llm.py s2abel aida
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, NIL, OUT, read_jsonl, write_json
from evaluate import judgments_for, score
from llm_arms import LLM_OUT, outcomes_A, with_direct
from methods import Outcome, direct, organise
from protocol import gold_labels, pool


def outcome_E(ds: str, frame: pd.DataFrame, seed: int, budget: int, judgments, strategy: str = "pps_roundrobin") -> Outcome | None:
    # Records written before selection strategies existed have no "strategy" field: they used pps_roundrobin.
    logged = [r for r in read_jsonl(LLM_OUT / f"E_{ds}.jsonl") if r.get("strategy", "pps_roundrobin") == strategy]
    if budget not in {r["budget"] for r in logged}:
        return None  # E was not run at this budget (a seed set without corrections is not a run)
    records = {r["key"]: r for r in logged if r["seed"] == seed and r["budget"] == budget}
    t = organise(frame, judgments)
    if set(t.positives) - set(records):
        return None  # run incomplete for this (seed, budget)
    out = direct(judgments)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    calls = cost = 0
    rules = {}
    for key in t.positives:
        rec = records[key]
        calls += 1
        cost += rec["result"]["cost_usd"]
        output = rec["result"].get("output") or {}
        rules[key] = {k: output.get(k) for k in ("rule", "exceptions", "scope")}
        allowed = {s for s, e in rec["codebook"].items() if e in t.positives[key]}
        for d in output.get("decisions") or []:
            mid = rec["ids"].get(d["id"])
            if mid is None or mid in t.reviewed or mid in t.defers:
                continue
            if d["action"] == "apply" and d["label"] in allowed and rec["codebook"][d["label"]] != initial[mid]:
                out.changes[mid] = rec["codebook"][d["label"]]
            elif d["action"] == "abstain":
                out.abstained.add(mid)
    out.notes = {"llm_calls": calls, "llm_cost_usd": round(cost, 4)}
    out.rules = rules  # type: ignore[attr-defined]
    return out


def rows_for(ds: str) -> list[dict]:
    frame = pool(ds, "test", "llm")
    gold = gold_labels(ds)
    rows = []
    agents = outcomes_A(ds) if (LLM_OUT / f"A_{ds}.jsonl").exists() else {}

    def row(arm, o, budget, used, seed):
        return {"dataset": ds, "pool": "llm", "split": "test", "arm": arm, "budget": budget, "judgments_used": used, "trial_seed": seed,
                "feedback": "none" if used == 0 else "simulated_oracle_from_reference_labels", **score(frame, o, gold, used),
                "llm_calls": o.notes.get("llm_calls", 0), "llm_cost_usd": o.notes.get("llm_cost_usd", 0.0), "notes": ""}

    for name, o in agents.items():
        rows.append(row(name, o, 0, 0, None))
    for seed in CONFIG["seeds"]:
        for budget in CONFIG["budgets"]:
            j = judgments_for(ds, frame, seed, budget)
            if "A_agent_conservative_verified" in agents:
                rows.append(row("A+B_conservative_agent_then_direct", with_direct(agents["A_agent_conservative_verified"], j), budget, budget, seed))
            e = outcome_E(ds, frame, seed, budget, j)
            if e is not None:
                rows.append(row("E_llm_inferred_rules", e, budget, budget, seed))
    return rows


def residual_A(ds: str) -> dict:
    """Why do errors survive the conservative agent? Uses reference labels (analysis only)."""
    frame = pool(ds, "test", "llm")
    gold = gold_labels(ds)
    agg = outcomes_A(ds)["A_agent_aggressive"]
    con = outcomes_A(ds)["A_agent_conservative_verified"]
    kept = Counter()
    for r in frame.itertuples():
        g = gold[r.mention_id]
        if g == "UNMAPPED" or r.initial == g:
            continue
        final = con.changes.get(r.mention_id, r.initial)
        if final == g:
            kept["fixed"] += 1
            continue
        in_cands = g in set(r.candidates) or g == NIL
        if r.mention_id in agg.changes and agg.changes[r.mention_id] == g:
            kept["right_fix_proposed_but_filtered_by_verifier/confidence"] += 1
        elif r.mention_id in agg.changes:
            kept["proposed_wrong_alternative"] += 1
        elif r.mention_id in agg.abstained:
            kept["abstained" + ("" if in_cands else " (gold not in candidates)")] += 1
        elif not in_cands:
            kept["gold_not_in_candidates (unfixable without new evidence)"] += 1
        else:
            kept["kept_wrong_label (gold was offered)"] += 1
    return dict(kept)


if __name__ == "__main__":
    all_rows, residual = [], {}
    for ds in sys.argv[1:]:
        all_rows += rows_for(ds)
        if (LLM_OUT / f"A_{ds}.jsonl").exists():
            residual[ds] = residual_A(ds)
    (OUT / "runs").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(all_rows).to_csv(OUT / "runs" / "llm_arms.csv", index=False)
    write_json(OUT / "runs" / "A_residual_errors.json", residual)
    print(json.dumps(residual, indent=1))
