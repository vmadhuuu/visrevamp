"""Revision 1 scoring: the ONLY revision-1 step that reads gold, after all inference, replay and set freezing.

Conditions: O (original code) and R (revised code) on the development cases (the first evaluation's held-out cases;
O = its B run 1) and on the new held-out cases; A_named on nouns. The per-condition scores use the first evaluation's
definitions unchanged (scripts/eurovis/score.py: agreement with the benchmark's majority reference, corrected / broken,
grounding). Added: candidate recall (the reference entity among the verified candidates, where P2a found the convention
applies), actions and abstention sources (R), recovery, NIL proposals. Benchmark agreement is not convention-relative
correctness; that is left to the independent adjudication packets.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/score_r1.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import dump  # noqa: E402
from score import (  # noqa: E402  (imports gold: post hoc only)
    error_examples,
    read_jsonl,
    references,
    score_rows,
    wilson,
)

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
FIRST = REVISION.parent
PROTOCOL = json.loads((REVISION / "protocol.json").read_text())
FIRST_CASES = json.loads((FIRST / "protocol.json").read_text())["splits"]["held_out_contextual"]["cases"]
HELD_OUT = PROTOCOL["splits"]["held_out_revision1"]["cases"]


def family(case_id: str) -> str:
    return PROTOCOL["case_inputs"][case_id]["template"]


def split(case_id: str) -> str:
    return "held_out" if case_id in HELD_OUT else "development"


def load() -> dict[str, list[dict]]:
    o = [r for r in read_jsonl(FIRST / "raw" / "predictions_B.jsonl") if r["case"] in FIRST_CASES]
    for r in o:
        r["condition"] = "O"
    o += read_jsonl(REVISION / "raw" / "predictions_O.jsonl")
    named = [r for r in read_jsonl(FIRST / "raw" / "predictions_A_named.jsonl") if r["case"] in FIRST_CASES]
    named_heldout = REVISION / "raw" / "predictions_A_named_heldout.jsonl"
    named += read_jsonl(named_heldout) if named_heldout.is_file() else []
    return {"O": o, "R": read_jsonl(REVISION / "raw" / "predictions_R.jsonl"), "A_named": named}


def candidate_recall(rows: list[dict], refs: dict[str, dict]) -> dict:
    applies = [r for r in rows if (r.get("contextual") or {}).get("status") == "applies"]
    scored = [r for r in applies if (refs.get(r["occurrence_id"], {}).get("reference") or "").startswith("entity:")]
    found = [r for r in scored if refs[r["occurrence_id"]]["reference"][7:] in (r["contextual"].get("candidates") or [])]
    selected = [r for r in found if r["contextual"].get("selection") == "selected"]
    selected_right = [r for r in selected if r["contextual"].get("selected") == refs[r["occurrence_id"]]["reference"][7:]]
    return {"applies_with_entity_reference": len(scored), "reference_in_candidates": {"k": len(found), "n": len(scored), "ci95": wilson(len(found), len(scored))},
            "selected_reference_when_present": {"k": len(selected_right), "n": len(found), "ci95": wilson(len(selected_right), len(found))}}


def main() -> None:
    conditions = load()
    case_ids = sorted({r["case"] for rows in conditions.values() for r in rows})
    refs = references(case_ids)
    dump(REVISION / "raw" / "references.jsonl.json", {"note": "written by score_r1.py after inference", "references": refs})
    report: dict = {"definitions": "scripts/eurovis/score.py (first evaluation), unchanged; agreement with the benchmark majority reference is not convention-relative correctness",
                    "by_split_family": {}, "candidate_recall": {}, "actions_R": {}, "abstention_R": {}, "recovery_R": {}, "nil_R": [], "disagreements": {}}
    for sp in ("development", "held_out"):
        for fam in ("noun", "pronoun", "table"):
            key = f"{sp}/{fam}"
            for cond, rows in conditions.items():
                subset = [r for r in rows if split(r["case"]) == sp and family(r["case"]) == fam]
                if subset:
                    report["by_split_family"].setdefault(key, {})[cond] = score_rows(subset, refs)
            for cond in ("O", "R"):
                subset = [r for r in conditions[cond] if split(r["case"]) == sp and family(r["case"]) == fam]
                if subset:
                    report["candidate_recall"].setdefault(key, {})[cond] = candidate_recall(subset, refs)
            r_rows = [r for r in conditions["R"] if split(r["case"]) == sp and family(r["case"]) == fam]
            if r_rows:
                report["actions_R"][key] = dict(Counter(r.get("action") for r in r_rows))
                report["abstention_R"][key] = dict(Counter(r.get("abstention") for r in r_rows if r.get("abstention")))
        # matched candidate recall: occurrences where BOTH conditions found the convention applies
        o_by = {r["occurrence_id"]: r for r in conditions["O"] if split(r["case"]) == sp}
        both = [r for r in conditions["R"] if split(r["case"]) == sp and (r.get("contextual") or {}).get("status") == "applies"
                and (o_by.get(r["occurrence_id"], {}).get("contextual") or {}).get("status") == "applies"]
        report["candidate_recall"][f"{sp}/matched_both_apply"] = {"O": candidate_recall([o_by[r["occurrence_id"]] for r in both], refs), "R": candidate_recall(both, refs)}
    recovered = [r for r in conditions["R"] if (r.get("contextual") or {}).get("recovery")]
    report["recovery_R"] = {
        "runs": len(recovered),
        "re_selected": sum(bool(r["contextual"].get("recovered")) for r in recovered),
        "by_split": dict(Counter(split(r["case"]) for r in recovered)),
        "recovered_vs_reference": dict(Counter(
            ("no reference" if not (refs.get(r["occurrence_id"], {}).get("reference") or "").startswith("entity:")
             else "agrees" if r["contextual"].get("selected") == refs[r["occurrence_id"]]["reference"][7:] else "differs")
            for r in recovered if r["contextual"].get("recovered"))),
        "items": [{"case": r["case"], "occurrence_id": r["occurrence_id"], "missing_name": r["contextual"].get("missing_name"),
                   "steps": r["contextual"].get("recovery"), "selected": r["contextual"].get("selected"), "outcome": r["outcome"]} for r in recovered]}
    report["nil_R"] = [{"case": r["case"], "occurrence_id": r["occurrence_id"], "baseline": r["baseline"], "meaning": (r.get("contextual") or {}).get("meaning"),
                        "reference": refs.get(r["occurrence_id"], {}).get("reference")} for r in conditions["R"] if r.get("action") == "set_nil"]
    for cond in ("O", "R"):
        report["disagreements"][cond] = error_examples([r for r in conditions[cond] if r["outcome"] == "proposed_repair"], refs, limit=0)
    dump(REVISION / "summary" / "scores.json", report)
    print(json.dumps({k: {c: {m: v[m] for m in ("n", "proposed", "proposal_matches_reference", "erroneous_corrected", "previously_correct_broken")}
                         for c, v in d.items()} for k, d in report["by_split_family"].items()}, indent=1))
    print(json.dumps(report["candidate_recall"], indent=1))
    print(json.dumps({k: report[k] for k in ("actions_R", "abstention_R")}, indent=1))
    print(json.dumps({k: v for k, v in report["recovery_R"].items() if k != "items"}, indent=1), "NIL:", len(report["nil_R"]))


if __name__ == "__main__":
    main()
