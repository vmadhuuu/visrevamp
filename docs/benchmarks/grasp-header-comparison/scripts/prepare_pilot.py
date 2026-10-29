"""Write the pilot GRASP inputs for each condition and estimate their API cost from real traces.

Conditions (identical records, identical order; only ``table.header`` differs):
  B   baseline_rerun   original published input lines, verbatim. Re-running B on the same
                       infrastructure as H separates the header effect from model-serving,
                       KG-snapshot and sampling differences versus the published 2025 run.
  H   headers          verified authentic headers; unverified columns keep "unknown".
GRASP's CEA task has no caption field, so a caption condition would require changing the
task prompt; it is intentionally not generated (captions exist for 45 verified tables only).

Cost: each record's published trace gives its exact prompt/completion token totals; we price
them at a conservative hosted rate for Qwen3-Next-80B-A3B-Instruct and assume no prompt caching.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/prepare_pilot.py
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
ORIGINAL = Path("data/mammotab25/external_baselines/adfr_grasp_published/published_inputs/target_mammotab_2025.jsonl")
PRICE_IN, PRICE_OUT = 0.15, 1.50  # USD per million tokens (Together AI list price, 2026-10)
BUDGET_USD = 20.0
# Abort a record past this many prompt tokens (4 of 6,000 traced records exceed it; one looped to
# max_steps=1024 and used 134M). Aborted records are reported, never silently rescored.
RECORD_PROMPT_GUARD = 2_000_000


def main() -> None:
    records = json.loads((OUT / "pilot_record_ids.json").read_text())
    wanted = set(records)
    lines = {
        name: {i: line for i, line in enumerate(path.open()) if i in wanted}
        for name, path in (("baseline_rerun", ORIGINAL), ("headers", OUT / "inputs_headers.jsonl"))
    }
    for name, chosen in lines.items():
        with (OUT / f"pilot_{name}.jsonl").open("w") as handle:
            for record_id in records:
                handle.write(chosen[record_id])
    changed = sum(
        json.loads(lines["baseline_rerun"][r])["table"]["header"] != json.loads(lines["headers"][r])["table"]["header"]
        for r in records
    )
    tokens = duckdb.connect().execute(
        f"""SELECT sum(prompt_tokens), sum(completion_tokens), max(prompt_tokens), count(*),
                   sum(least(prompt_tokens, {RECORD_PROMPT_GUARD})),
                   count(*) FILTER (WHERE prompt_tokens > {RECORD_PROMPT_GUARD})
            FROM '{OUT}/traces/*.parquet' WHERE record_id IN ({','.join(map(str, records))})"""
    ).fetchone()
    corpus = duckdb.connect().execute(
        f"SELECT avg(prompt_tokens), avg(completion_tokens) FROM '{OUT}/traces/*.parquet'"
    ).fetchone()
    per_condition = (tokens[0] * PRICE_IN + tokens[1] * PRICE_OUT) / 1e6
    guarded = (tokens[4] * PRICE_IN + tokens[1] * PRICE_OUT) / 1e6
    full = 36950 * (corpus[0] * PRICE_IN + corpus[1] * PRICE_OUT) / 1e6
    estimate = {
        "pilot_records": len(records),
        "records_whose_header_changes": changed,
        "pilot_prompt_tokens_per_condition": tokens[0],
        "pilot_completion_tokens_per_condition": tokens[1],
        "max_prompt_tokens_single_record": tokens[2],
        "price_usd_per_million": {"input": PRICE_IN, "output": PRICE_OUT, "caching": "assumed none"},
        "pilot_cost_usd_per_condition": round(per_condition, 2),
        "pilot_cost_usd_B_plus_H": round(2 * per_condition, 2),
        "smoke_test_10_records_usd": round(2 * guarded * 10 / len(records), 2),
        "full_corpus_cost_usd_per_condition": round(full, 0),
        "budget_usd": BUDGET_USD,
        "within_budget_unguarded": 2 * per_condition <= BUDGET_USD,
        "record_prompt_guard_tokens": RECORD_PROMPT_GUARD,
        "pilot_records_over_guard_in_baseline_trace": tokens[5],
        "guarded_pilot_cost_usd_per_condition": round(guarded, 2),
        "guarded_pilot_cost_usd_B_plus_H": round(2 * guarded, 2),
        "within_budget_guarded": 2 * guarded <= BUDGET_USD,
        "caveat": "token use under authentic headers may differ from the headerless trace",
    }
    (OUT / "cost_estimate.json").write_text(json.dumps(estimate, indent=2))
    print(json.dumps(estimate, indent=2))


if __name__ == "__main__":
    main()
