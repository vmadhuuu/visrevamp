"""Analyse the lab runs: header effect against the run-to-run noise floor.

Reads data/grasp_header_comparison_cells.csv (written by compare_conditions.py) and
data/sample_cells.csv (baseline error categories). Reference labels are used for scoring only.

Reports:
  - accuracy per condition and paired differences with 95% intervals from a cluster bootstrap
    over tables (cells in one table are not independent);
  - robust transitions: cells whose correctness agrees in both baseline runs (B and B2), then
    fixed / broken by headers; cells where B and B2 disagree are "unstable" and reported apart;
  - a negative control: records whose input did not change (no verified header), where any H vs B
    difference is noise by construction;
  - breakdowns by stratum, published outcome, header availability, and baseline error category;
  - persistent errors (wrong in B, B2 and H) by category;
  - every robust fix and break, for qualitative review.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/analyze_lab_results.py
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path("../docs/benchmarks/grasp-header-comparison/data")
OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
SEED = 20261024
BOOTSTRAP = 5000


def truth(value: str) -> bool:
    return value == "True"


def pattern(row: dict) -> str:
    """Coarse error pattern of the published baseline (from error_taxonomy.py)."""
    if row["category"] == "correct":
        return "published correct"
    if row["category"] in ("nil_overlink", "execution_failure"):
        return row["category"]
    return row["subcategory"]


def bootstrap(rows: list[dict], left: str, right: str) -> dict:
    by_table: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in rows:
        by_table[row["table_id"]].append((row[left], row[right]))
    tables = list(by_table)
    rng = random.Random(SEED)
    deltas = []
    for _ in range(BOOTSTRAP):
        pairs = [pair for table in rng.choices(tables, k=len(tables)) for pair in by_table[table]]
        deltas.append(sum(after - before for before, after in pairs) / len(pairs))
    deltas.sort()
    point = sum(row[right] - row[left] for row in rows) / len(rows)
    return {
        "difference_points": round(100 * point, 2),
        "ci95_points": [round(100 * deltas[int(0.025 * BOOTSTRAP)], 2), round(100 * deltas[int(0.975 * BOOTSTRAP)], 2)],
        "share_of_bootstrap_above_zero": round(sum(d > 0 for d in deltas) / BOOTSTRAP, 3),
    }


def transitions(rows: list[dict]) -> dict:
    counts = Counter()
    for row in rows:
        if row["B"] != row["B2"]:
            counts["unstable_baseline"] += 1
        elif not row["B"]:
            counts["fixed" if row["H"] else "persistent_error"] += 1
        else:
            counts["correct_all" if row["H"] else "broken"] += 1
    counts["net"] = counts["fixed"] - counts["broken"]
    return dict(counts)


def flips(rows: list[dict], left: str, right: str) -> dict:
    fixed = sum(not r[left] and r[right] for r in rows)
    broken = sum(r[left] and not r[right] for r in rows)
    return {"cells": len(rows), "fixed": fixed, "broken": broken, "net": fixed - broken,
            "flip_rate": round((fixed + broken) / max(len(rows), 1), 3)}


def main() -> None:
    category = {r["target_id"]: r for r in csv.DictReader((DATA / "sample_cells.csv").open())}
    pilot = {json.loads(line)["name"] + ":" + str(i): json.loads(line) for i, line in enumerate((OUT / "pilot_headers.jsonl").open())}
    unchanged_records = set()
    baseline_lines = (OUT / "pilot_baseline_rerun.jsonl").read_text().splitlines()
    record_ids = json.loads((OUT / "pilot_record_ids.json").read_text())
    for position, (b, h) in enumerate(zip(baseline_lines, (OUT / "pilot_headers.jsonl").read_text().splitlines(), strict=True)):
        if b == h:
            unchanged_records.add(record_ids[position])
    del pilot
    rows = []
    for raw in csv.DictReader((DATA / "grasp_header_comparison_cells.csv").open()):
        cell = category[raw["target_id"]]
        rows.append({
            **raw,
            "P": truth(raw["published_correct"]),
            "B": truth(raw["baseline_rerun_correct"]),
            "B2": truth(raw["baseline_rerun_2_correct"]),
            "H": truth(raw["headers_correct"]),
            "header_changed": int(raw["grasp_record_id"]) not in unchanged_records,
            "outcome": cell["outcome"],
            "category": cell["category"],
            "subcategory": cell["subcategory"],
            "gold_label": cell["gold_label"],
            "row_values": cell["row_values"],
        })
        rows[-1]["Bavg"] = (rows[-1]["B"] + rows[-1]["B2"]) / 2
    accuracy = {c: round(100 * sum(r[c] for r in rows) / len(rows), 2) for c in ("P", "B", "B2", "H")}
    changed = [r for r in rows if r["header_changed"]]
    control = [r for r in rows if not r["header_changed"]]
    groups = {
        "stratum": lambda r: r["stratum"],
        "published_outcome": lambda r: r["outcome"],
        "target_header_available": lambda r: r["header_available"],
        "baseline_error_category": lambda r: r["category"] if r["category"] == "correct" else f"{r['category']} / {r['subcategory']}",
    }
    pattern_effects = {}
    buckets_by_pattern: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        buckets_by_pattern[pattern(row)].append(row)
    for label, members in sorted(buckets_by_pattern.items(), key=lambda item: -len(item[1])):
        pattern_effects[label] = {
            "cells": len(members),
            "tables": len({r["table_id"] for r in members}),
            "acc_mean_baseline": round(100 * sum(r["Bavg"] for r in members) / len(members), 1),
            "acc_H": round(100 * sum(r["H"] for r in members) / len(members), 1),
            "H_minus_mean_baseline": bootstrap(members, "Bavg", "H"),
            "robust": transitions(members),
        }
    breakdowns = {}
    for name, key in groups.items():
        buckets: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            buckets[key(row)].append(row)
        breakdowns[name] = {
            label: {
                "cells": len(members),
                "acc_B": round(100 * sum(r["B"] for r in members) / len(members), 1),
                "acc_B2": round(100 * sum(r["B2"] for r in members) / len(members), 1),
                "acc_H": round(100 * sum(r["H"] for r in members) / len(members), 1),
                "H_vs_B": flips(members, "B", "H"),
                "B2_vs_B": flips(members, "B", "B2"),
                "robust": transitions(members),
            }
            for label, members in sorted(buckets.items(), key=lambda item: -len(item[1]))
        }
    persistent = [r for r in rows if not (r["B"] or r["B2"] or r["H"])]
    examples = {
        kind: [
            {k: r[k] for k in ("target_id", "table_id", "challenge_row_index", "column_index", "stratum", "mention",
                               "authentic_header", "gold_qids", "gold_label", "baseline_rerun_prediction",
                               "baseline_rerun_2_prediction", "headers_prediction", "published_prediction",
                               "category", "subcategory", "row_values")}
            for r in rows if (r["B"] == r["B2"]) and ((kind == "robust_fixed" and not r["B"] and r["H"]) or (kind == "robust_broken" and r["B"] and not r["H"]))
        ]
        for kind in ("robust_fixed", "robust_broken")
    }
    report = {
        "cells": len(rows),
        "tables": len({r["table_id"] for r in rows}),
        "accuracy_percent": accuracy,
        "paired_differences": {
            "H_minus_B": bootstrap(rows, "B", "H"),
            "H_minus_B2": bootstrap(rows, "B2", "H"),
            "B2_minus_B_noise": bootstrap(rows, "B", "B2"),
            "H_minus_mean_baseline": bootstrap(rows, "Bavg", "H"),
        },
        "pattern_effects": pattern_effects,
        "flips": {"H_vs_B": flips(rows, "B", "H"), "H_vs_B2": flips(rows, "B2", "H"), "B2_vs_B": flips(rows, "B", "B2")},
        "robust_transitions": transitions(rows),
        "negative_control_unchanged_input": {
            "records": len({r["grasp_record_id"] for r in control}),
            "H_vs_B": flips(control, "B", "H"), "B2_vs_B": flips(control, "B", "B2"),
        },
        "changed_input": {"H_vs_B": flips(changed, "B", "H"), "B2_vs_B": flips(changed, "B", "B2"),
                          "robust": transitions(changed)},
        "breakdowns": breakdowns,
        "persistent_errors_all_three": {
            "cells": len(persistent),
            "by_category": dict(Counter(f"{r['category']} / {r['subcategory']}" for r in persistent).most_common()),
        },
        "examples": examples,
    }
    (DATA / "lab_analysis.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps({k: v for k, v in report.items() if k not in ("breakdowns", "examples", "pattern_effects")}, indent=2))
    for label, effect in pattern_effects.items():
        d = effect["H_minus_mean_baseline"]
        print(f"{label[:52]:52s} n={effect['cells']:4d} t={effect['tables']:3d} base={effect['acc_mean_baseline']:5.1f} H={effect['acc_H']:5.1f} "
              f"diff={d['difference_points']:+6.1f} CI[{d['ci95_points'][0]:+.1f},{d['ci95_points'][1]:+.1f}] robust {effect['robust'].get('fixed', 0)}/{effect['robust'].get('broken', 0)}")


if __name__ == "__main__":
    main()
