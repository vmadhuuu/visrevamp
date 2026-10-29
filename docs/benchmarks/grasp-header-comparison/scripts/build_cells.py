"""Build the cell-level baseline table and the header-enriched GRASP inputs.

Outputs (backend/data/mammotab25/analysis/grasp-header-comparison-v1/):
  cells.parquet              one row per SemTab CEA target: coordinates, GRASP input record id,
                             published GRASP prediction, reference (evaluation only), and the
                             verified source header/caption for the target column.
  inputs_headers.jsonl       GRASP's published input file with only ``table.header`` changed:
                             a column gets its authentic name when it passes per-column source
                             verification, otherwise it keeps GRASP's original "unknown".
  header_audit.json          availability counts and an input-diff audit.

Headers come from ``app.real_data.source_headers.verified_mammotab_headers`` (the same
row-index, width and >=80% cell-agreement check the UI uses). Reference labels are joined into
cells.parquet for scoring only; they are never read when writing inputs_headers.jsonl.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/build_cells.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path.cwd()))
from app.real_data.source_headers import verified_mammotab_headers  # noqa: E402

ROOT = Path("data/mammotab25")
GRASP = ROOT / "external_baselines/adfr_grasp_published"
INPUT = GRASP / "published_inputs/target_mammotab_2025.jsonl"
OUT = ROOT / "analysis/grasp-header-comparison-v1"
WD = "http://www.wikidata.org/entity/"


def load_records() -> list[dict]:
    return [json.loads(line) for line in INPUT.open()]


def write_header_inputs(records: list[dict]) -> dict:
    headers = {name: verified_mammotab_headers(name) for name in sorted({r["name"] for r in records})}
    changed_records = changed_columns = 0
    with (OUT / "inputs_headers.jsonl").open("w") as handle:
        for record in records:
            recovered = headers[record["name"]]
            names = recovered["headers"] if recovered["verified"] else []
            new = json.loads(json.dumps(record))
            width = len(record["table"]["header"])
            new["table"]["header"] = [
                names[i] if i < len(names) and names[i] else "unknown" for i in range(width)
            ]
            diff = sum(a != b for a, b in zip(record["table"]["header"], new["table"]["header"], strict=True))
            changed_columns += diff
            changed_records += diff > 0
            assert {k: v for k, v in new["table"].items() if k != "header"} == {
                k: v for k, v in record["table"].items() if k != "header"
            }
            handle.write(json.dumps(new, ensure_ascii=False) + "\n")
    tables = list(headers.values())
    return {
        "headers": headers,
        "audit": {
            "input_records": len(records),
            "records_with_any_header": changed_records,
            "columns_changed_from_unknown": changed_columns,
            "tables": len(tables),
            "tables_with_verified_headers": sum(t["verified"] for t in tables),
            "tables_with_caption": sum(bool(t.get("caption")) for t in tables if t["verified"]),
            "unverified_reasons": dict(Counter(t["reason"] for t in tables if not t["verified"])),
            "only_field_changed": "table.header",
        },
    }


def build_cells(records: list[dict], headers: dict) -> list[dict]:
    record_of = {}
    for index, record in enumerate(records):
        record_of[(record["name"], record["offset"] + record["table"]["annotate_rows"][0] + 1)] = index
    db = duckdb.connect()
    rows = db.execute(
        f"""
        SELECT e.target_id, e.table_id, e.row_index, b.challenge_row_index, e.column_index,
               e.raw_value, e.normalized_value, e.predicted_entity_uri, e.accepted_uris,
               e.label_state, e.correct
        FROM '{GRASP}/evaluation/targets.parquet' e
        JOIN '{ROOT}/benchmark/semtab-2025-round-1/targets.parquet' b USING (target_id)
        ORDER BY e.table_id, b.challenge_row_index, e.column_index
        """
    ).fetchall()
    out = []
    for (target_id, table_id, row_index, challenge_row, column, raw, normalized, predicted,
         accepted, label_state, correct) in rows:
        recovered = headers[table_id]
        names = recovered["headers"] if recovered["verified"] else []
        header = names[column] if column < len(names) else ""
        record_id = record_of[(table_id, int(challenge_row))]
        record = records[record_id]
        out.append(
            {
                "target_id": target_id,
                "table_id": table_id,
                "row_index": int(row_index),
                "challenge_row_index": int(challenge_row),
                "column_index": int(column),
                "grasp_record_id": record_id,
                "window_row": record["table"]["annotate_rows"][0],
                "mention": raw,
                "normalized_mention": normalized,
                "grasp_prediction": "NIL" if predicted == "NIL" else predicted.removeprefix(WD),
                "gold_qids": [uri.removeprefix(WD) for uri in (accepted or [])],
                "gold_is_nil": label_state == "NIL",
                "baseline_correct": bool(correct),
                "authentic_header": header,
                "header_available": bool(header),
                "column_equal_fraction": (recovered.get("column_equal_fractions") or [None] * (column + 1))[column]
                if recovered["verified"]
                else None,
                "caption": recovered.get("caption") or "" if recovered["verified"] else "",
            }
        )
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    records = load_records()
    built = write_header_inputs(records)
    cells = build_cells(records, built["headers"])
    pq.write_table(pa.Table.from_pylist(cells), OUT / "cells.parquet", compression="zstd")
    audit = built["audit"] | {
        "targets": len(cells),
        "targets_with_header": sum(c["header_available"] for c in cells),
        "baseline_accuracy": sum(c["baseline_correct"] for c in cells) / len(cells),
    }
    (OUT / "header_audit.json").write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
