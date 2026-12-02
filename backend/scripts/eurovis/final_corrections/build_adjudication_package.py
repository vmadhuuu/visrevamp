"""Builds the independent-adjudication package (evaluation/eurovis/final-corrections/adjudication-package/).

It changes NO frozen label and fills NO judgment. It copies the prepared packets verbatim (the first evaluation's R-6.1
referent sheet and R-6.2 refinement sheets; Revision 1's blinded held-out X/Y sheet and NIL sheet), adds two blind
relabelling sheets for the sets the implementing assistant labelled (intent fidelity, failure sources; the assistant's
labels go only to the sealed keys), marks the items one sheet already answers (Revision 1's two NIL items are R-6.1
occurrences), and writes identical blank sheets for reviewer A and reviewer B. Keys are written to keys/, which reviewers
must not open before both have finished. No gold, no model, no AI rationale is shown to reviewers.

    cd backend && .venv/bin/python -I scripts/eurovis/final_corrections/build_adjudication_package.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.kg import ReplayKG  # noqa: E402
from app.reference_planner.sources import condition_text  # noqa: E402

EVAL = HERE.parents[2].parent / "evaluation" / "eurovis"
REVISION = EVAL / "revision1"
PACKAGE = EVAL / "final-corrections" / "adjudication-package"
PROTOCOL = json.loads((REVISION / "protocol.json").read_text())
FIRST_PROTOCOL = json.loads((EVAL / "protocol.json").read_text())


def convention(case_id: str) -> str:
    inputs = PROTOCOL["case_inputs"].get(case_id) or FIRST_PROTOCOL.get("case_inputs", {}).get(case_id)
    return PROTOCOL["convention_templates"][inputs["template"]]["statement"].format(**inputs)


def source_of(case_id: str, oid: str) -> str:
    o = next(x for x in load_case(case_id).occurrences if x.id == oid)
    if o.cell is not None:
        return condition_text(o)[:600]
    return f"[{o.document_title[:160]}] …{' '.join(o.context.get('left', '').split()[-60:])} [[{o.surface}]] {' '.join(o.context.get('right', '').split()[:40])}…"


def order(prefix: str, value: str) -> str:
    return hashlib.sha256(f"{prefix}:{value}".encode()).hexdigest()[:10]


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    if PACKAGE.exists():
        shutil.rmtree(PACKAGE)
    sheets: dict[str, list[dict]] = {}
    keys: dict[str, object] = {}
    # S1: the first evaluation's referent sheet (R-6.1), verbatim, plus which other sheet's item each row also answers.
    s1 = read_csv(EVAL / "adjudication" / "packet_6_1_reddit.csv")
    r1_rows = {json.loads(line)["occurrence_id"]: json.loads(line) for line in (REVISION / "raw" / "predictions_R.jsonl").read_text().splitlines()}
    nil_items = {order("eurovis-r1-nil", oid): oid for oid, r in r1_rows.items() if r.get("action") == "set_nil"}
    by_oid = {row["occurrence_id"]: row["item"] for row in s1}
    overlaps = {nil_item: {"occurrence_id": oid, "answered_by": f"S1:{by_oid[oid]}" if oid in by_oid else None} for nil_item, oid in nil_items.items()}
    sheets["S1_referents_reddit"] = [{**row, "also_answers": "; ".join(f"S3:{k}" for k, v in overlaps.items() if v["occurrence_id"] == row["occurrence_id"])} for row in s1]
    # S2: Revision 1's blinded held-out comparison (X/Y), verbatim; its key is sealed.
    sheets["S2_r1_heldout_XY"] = read_csv(REVISION / "adjudication" / "packet_r1_heldout.csv")
    keys["KEY_S2_r1_heldout.json"] = json.loads((REVISION / "adjudication" / "KEY_r1_heldout.DO_NOT_OPEN_BEFORE_ADJUDICATING.json").read_text())
    # S3: Revision 1's NIL items; each is an S1 occurrence, so S1's referent answers it (leave blank, or judge to cross-check).
    sheets["S3_r1_nil"] = [{**row, "answered_by_S1_item": (overlaps.get(row["item"]) or {}).get("answered_by") or ""}
                           for row in read_csv(REVISION / "adjudication" / "packet_r1_nil.csv")]
    # S4: the first evaluation's R-6.2 refinement sheets (markdown, verbatim) and a rating sheet.
    PACKAGE.mkdir(parents=True)
    shutil.copy(EVAL / "adjudication" / "packet_6_2_refinements.md", PACKAGE / "S4_refinements_6_2.md")
    scenarios = json.loads((EVAL / "scenarios_6_2.json").read_text())["scenarios"]
    sheets["S4_refinements_6_2_ratings"] = [{"scenario": s["id"], "faithful": "", "supported": "", "meaningful": "", "overgeneralized": "",
                                             "additional_effects": "", "reason_written_by": "the implementing AI assistant (see README)", "notes": ""} for s in scenarios]
    # S5: blind relabelling of the intent-fidelity set (140 statements). Shuffled; the set (authentic/constructed), the
    # assistant's label and the detector's verdict are sealed.
    fidelity = json.loads((REVISION / "sets" / "intent_fidelity.json").read_text())["items"]
    s5, k5 = [], {}
    for item in fidelity:
        sid = order("eurovis-fc-fidelity", f"{item['case']}:{item['id']}:{item['set']}")
        s5.append({"item": sid, "convention": convention(item["case"]), "statement": item["statement"],
                   "verdict": "", "reviewer_words_quoted": "", "confidence": "", "notes": ""})
        k5[sid] = {"case": item["case"], "id": item["id"], "set": item["set"], "assistant_label": item["expected"], "assistant_confidence": item["confidence"]}
    sheets["S5_intent_fidelity"] = sorted(s5, key=lambda r: r["item"])
    keys["KEY_S5_intent_fidelity.json"] = k5
    # S6: blind relabelling of the failure-type set (16 challenges): the source, the factual trace the router reads
    # (status, selection, verified candidates with their Wikidata labels), the challenge as posed. No model rationale,
    # no assistant label, no router output.
    failures = json.loads((REVISION / "sets" / "failure_types.json").read_text())["items"]
    first_b = {json.loads(line)["occurrence_id"]: json.loads(line) for line in (EVAL / "raw" / "predictions_B.jsonl").read_text().splitlines()}
    s6, k6 = [], {}
    for item in failures:
        row = first_b[item["occurrence_id"]]
        ctx = row.get("contextual") or {}
        kg_file = EVAL / "recorded" / "kg" / f"{item['case']}.json"
        ids = list(ctx.get("candidates") or [])
        labels = ReplayKG.from_file(kg_file).facts(ids, []) if kg_file.is_file() and ids else {}
        candidates = "; ".join(f"{i} {(labels.get(i) or {}).get('label', '')}".strip() for i in ids) or "(none verified)"
        expected = item["expected"]
        posed = "no link (NIL)" if expected and expected["kind"] == "nil" else (f"{expected.get('title') or ''} ({expected.get('id')})" if expected else "not stated")
        sid = order("eurovis-fc-routing", item["id"])
        s6.append({"item": sid, "convention": convention(item["case"]), "source": source_of(item["case"], item["occurrence_id"]),
                   "current_link": f"{row.get('baseline_title') or ''} ({row['baseline']})",
                   "system_outcome": (f"proposed {row.get('proposal_title') or row['proposal']}" if row["outcome"] == "proposed_repair" else row["outcome"].replace("_", " ")),
                   "trace_in_context": f"applicability: {ctx.get('status', 'not run')}; selection: {ctx.get('selection', 'not run')}; selected: {ctx.get('selected') or '-'}",
                   "verified_candidates": candidates, "challenge_concern": item["concern"].replace("_", " "), "challenge_says_it_should_be": posed,
                   "true_source": "", "semantic_boundary": "", "challenge_is_valid": "", "notes": ""})
        k6[sid] = {"id": item["id"], "case": item["case"], "occurrence_id": item["occurrence_id"], "assistant_true_source": item["true_source"],
                   "assistant_semantic_boundary": item["semantic_boundary"], "known_issue": (
                       "F14: the assistant's label assumed Q55 was a verified candidate; the recorded trace shows it was not (the 12-candidate "
                       "cap may have cut it). The frozen label is kept; judge from the trace shown." if item["id"] == "F14" else "")}
    sheets["S6_failure_sources"] = sorted(s6, key=lambda r: r["item"])
    keys["KEY_S6_failure_sources.json"] = k6
    keys["overlaps.json"] = {"S3_answered_by_S1": overlaps,
                             "note": "Revision 1's NIL items are occurrences of the first evaluation's R-6.1 sheet. NIL is correct under the "
                                     "convention iff S1 says referent_is_none (cannot_tell -> cannot_tell). Denominators are kept per sheet."}
    for reviewer in ("reviewer_A", "reviewer_B"):
        for name, rows in sheets.items():
            write_csv(PACKAGE / reviewer / f"{name}.csv", rows)
        shutil.copy(PACKAGE / "S4_refinements_6_2.md", PACKAGE / reviewer / "S4_refinements_6_2.md")
    (PACKAGE / "S4_refinements_6_2.md").unlink()
    (PACKAGE / "keys").mkdir()
    for name, value in keys.items():
        (PACKAGE / "keys" / name).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")
    print({name: len(rows) for name, rows in sheets.items()}, "overlaps:", {k: v["answered_by"] for k, v in overlaps.items()})


if __name__ == "__main__":
    main()
