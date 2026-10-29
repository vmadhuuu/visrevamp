#!/usr/bin/env -S python3
"""Score every target cell of the pilot records under each condition and classify transitions.

Conditions: published (AD Freiburg 2025 output), baseline_rerun (B), headers (H) and
baseline_rerun_2 (B2, a second B run that measures run-to-run sampling noise; GRASP samples at
temperature 0.4). B, H and B2 come from GRASP output files in runs/ (trace format, ``id`` = line in
the pilot input). A condition with no output file, and any record that was aborted by the lab
runner's guard or still carries a GRASP error, is reported as ``not_run``; nothing is imputed.

Transitions are computed for H against B (the controlled comparison), for B2 against B (the
noise floor: flips with no input change), and for H against the published predictions:
fixed, broken, persistent_error, correct_both.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/compare_conditions.py
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
DOCS = Path("../docs/benchmarks/grasp-header-comparison")


INPUTS = {"baseline_rerun": "baseline_rerun", "headers": "headers", "baseline_rerun_2": "baseline_rerun"}


def load_condition(name: str, records: list[int], skipped: Counter) -> dict[tuple[int, int, int], str] | None:
    path = OUT / "runs" / f"{name}.jsonl"
    if not path.exists():
        return None
    predictions = {}
    inputs = [json.loads(line) for line in (OUT / f"pilot_{INPUTS[name]}.jsonl").open()]
    for line in path.open():
        if not line.strip():
            continue
        trace = json.loads(line)
        if trace.get("aborted_by_guard") or trace.get("error") is not None:
            skipped[(name, "aborted_by_guard" if trace.get("aborted_by_guard") else "grasp_error")] += 1
            continue
        position = int(trace["id"])
        record_id = records[position]
        window_row = inputs[position]["table"]["annotate_rows"][0]
        for annotation in (trace.get("output") or {}).get("annotations") or []:
            if int(annotation["row"]) == window_row:
                qid = str(annotation["identifier"]).strip("<>").rsplit("/", 1)[-1]
                predictions[(record_id, window_row, int(annotation["column"]))] = qid
        predictions.setdefault((record_id, window_row, -1), "ran")
    return predictions


def correct(prediction: str, cell: dict) -> bool:
    if cell["gold_is_nil"]:
        return prediction == "NIL"
    return prediction in set(cell["gold_qids"])


def transition(before: bool, after: bool) -> str:
    return {(False, True): "fixed", (True, False): "broken", (False, False): "persistent_error",
            (True, True): "correct_both"}[(before, after)]


def main() -> None:
    records = json.loads((OUT / "pilot_record_ids.json").read_text())
    cells = [c for c in pq.read_table(OUT / "frame_cells.parquet").to_pylist() if c["in_sample"]]
    skipped: Counter = Counter()
    conditions = {name: load_condition(name, records, skipped) for name in INPUTS}
    rows = []
    for cell in sorted(cells, key=lambda c: (c["table_id"], c["challenge_row_index"], c["column_index"])):
        row = {
            "target_id": cell["target_id"],
            "table_id": cell["table_id"],
            "challenge_row_index": cell["challenge_row_index"],
            "column_index": cell["column_index"],
            "grasp_record_id": cell["grasp_record_id"],
            "stratum": cell["stratum"] if cell["is_seed_cell"] else "co_annotated",
            "mention": cell["mention"],
            "authentic_header": cell["authentic_header"],
            "header_available": cell["header_available"],
            "gold_qids": "|".join(cell["gold_qids"]) or "NIL",
            "published_prediction": cell["grasp_prediction"],
            "published_correct": cell["baseline_correct"],
        }
        for name, predictions in conditions.items():
            key = (cell["grasp_record_id"], cell["window_row"])
            if predictions is None or (key + (-1,)) not in predictions:
                row[f"{name}_prediction"], row[f"{name}_correct"] = "not_run", ""
                continue
            prediction = predictions.get(key + (cell["column_index"],), "NIL")
            row[f"{name}_prediction"], row[f"{name}_correct"] = prediction, correct(prediction, cell)
        for label, left, right in (("H_vs_B", "baseline_rerun", "headers"), ("B2_vs_B", "baseline_rerun", "baseline_rerun_2")):
            ran = row[f"{left}_correct"] != "" and row[f"{right}_correct"] != ""
            row[label] = transition(row[f"{left}_correct"], row[f"{right}_correct"]) if ran else "not_run"
        row["H_vs_published"] = (
            transition(row["published_correct"], row["headers_correct"]) if row["headers_correct"] != "" else "not_run"
        )
        rows.append(row)
    path = DOCS / "data" / "grasp_header_comparison_cells.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "cells": len(rows),
        "records": len(records),
        "published_accuracy": sum(r["published_correct"] for r in rows) / len(rows),
        "conditions_run": {name: p is not None for name, p in conditions.items()},
        "records_not_scored": {f"{c}:{reason}": n for (c, reason), n in skipped.items()},
        "H_vs_B": dict(Counter(r["H_vs_B"] for r in rows)),
        "B2_vs_B_noise_floor": dict(Counter(r["B2_vs_B"] for r in rows)),
        "H_vs_published": dict(Counter(r["H_vs_published"] for r in rows)),
    }
    for name in conditions:
        scored = [r for r in rows if r[f"{name}_correct"] != ""]
        summary[f"{name}_accuracy"] = sum(r[f"{name}_correct"] for r in scored) / len(scored) if scored else None
    (DOCS / "data" / "comparison_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
