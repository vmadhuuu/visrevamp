"""Final study: the blinded reference sheets for two independent human reviewers (protocol.json `references`).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/build_reference_sheets.py

R1 (text): EVERY final-study Reddit occurrence. R2 (tables): the stratified sample of cells, drawn by a fixed seed from
B2's actions only (T1 every proposed change, capped at 60; T2 withhold, 20; T3 keep/outside_scope, 20). Reviewers see
the convention and the source (full comment and thread title; the table's caption, header and rows) and NOTHING the
systems or the benchmark produced: no current link, no proposal, no gold. Items are numbered per sheet in a seeded
random order inside each convention; the item -> occurrence key goes to references/keys/ (not for reviewers).
No gold is read. Writes references/reviewer_A/, reviewer_B/ (identical blank copies), keys/ and sample design.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from common import dump  # noqa: E402
from fs_common import BACKEND, RAW, STUDY, cases, modality, read_jsonl  # noqa: E402

from app.reference_planner.cases import load_case  # noqa: E402

SEED = 20261121
OUT = STUDY / "references"
CONVENTIONS = json.loads((STUDY / "conventions.json").read_text())["cases"]
R1_COLUMNS = ["item", "convention", "subreddit", "thread_title", "comment_with_mention", "referent_qid", "referent_is_none", "undecidable", "confidence", "reason"]
R2_COLUMNS = ["item", "convention", "caption", "header", "rows_with_cell", "referent_qid", "not_established", "undecidable", "confidence", "reason"]


def statement(case_id: str) -> str:
    return CONVENTIONS[case_id]["convention"]["statement"]


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c, "") for c in columns})


def text_items() -> tuple[list[dict], dict]:
    bundle = json.loads((BACKEND / "data" / "external" / "reddit_el" / "bundle.json").read_text())
    documents = {d["id"]: d for d in bundle["documents"]}
    mentions = {m["id"]: m for m in bundle["mentions"]}
    rng = random.Random(SEED)
    rows, key = [], {}
    for case_id in sorted(c for c in cases() if modality(c) == "text"):
        occurrences = list(load_case(case_id).occurrences)
        rng.shuffle(occurrences)
        for o in occurrences:
            m, d = mentions[o.id], documents[o.document_id]
            text = d["text"]
            marked = text[:m["start"]] + "[[" + text[m["start"]:m["end"]] + "]]" + text[m["end"]:]
            item = f"T{len(rows) + 1:03d}"
            key[item] = {"case": case_id, "occurrence_id": o.id}
            rows.append({"item": item, "convention": statement(case_id), "subreddit": o.features.get("subreddit", ""), "thread_title": d["title"],
                         "comment_with_mention": " ".join(marked.split())})
    return rows, key


def table_sample() -> tuple[list[dict], dict, dict]:
    b2 = [r for r in read_jsonl(RAW / "predictions_B2.jsonl") if r["modality"] == "table"]
    strata = {"T1_change": [r for r in b2 if r["action"] in ("set_entity", "set_nil")], "T2_withhold": [r for r in b2 if r["action"] == "withhold"],
              "T3_keep_or_outside_scope": [r for r in b2 if r["action"] in ("keep", "outside_scope")]}
    assert sum(map(len, strata.values())) == len(b2), Counter(r["action"] for r in b2)
    caps = {"T1_change": 60, "T2_withhold": 20, "T3_keep_or_outside_scope": 20}
    rng = random.Random(SEED)
    chosen, design = [], {}
    for name, members in strata.items():
        members = sorted(members, key=lambda r: r["occurrence_id"])
        picked = members if len(members) <= caps[name] else rng.sample(members, caps[name])
        design[name] = {"population": len(members), "sampled": len(picked), "inclusion_probability": (len(picked) / len(members)) if members else None}
        chosen += [(name, r) for r in picked]
    occurrences = {o.id: (case_id, o) for case_id in cases() if modality(case_id) == "table" for o in load_case(case_id).occurrences}
    rng.shuffle(chosen)
    chosen.sort(key=lambda pair: occurrences[pair[1]["occurrence_id"]][0])  # grouped by convention, random inside
    rows, key = [], {}
    for name, r in chosen:
        case_id, o = occurrences[r["occurrence_id"]]
        cell = o.cell
        offset = cell.target_row_offset
        lines = []
        for i, values in enumerate(cell.rows):
            shown = [f"[[{v}]]" if (i == offset and j == cell.column_index) else v for j, v in enumerate(values)]
            lines.append(("→ " if i == offset else "  ") + " | ".join(shown))
        item = f"C{len(rows) + 1:03d}"
        key[item] = {"case": case_id, "occurrence_id": o.id, "stratum": name}
        rows.append({"item": item, "convention": statement(case_id), "caption": cell.caption or "", "header": " | ".join(cell.headers),
                     "rows_with_cell": "\n".join(lines)})
    return rows, key, design


def main() -> None:
    r1, key1 = text_items()
    r2, key2, design = table_sample()
    for reviewer in ("reviewer_A", "reviewer_B"):
        write_csv(OUT / reviewer / "R1_text_referents.csv", R1_COLUMNS, r1)
        write_csv(OUT / reviewer / "R2_table_referents.csv", R2_COLUMNS, r2)
    dump(OUT / "keys" / "R1_items.json", key1)
    dump(OUT / "keys" / "R2_items.json", key2)
    dump(OUT / "sample_design.json", {"seed": SEED, "text": {"rule": "all final-study text occurrences", "items": len(r1),
                                                             "by_convention": dict(Counter(v["case"] for v in key1.values()))},
                                      "table": {"rule": "stratified by B2 action (protocol.json references.sample.table)", "strata": design, "items": len(r2),
                                                "by_convention": dict(Counter(v["case"] for v in key2.values()))}})
    print({"R1_text_items": len(r1), "R2_table_items": len(r2), "strata": design})
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
