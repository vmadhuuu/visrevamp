"""Final study: verify the blank reference sheets and build one ZIP per independent reviewer.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/package_reviewers.py

Read-only on references/ (sheets, keys, README are never written). Verifies that:
  1. reviewer_A/ and reviewer_B/ hold the same blank sheets: R1 = every final-study text occurrence (136),
     R2 = the stratified table sample (91), item sets equal to keys/, every judgment column empty;
  2. every row reproduces exactly from the source (Reddit bundle / table fixture) and the frozen convention, with
     exactly one [[mention]] (and, for tables, exactly one row marked "→"); table header width = row width;
  3. every noun convention names its general concept's Q-number, and that Q-number's recorded Wikidata label is the
     concept label; no other Q-number appears anywhere in a sheet;
  4. nothing a system or benchmark produced is in a sheet: no system/benchmark names or strata, no Q-number of any
     baseline, prediction or benchmark label outside the convention's own concept;
  5. each ZIP holds only INSTRUCTIONS.md and that reviewer's two blank CSVs (byte-identical to references/), and no
     keys, sample design, predictions, gold or the other reviewer's folder.
Writes evaluation/eurovis/final-study/distribution/{Convera_review_Reviewer_A.zip, ..._B.zip, PACKAGE_CHECK.json}.
No gold module is imported; benchmark labels are read from raw/ only to prove they are absent from the sheets.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import (  # noqa: E402
    BACKEND,
    PROTOCOL,
    RAW,
    RECORDINGS,
    STUDY,
    read_jsonl,
    template_of,
)

from app.reference_planner.cases import load_case  # noqa: E402

REFS = STUDY / "references"
DIST = STUDY / "distribution"
TEMPLATE = DIST / "REVIEWER_INSTRUCTIONS.template.md"
SHEETS = {"R1": ("R1_text_referents.csv", 136, ["referent_qid", "referent_is_none", "undecidable", "confidence", "reason"]),
          "R2": ("R2_table_referents.csv", 91, ["referent_qid", "not_established", "undecidable", "confidence", "reason"])}
CONTEXT = {"R1": ["convention", "subreddit", "thread_title", "comment_with_mention"], "R2": ["convention", "caption", "header", "rows_with_cell"]}
QID = re.compile(r"\bQ[1-9][0-9]*\b")
MARK = re.compile(r"\[\[(.+?)\]\]", re.S)
FORBIDDEN = re.compile(r"\b(GRASP|ReFinED|Convera|VisRevamp|B0|B1|B2|T1_change|T2_withhold|T3_keep\w*|set_entity|set_nil|withhold|outside_scope|"
                       r"mammotab|reddit:comment|occurrence_id|stratum|predict\w*|gold)\b", re.I)
FIXED_TIME = (2026, 11, 21, 0, 0, 0)
# Hits of the term scan, inspected by hand on 2026-11-23: all are the source's own words, not system or benchmark output.
INSPECTED_ITEMS = {"R1": {"T050", "T052", "T115", "T119"},
                   "R2": {"C018", "C021", "C022", "C023", "C024", "C025", "C026", "C030", "C031", "C033", "C034", "C035", "C037", "C039", "C040", "C043"}}
INSPECTED = {"R1": "source text: 'collective narcissism predicted ...' (T050, T052); 'win Gold in the Women's Halfpipe' (T115, T119, the she convention)",
             "R2": "source text: Paralympic classification codes such as 'Men's tandem sprint B1-3' in the Event column of the cycling tables"}


def rows_of(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def expected_text_rows(keys: dict, statements: dict) -> dict:
    bundle = json.loads((BACKEND / "data" / "external" / "reddit_el" / "bundle.json").read_text())
    documents, mentions = {d["id"]: d for d in bundle["documents"]}, {m["id"]: m for m in bundle["mentions"]}
    occurrences = {}
    for case_id in {k["case"] for k in keys.values()}:
        occurrences |= {o.id: o for o in load_case(case_id).occurrences}
    out = {}
    for item, key in keys.items():
        o = occurrences[key["occurrence_id"]]
        m, d = mentions[o.id], documents[o.document_id]
        text = d["text"]
        marked = text[:m["start"]] + "[[" + text[m["start"]:m["end"]] + "]]" + text[m["end"]:]
        out[item] = ({"convention": statements[key["case"]], "subreddit": o.features.get("subreddit", ""), "thread_title": d["title"],
                      "comment_with_mention": " ".join(marked.split())}, text[m["start"]:m["end"]])
    return out


def expected_table_rows(keys: dict, statements: dict) -> dict:
    occurrences = {}
    for case_id in {k["case"] for k in keys.values()}:
        occurrences |= {o.id: o for o in load_case(case_id).occurrences}
    out = {}
    for item, key in keys.items():
        cell = occurrences[key["occurrence_id"]].cell
        assert all(len(r) == len(cell.headers) for r in cell.rows), item
        lines = [("→ " if i == cell.target_row_offset else "  ") + " | ".join(f"[[{v}]]" if (i == cell.target_row_offset and j == cell.column_index) else v
                                                                          for j, v in enumerate(values)) for i, values in enumerate(cell.rows)]
        out[item] = ({"convention": statements[key["case"]], "caption": cell.caption or "", "header": " | ".join(cell.headers),
                      "rows_with_cell": "\n".join(lines)}, cell.rows[cell.target_row_offset][cell.column_index])
    return out


def recorded_label(case_id: str, qid: str) -> str | None:
    kg = json.loads((RECORDINGS / "kg" / f"{case_id}.json").read_text())
    for hits in kg.get("searches", {}).values():
        for hit in hits:
            if hit.get("id") == qid:
                return hit.get("label")
    fact = kg.get("facts", {}).get(qid) or {}
    return fact.get("label")


def label_ids(record: dict) -> set[str]:
    """Every Q-number in a prediction / reference record (whatever its shape)."""
    return set(QID.findall(json.dumps(record)))


def verify() -> dict:
    conventions = json.loads((STUDY / "conventions.json").read_text())["cases"]
    statements = {c: v["convention"]["statement"] for c, v in conventions.items()}
    nouns = PROTOCOL["population"]["case_inputs_noun_concepts"]
    report: dict = {"sheets": {}, "conventions": {}, "leakage": {}}
    produced: dict[str, set[str]] = {}
    for name in ("predictions_B0.jsonl", "predictions_B1.jsonl", "predictions_B2.jsonl"):
        for r in read_jsonl(RAW / name):
            produced.setdefault(r["occurrence_id"], set()).update(label_ids(r))
    for occ, ref in json.loads((RAW / "benchmark_references.json").read_text())["references"].items():
        produced.setdefault(occ, set()).update(label_ids(ref))

    for sheet, (filename, count, answer_columns) in SHEETS.items():
        keys = json.loads((REFS / "keys" / f"{sheet}_items.json").read_text())
        a_bytes, b_bytes = (REFS / "reviewer_A" / filename).read_bytes(), (REFS / "reviewer_B" / filename).read_bytes()
        assert a_bytes == b_bytes, f"{sheet}: reviewer_A and reviewer_B sheets differ"
        rows = rows_of(REFS / "reviewer_A" / filename)
        assert list(rows[0]) == ["item", *CONTEXT[sheet], *answer_columns], list(rows[0])
        items = [r["item"] for r in rows]
        assert len(items) == len(set(items)) == count == len(keys) and set(items) == set(keys), sheet
        filled = [r["item"] for r in rows if any((r[c] or "").strip() for c in answer_columns)]
        assert not filled, f"{sheet}: judgments present in {filled[:5]}"
        expected = (expected_text_rows if sheet == "R1" else expected_table_rows)(keys, statements)
        mismatches, marks, concept_ok, stray_qids, forbidden, produced_hits = [], [], [], [], [], []
        for r in rows:
            want, surface = expected[r["item"]]
            if any(r[c] != want[c] for c in want):
                mismatches.append(r["item"])
            body = r["comment_with_mention"] if sheet == "R1" else r["rows_with_cell"]
            found = MARK.findall(body)
            arrows = sum(line.startswith("→ ") for line in body.split("\n")) if sheet == "R2" else 1
            if found != [surface] or arrows != 1:
                marks.append(r["item"])
            case = keys[r["item"]]["case"]
            allowed = {nouns[case.removeprefix("reddit-el-")][0]} if template_of(case) == "noun" else set()
            seen = set().union(*(QID.findall(r[c]) for c in CONTEXT[sheet]))
            if seen - allowed:
                stray_qids.append((r["item"], sorted(seen - allowed)))
            if allowed and not allowed <= set(QID.findall(r["convention"])):
                concept_ok.append(r["item"])
            context = " ".join(r[c] for c in CONTEXT[sheet] if c != "convention")
            for hit in FORBIDDEN.findall(context):
                if not (hit.lower() == "gold" and case == "reddit-el-gold"):
                    forbidden.append((r["item"], hit))
            leaked = (produced.get(keys[r["item"]]["occurrence_id"], set()) - allowed) & set(QID.findall(" ".join(r.values())))
            if leaked:
                produced_hits.append((r["item"], sorted(leaked)))
        assert not mismatches, f"{sheet}: rows differ from source {mismatches[:5]}"
        assert not marks, f"{sheet}: mention marker problems {marks[:5]}"
        assert not stray_qids and not produced_hits and not concept_ok, (stray_qids[:5], produced_hits[:5], concept_ok[:5])
        by_case: dict[str, list[str]] = {}
        for item in items:
            by_case.setdefault(keys[item]["case"], []).append(keys[item].get("stratum", ""))
        report["sheets"][sheet] = {"file": filename, "items": count, "conventions": len(by_case), "reviewer_A_equals_reviewer_B": True,
                                   "sha256": sha(a_bytes), "judgment_cells_filled": 0, "rows_reproduced_from_source": count,
                                   "exactly_one_marked_mention": count, "qids_outside_convention_concept": 0, "system_or_benchmark_qids_in_sheet": 0,
                                   "forbidden_terms_in_context": forbidden,
                                   "forbidden_terms_note": INSPECTED[sheet] if {i for i, _ in forbidden} <= INSPECTED_ITEMS[sheet] else "NEW HITS: inspect before sending",
                                   "order": "grouped by convention; seeded random order inside each convention",
                                   **({"conventions_whose_items_appear_sorted_by_stratum": sum(1 for s in by_case.values() if len(set(s)) > 1 and s == sorted(s))}
                                      if sheet == "R2" else {})}
        for case in sorted(by_case):
            entry = {"template": template_of(case), "items": len(by_case[case])}
            if template_of(case) == "noun":
                qid, label = nouns[case.removeprefix("reddit-el-")]
                entry |= {"concept_qid": qid, "concept_label": label, "recorded_wikidata_label": recorded_label(case, qid)}
                assert (entry["recorded_wikidata_label"] or "").lower() == label.lower(), entry
            report["conventions"][case] = entry
    return report


def build_zip(reviewer: str) -> tuple[Path, dict]:
    instructions = TEMPLATE.read_text(encoding="utf-8").replace("{reviewer}", reviewer)
    assert "{" + "reviewer}" not in instructions
    folder = f"Reviewer_{reviewer}"
    members = {f"{folder}/INSTRUCTIONS.md": instructions.encode("utf-8")}
    for filename, _, _ in SHEETS.values():
        members[f"{folder}/{filename}"] = (REFS / f"reviewer_{reviewer}" / filename).read_bytes()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    target = DIST / f"Convera_review_Reviewer_{reviewer}.zip"
    target.write_bytes(buffer.getvalue())
    return target, {"zip": str(target.relative_to(STUDY)), "sha256": sha(buffer.getvalue()), "members": {n: sha(d) for n, d in members.items()}}


def check_zip(path: Path, reviewer: str) -> dict:
    other = "B" if reviewer == "A" else "A"
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        assert names == [f"Reviewer_{reviewer}/INSTRUCTIONS.md", f"Reviewer_{reviewer}/R1_text_referents.csv", f"Reviewer_{reviewer}/R2_table_referents.csv"], names
        for filename, _, _ in SHEETS.values():
            assert archive.read(f"Reviewer_{reviewer}/{filename}") == (REFS / f"reviewer_{reviewer}" / filename).read_bytes()
        text = archive.read(f"Reviewer_{reviewer}/INSTRUCTIONS.md").decode("utf-8")
    assert f"Reviewer {other}" not in text and "keys/" not in text and "sample_design" not in text and "resolved/" not in text
    banned = ("keys", "sample_design", "predictions", "benchmark_references", "gold", "resolved", "resolution", f"reviewer_{other}", "__MACOSX", ".DS_Store")
    assert not any(b.lower() in n.lower() for n in names for b in banned), names
    return {"members": names, "only_own_blank_sheets_and_instructions": True}


def main() -> None:
    report = verify()
    DIST.mkdir(parents=True, exist_ok=True)
    report["packages"] = {}
    for reviewer in ("A", "B"):
        path, info = build_zip(reviewer)
        report["packages"][reviewer] = info | check_zip(path, reviewer)
    report["inputs_unchanged"] = {str(p.relative_to(STUDY)): sha(p.read_bytes()) for p in sorted(REFS.rglob("*")) if p.is_file()}
    assert "app.evaluation.reference_gold" not in sys.modules
    (DIST / "PACKAGE_CHECK.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("items", "sha256", "zip", "forbidden_terms_in_context", "conventions_whose_items_appear_sorted_by_stratum")}
                      for k, v in {**report["sheets"], **report["packages"]}.items()}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
