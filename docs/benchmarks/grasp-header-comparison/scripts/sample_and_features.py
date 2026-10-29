"""Attach trace evidence to cells and draw the reproducible stratified pilot sample.

Trace coverage: every downloaded shard (each published shard is a shuffled, label-independent
6,000-record subset of the 36,950 records). Features are computed for all covered targets.
Sampling frame: targets whose trace is in SAMPLE_SHARD, fixed before further shards arrived.

Also writes record_execution.json: per record, annotate-call count, whether the run called stop,
and whether its final message contains a tool call as plain text (unparsed by the harness).

Per-cell trace features (from GRASP's own tool calls, no reference labels):
  mention_searches      search_entity calls whose query equals the mention (case-folded)
  same_label_candidates candidates in those searches whose label equals the mention
  label_ambiguous       same_label_candidates >= 2
  grasp_cell_qid        the QID GRASP's final state assigned to this cell (sanity check)
Evaluation-only features (use reference labels; never sent to any model):
  gold_in_mention_search, gold_in_any_result, gold_rank_in_mention_search,
  mention_gold_variety (distinct reference answers for this mention across the corpus)

Strata (mutually exclusive, assigned in this priority order; <=3 cells per table per stratum,
one cell per GRASP record):
  context_dependent_repeat  mention occurs >=5 times corpus-wide with >=2 distinct reference answers
  label_ambiguous           >=2 same-label candidates in GRASP's own search
  gold_nil_pred_linked, pred_nil_gold_linked, wrong_entity, nil_correct, correct_linked

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/sample_and_features.py
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
SEED = 20261022
PER_STRATUM = 40
PER_TABLE = 3
SAMPLE_SHARD = "start-6k"
STRATA = [
    "context_dependent_repeat",
    "label_ambiguous",
    "gold_nil_pred_linked",
    "pred_nil_gold_linked",
    "wrong_entity",
    "nil_correct",
    "correct_linked",
]


def fold(value: str) -> str:
    return " ".join(str(value or "").casefold().split())


def outcome(cell: dict) -> str:
    if cell["gold_is_nil"]:
        return "nil_correct" if cell["grasp_prediction"] == "NIL" else "gold_nil_pred_linked"
    if cell["grasp_prediction"] == "NIL":
        return "pred_nil_gold_linked"
    return "correct_linked" if cell["baseline_correct"] else "wrong_entity"


def main() -> None:
    cells = pq.read_table(OUT / "cells.parquet").to_pylist()
    traces = {
        row["record_id"]: row
        for row in duckdb.connect()
        .execute(
            f"SELECT *, regexp_extract(filename, '([^/]+)\\.parquet$', 1) AS shard "
            f"FROM read_parquet('{OUT}/traces/*.parquet', filename=true)"
        )
        .to_arrow_table()
        .to_pylist()
    }
    execution = {}
    for record_id, trace in traces.items():
        names = [c["name"] for c in json.loads(trace["tool_calls_json"])]
        tail = trace["reasoning"][-1500:]
        execution[str(record_id)] = {
            "n_annot": names.count("annotate"),
            "stopped": "stop" in names,
            "text_tool": "<tool_call>" in tail or '"name":' in tail[-400:],
        }
    (OUT / "record_execution.json").write_text(json.dumps(execution))
    variety: dict[str, set] = defaultdict(set)
    frequency: Counter[str] = Counter()
    for cell in cells:
        key = fold(cell["mention"])
        frequency[key] += 1
        variety[key].add("NIL" if cell["gold_is_nil"] else tuple(sorted(cell["gold_qids"])))
    framed = []
    for cell in cells:
        trace = traces.get(cell["grasp_record_id"])
        key = fold(cell["mention"])
        cell["mention_frequency"] = frequency[key]
        cell["mention_gold_variety"] = len(variety[key])
        cell["outcome"] = outcome(cell)
        if trace is None:
            continue
        calls = json.loads(trace["tool_calls_json"])
        searches = [
            c for c in calls
            if c["name"] == "search_entity" and fold(json.loads(c["args"] or "{}").get("query", "")) == key
        ]
        ranked = [item for c in searches for item in c["ranked"]]
        gold = set(cell["gold_qids"])
        same_label = {item["qid"] for item in ranked if fold(item["label"]) == key}
        gold_ranks = [item["rank"] for item in ranked if item["qid"] in gold]
        final = {
            (a["row"], a["column"]): a["qid"] for a in json.loads(trace["annotations_json"])
        }
        cell.update(
            {
                "trace_shard": trace["shard"],
                "trace_steps": trace["steps"],
                "trace_prompt_tokens": trace["prompt_tokens"],
                "trace_completion_tokens": trace["completion_tokens"],
                "tool_call_count": len(calls),
                "tool_names": json.dumps(Counter(c["name"] for c in calls)),
                "mention_searches": len(searches),
                "same_label_candidates": len(same_label),
                "label_ambiguous": len(same_label) >= 2,
                "grasp_cell_qid": final.get((cell["window_row"], cell["column_index"]), "NIL"),
                "gold_in_mention_search": bool(gold_ranks),
                "gold_rank_in_mention_search": min(gold_ranks) if gold_ranks else None,
                "gold_in_any_result": bool(gold & {q for c in calls for q in c["result_qids"]}),
            }
        )
        framed.append(cell)
    for cell in framed:
        if cell["mention_frequency"] >= 5 and cell["mention_gold_variety"] >= 2:
            cell["stratum"] = "context_dependent_repeat"
        elif cell["label_ambiguous"]:
            cell["stratum"] = "label_ambiguous"
        else:
            cell["stratum"] = cell["outcome"]
    pool = [cell for cell in framed if cell["trace_shard"] == SAMPLE_SHARD]
    rng = random.Random(SEED)
    rng.shuffle(pool)
    used_records: set[int] = set()
    per_table: Counter[tuple[str, str]] = Counter()
    chosen: dict[str, list[dict]] = defaultdict(list)
    for cell in pool:
        stratum = cell["stratum"]
        if (
            len(chosen[stratum]) >= PER_STRATUM
            or cell["grasp_record_id"] in used_records
            or per_table[(stratum, cell["table_id"])] >= PER_TABLE
        ):
            continue
        chosen[stratum].append(cell)
        used_records.add(cell["grasp_record_id"])
        per_table[(stratum, cell["table_id"])] += 1
    sample = [cell for stratum in STRATA for cell in chosen[stratum]]
    for cell in framed:
        cell["in_sample"] = cell["grasp_record_id"] in used_records
        cell["is_seed_cell"] = False
    for cell in sample:
        cell["is_seed_cell"] = True
    pq.write_table(pa.Table.from_pylist(framed), OUT / "frame_cells.parquet", compression="zstd")
    records = sorted(used_records)
    (OUT / "pilot_record_ids.json").write_text(json.dumps(records))
    summary = {
        "seed": SEED,
        "covered_targets": len(framed),
        "covered_records": len({c["grasp_record_id"] for c in framed}),
        "covered_tables": len({c["table_id"] for c in framed}),
        "sample_shard": SAMPLE_SHARD,
        "frame_targets": len(pool),
        "frame_records": len({c["grasp_record_id"] for c in pool}),
        "frame_tables": len({c["table_id"] for c in pool}),
        "trace_cell_qid_matches_published": sum(
            c["grasp_cell_qid"] == c["grasp_prediction"] for c in framed
        ) / len(framed),
        "frame_stratum_counts": dict(Counter(c["stratum"] for c in pool)),
        "covered_outcome_counts": dict(Counter(c["outcome"] for c in framed)),
        "sample_seed_cells": {s: len(chosen[s]) for s in STRATA},
        "sample_records": len(records),
        "sample_all_target_cells": sum(c["in_sample"] for c in framed),
        "sample_tables": len({c["table_id"] for c in sample}),
    }
    (OUT / "sample_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
