"""Evidence-grounded classification of GRASP baseline errors in the pilot sample.

Each rule cites observable evidence only: whether the reference QID ever appeared in GRASP's own
tool results (trace), Wikidata relations between predicted and reference items (fetched by
``fetch`` below, cached in wikidata/), label equality, and mention shape. Rules are a first pass;
``persistent_errors.md`` reports the manual audit of their output.

Writes data/sample_cells.csv (every target cell of the 280 sampled GRASP records) with
category, subcategory, evidence fields, header, row context and a GRASP reasoning excerpt, and
data/covered_errors.csv (every baseline error among trace-covered targets, without reasoning) plus
data/taxonomy_counts.json.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/error_taxonomy.py
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

import duckdb

OUT = Path("data/mammotab25/analysis/grasp-header-comparison-v1")
INPUT = Path("data/mammotab25/external_baselines/adfr_grasp_published/published_inputs/target_mammotab_2025.jsonl")
DOCS = Path("../docs/benchmarks/grasp-header-comparison/data")
EDITION = re.compile(
    r"season|edition|championship|tournament|election|ceremony|festival|competition|grand prix|"
    r"\brace\b|games|\bcup\b|award|event|series|draft|final|playoff|conference|olympi|contest|"
    r"by-election|referendum|census",
    re.IGNORECASE,
)
YEARISH = re.compile(r"^\s*(?:\d{4}(?:[-–/]\d{2,4})?|q\d|r\d+|round \d+|\d+(?:st|nd|rd|th)?)\s*$", re.I)
CODE = re.compile(r"^\s*(?:[A-Z]{1,4}\d?|x|✓|•|\*)\s*$")


def fold(value: str | None) -> str:
    return " ".join(str(value or "").casefold().split())


def tokens(value: str | None) -> set[str]:
    return set(re.findall(r"\w+", fold(value)))


def describe(qid: str, entities: dict, classes: dict) -> dict:
    entity = entities.get(qid) or {}
    return {
        "qid": qid,
        "label": entity.get("label") or "",
        "description": entity.get("description") or "",
        "aliases": entity.get("aliases") or [],
        "classes": [classes.get(c) or c for c in entity.get("P31") or []],
        "related": {q for key in ("P31", "P279", "P361", "P3450") for q in entity.get(key) or []},
    }


def related(pred: dict, gold: dict) -> str | None:
    if pred["qid"] in gold["related"] or gold["qid"] in pred["related"]:
        return "direct Wikidata relation (P31/P279/P361/P3450)"
    if pred["related"] & gold["related"] and EDITION.search(" ".join(gold["classes"])):
        return None
    pl, gl = fold(pred["label"]), fold(gold["label"])
    if pl and gl and pl != gl and (pl in gl or gl in pl):
        return "one label contains the other"
    return None


def classify(cell: dict, pred: dict | None, gold: dict | None, execution: dict) -> tuple[str, str, str]:
    mention = fold(cell["mention"])
    if cell["outcome"] == "gold_nil_pred_linked":
        names = {fold(pred["label"]), *map(fold, pred["aliases"])}
        if mention in names:
            return ("nil_overlink", "linked item's label/alias equals the mention",
                    f"pred {pred['qid']} '{pred['label']}' ({pred['description']})")
        return ("nil_overlink", "linked item named differently from the mention",
                f"pred {pred['qid']} '{pred['label']}' ({pred['description']})")
    gold_classes = " ".join(gold["classes"])
    edition = bool(EDITION.search(gold_classes) or EDITION.search(gold["description"]))
    short = bool(YEARISH.match(cell["mention"] or "") or CODE.match(cell["mention"] or ""))
    person_part = (
        "human" in gold["classes"]
        and len(tokens(cell["mention"])) == 1
        and tokens(cell["mention"]) < tokens(gold["label"])
    )
    if cell["outcome"] == "pred_nil_gold_linked" and execution["n_annot"] == 0:
        how = ("tool call emitted as text; run ended" if execution["text_tool"]
               else "run stopped without any annotate call")
        return ("execution_failure", how,
                f"gold {gold['qid']} in GRASP results: {cell['gold_in_any_result']}")
    retrieved = cell["gold_in_any_result"]
    if short and edition:
        pattern = "event/season edition behind a year, code or marker"
    elif person_part:
        pattern = "partial person name (surname only)"
    elif related(pred, gold) if pred else False:
        pattern = "related item at a different granularity"
    elif pred and fold(pred["label"]) == fold(gold["label"]):
        pattern = "same-name item"
    elif not (tokens(gold["label"]) & tokens(cell["mention"])):
        pattern = "reference label shares no word with the mention"
    else:
        pattern = "other"
    stage = "retrieval_failure" if not retrieved else "selection_failure"
    if cell["outcome"] == "pred_nil_gold_linked":
        stage += "_nil"
    evidence = (
        f"pred {pred['qid']} '{pred['label']}' [{', '.join(pred['classes'])}] vs " if pred else "pred NIL vs "
    ) + f"gold {gold['qid']} '{gold['label']}' [{gold_classes}]; gold rank in mention search: " + str(
        cell["gold_rank_in_mention_search"]
    )
    return (stage, pattern, evidence)


def main() -> None:
    entities = json.loads((OUT / "wikidata/entities.json").read_text())
    classes = json.loads((OUT / "wikidata/class_labels.json").read_text())
    for qid, entity in entities.items():
        classes.setdefault(qid, entity.get("label"))
    connection = duckdb.connect()
    cells = connection.execute(
        f"SELECT * FROM '{OUT}/frame_cells.parquet' WHERE in_sample OR outcome NOT IN ('correct_linked', 'nil_correct') ORDER BY table_id, challenge_row_index, column_index"
    ).to_arrow_table().to_pylist()
    wanted = {c["grasp_record_id"] for c in cells}
    records = {i: json.loads(line) for i, line in enumerate(INPUT.open()) if i in wanted}
    execution = json.loads((OUT / "record_execution.json").read_text())
    reasoning = dict(
        connection.execute(f"SELECT record_id, reasoning FROM '{OUT}/traces/*.parquet'").fetchall()
    )
    rows = []
    for cell in cells:
        record = records[cell["grasp_record_id"]]
        pred = describe(cell["grasp_prediction"], entities, classes) if cell["grasp_prediction"] != "NIL" else None
        gold = describe(cell["gold_qids"][0], entities, classes) if cell["gold_qids"] else None
        if cell["outcome"] in ("correct_linked", "nil_correct"):
            category, sub, evidence = ("correct", "", "")
        else:
            category, sub, evidence = classify(cell, pred, gold, execution[str(cell["grasp_record_id"])])
        text = reasoning.get(cell["grasp_record_id"]) or ""
        rows.append(
            {
                "target_id": cell["target_id"],
                "table_id": cell["table_id"],
                "challenge_row_index": cell["challenge_row_index"],
                "column_index": cell["column_index"],
                "grasp_record_id": cell["grasp_record_id"],
                "in_sample": cell["in_sample"],
                "stratum": cell["stratum"] if cell["is_seed_cell"] else "co_annotated",
                "outcome": cell["outcome"],
                "mention": cell["mention"],
                "authentic_header": cell["authentic_header"],
                "caption": cell["caption"],
                "row_values": " | ".join(record["table"]["data"][cell["window_row"]]),
                "grasp_prediction": cell["grasp_prediction"],
                "grasp_label": pred["label"] if pred else "",
                "grasp_description": pred["description"] if pred else "",
                "gold_qids": "|".join(cell["gold_qids"]) or "NIL",
                "gold_label": gold["label"] if gold else "",
                "gold_description": gold["description"] if gold else "",
                "gold_classes": "; ".join(gold["classes"]) if gold else "",
                "baseline_correct": cell["baseline_correct"],
                "gold_in_mention_search": cell["gold_in_mention_search"],
                "gold_rank_in_mention_search": cell["gold_rank_in_mention_search"],
                "gold_in_any_result": cell["gold_in_any_result"],
                "same_label_candidates": cell["same_label_candidates"],
                "mention_frequency": cell["mention_frequency"],
                "mention_gold_variety": cell["mention_gold_variety"],
                "category": category,
                "subcategory": sub,
                "evidence": evidence,
                "grasp_reasoning_head": text[:700].replace("\n", " "),
            }
        )
    DOCS.mkdir(parents=True, exist_ok=True)
    sample = [r for r in rows if r["in_sample"]]
    covered = [{k: v for k, v in r.items() if k != "grasp_reasoning_head"} for r in rows if r["category"] != "correct"]
    for name, selected in (("sample_cells.csv", sample), ("covered_errors.csv", covered)):
        with (DOCS / name).open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(selected[0]))
            writer.writeheader()
            writer.writerows(selected)
    counts = {}
    for scope, selected in (("sample", [r for r in sample if r["category"] != "correct"]), ("covered", covered)):
        counts[scope] = {
            "errors": len(selected),
            "by_category": dict(Counter(r["category"] for r in selected).most_common()),
            "by_category_subcategory": {
                f"{c} / {s}": n for (c, s), n in sorted(Counter((r["category"], r["subcategory"]) for r in selected).items())
            },
            "by_outcome": dict(Counter(r["outcome"] for r in selected)),
            "by_subcategory": dict(Counter(r["subcategory"] for r in selected).most_common()),
        }
    (DOCS / "taxonomy_counts.json").write_text(json.dumps(counts, indent=2))
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
