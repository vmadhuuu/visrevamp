"""How far can one corrected cell be propagated before it starts breaking other cells?

Oracle simulation over the full published baseline (84,907 targets; reference labels used for
scoring only). A population is every cell sharing a normalized mention and GRASP's current
prediction. For each population containing an error, the seed is its first error cell by
target_id; the "human" correction is the seed's reference answer (first accepted QID or NIL).
The correction is copied to the other population members inside a scope:

  mention_corpus     every cell with the same mention and current link (unrestricted)
  same_header        ... and the same verified authentic header (cross-table)
  same_table         ... and the same table
  same_table_column  ... and the same table and column

For each scope we count members fixed (wrong -> right), broken (right -> wrong) and still wrong,
overall and by the seed's error category (trace-covered seeds only, from covered_errors.csv).
Also lists real mentions whose reference answers differ by context (examples for the reports).

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/propagation_scope.py
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
DOCS = Path("../docs/benchmarks/grasp-header-comparison/data")
SCOPES = {
    "mention_corpus": lambda c: (),
    "same_header": lambda c: (c["authentic_header"].casefold() if c["header_available"] else f"<none:{c['table_id']}:{c['column_index']}>",),
    "same_table": lambda c: (c["table_id"],),
    "same_table_column": lambda c: (c["table_id"], c["column_index"]),
}


def answer(cell: dict) -> str:
    return "NIL" if cell["gold_is_nil"] else cell["gold_qids"][0]


def accepts(cell: dict, qid: str) -> bool:
    return qid == "NIL" if cell["gold_is_nil"] else qid in cell["gold_qids"]


def main() -> None:
    cells = pq.read_table(OUT / "cells.parquet").to_pylist()
    populations: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for cell in cells:
        populations[(" ".join(cell["mention"].casefold().split()), cell["grasp_prediction"])].append(cell)
    category = {
        row["target_id"]: row["category"] if row["category"] in ("nil_overlink", "execution_failure") else row["subcategory"]
        for row in csv.DictReader((DOCS / "covered_errors.csv").open())
    }
    results, by_category = {}, defaultdict(dict)
    for scope, key in SCOPES.items():
        tally = Counter()
        per = defaultdict(Counter)
        for members in populations.values():
            errors = sorted((c for c in members if not c["baseline_correct"]), key=lambda c: c["target_id"])
            if not errors or len(members) < 2:
                continue
            seed = errors[0]
            correction = answer(seed)
            group = per[category.get(seed["target_id"], "<seed not trace-covered>")]
            for cell in members:
                if cell is seed:
                    continue
                if key(cell) != key(seed):
                    tally["outside_scope_errors"] += not cell["baseline_correct"]
                    continue
                now = accepts(cell, correction)
                outcome = ("broken" if not now else "unchanged_correct") if cell["baseline_correct"] else (
                    "fixed" if now else "still_wrong")
                tally[outcome] += 1
                group[outcome] += 1
            tally["seeds"] += 1
            group["seeds"] += 1
        for name, counts in per.items():
            by_category[name][scope] = {k: counts[k] for k in ("seeds", "fixed", "broken", "still_wrong")}
        tally["net"] = tally["fixed"] - tally["broken"]
        touched = tally["fixed"] + tally["broken"] + tally["still_wrong"] + tally["unchanged_correct"]
        tally["precision_of_changes"] = round(tally["fixed"] / max(tally["fixed"] + tally["broken"] + tally["still_wrong"], 1), 3)
        tally["members_in_scope"] = touched
        results[scope] = dict(tally)
    # Real examples: same mention, same GRASP link, several distinct reference answers.
    examples = []
    for (mention, prediction), members in populations.items():
        answers = Counter(answer(c) for c in members)
        tables = {c["table_id"] for c in members}
        if len(answers) >= 3 and len(tables) >= 3 and sum(not c["baseline_correct"] for c in members) >= 3:
            examples.append(
                {
                    "mention": mention,
                    "grasp_prediction": prediction,
                    "cells": len(members),
                    "tables": len(tables),
                    "distinct_reference_answers": len(answers),
                    "baseline_correct": sum(c["baseline_correct"] for c in members),
                    "top_answers": answers.most_common(6),
                    "headers": Counter(c["authentic_header"] for c in members).most_common(4),
                    "example_cells": [
                        {k: c[k] for k in ("target_id", "table_id", "challenge_row_index", "column_index", "authentic_header")}
                        | {"reference": answer(c)}
                        for c in sorted(members, key=lambda c: c["target_id"])[:6]
                    ],
                }
            )
    examples.sort(key=lambda e: (-e["distinct_reference_answers"], -e["cells"]))
    # Within one table: same mention and link, >=3 cells, >=2 reference answers (markers excluded).
    within: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for (mention, prediction), members in populations.items():
        for cell in members:
            within[(cell["table_id"], mention, prediction)].append(cell)
    table_examples = []
    for (table, mention, prediction), members in within.items():
        answers = Counter(answer(c) for c in members)
        if len(answers) >= 2 and len(members) >= 3 and mention not in ("x", "→", "-", "—", ""):
            table_examples.append(
                {
                    "table_id": table, "mention": mention, "grasp_prediction": prediction,
                    "cells": len(members), "distinct_reference_answers": len(answers),
                    "cells_by_position": [
                        {"row": c["challenge_row_index"], "column": c["column_index"],
                         "header": c["authentic_header"], "reference": answer(c)}
                        for c in sorted(members, key=lambda c: (c["challenge_row_index"], c["column_index"]))[:8]
                    ],
                }
            )
    table_examples.sort(key=lambda e: (-e["distinct_reference_answers"], -e["cells"]))
    report = {"scopes": results, "by_seed_category": by_category, "context_dependent_examples": examples[:40], "context_dependent_population_count": len(examples),
              "within_table_conflicts": table_examples[:40], "within_table_conflict_count": len(table_examples)}
    (DOCS / "propagation_scope.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(results, indent=2))
    for name, scopes in sorted(by_category.items()):
        print(name, {s: (v["seeds"], v["fixed"], v["broken"], v["still_wrong"]) for s, v in scopes.items()})
    for example in examples[:15]:
        print(example["mention"], example["grasp_prediction"], example["cells"], example["tables"],
              example["distinct_reference_answers"], example["baseline_correct"], example["top_answers"][:4], example["headers"][:3])


if __name__ == "__main__":
    main()
