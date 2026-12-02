"""Revision 1: OFFLINE replay of a condition from its recordings (no network, no model, no gold).

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/replay_r1.py R
    cd backend && .venv/bin/python -I scripts/eurovis/revision1/replay_r1.py O      # original code (overlay)

Per case: the frozen reading, the pinned Wikidata snapshot and the recorded P2 answers give the plan per occurrence;
computed twice, which must be byte-identical. Writes revision1/raw/predictions_<COND>.jsonl (with each assessment's
action, abstention source and recovery steps where the code version has them) and, for O on the new noun cases, the
A_named baseline (raw/predictions_A_named_heldout.jsonl). On development cases O is the first evaluation's B run 1
(evaluation/eurovis/raw/predictions_B.jsonl), already replayed byte for byte (summary/original_replay_check.json).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONDITION = sys.argv[1] if len(sys.argv) > 1 else ""
if CONDITION not in ("O", "R"):
    raise SystemExit("usage: replay_r1.py O|R")
sys.path.insert(0, str(HERE))
if CONDITION == "O":
    from original_overlay import install

    install()
sys.path.insert(0, str(HERE.parent))
from common import dump, occurrence_rows  # noqa: E402

from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import ReplayProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import ReplayKG  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
PROTOCOL = json.loads((REVISION / "protocol.json").read_text())
RECORDED = REVISION / "recorded" / CONDITION


def rows_of(case_id: str) -> tuple[list[dict], float]:
    stored = json.loads((RECORDED / "readings" / f"{case_id}.json").read_text())
    body = InterpretationBody.model_validate(stored["interpretation"])
    case = load_case(case_id)
    kg_path = RECORDED / "kg" / f"{case_id}.json"
    facts = json.loads(kg_path.read_text()).get("facts", {})
    contextual._CACHE.clear()
    kg = ReplayKG.from_file(kg_path)
    t = time.perf_counter()
    results, run = contextual_stage(case_id, stored["convention"], body, kg, ReplayProvider(RECORDED / "contextual" / f"{case_id}.json"), "", requested=True)
    result = evaluate(case, "eurovis-r1", convention_text(stored["convention"]), body, kg, [], contextual=results, contextual_run=run)
    seconds = time.perf_counter() - t
    rows = occurrence_rows(case, result, CONDITION, facts)
    for row, a in zip(rows, result.assessments, strict=True):
        cx = a.contextual
        row.update({"split": "held_out" if case_id in PROTOCOL["splits"]["held_out_revision1"]["cases"] else "development",
                    "action": getattr(a, "action", None), "abstention": getattr(a, "abstention", None),
                    "stage_status": run.status, "stage_unanswered": run.unanswered, "stage_kg_gaps": len(run.kg_gaps) + len(result.kg_gaps)})
        if cx is not None and row.get("contextual") is not None:
            row["contextual"].update({"recovery": getattr(cx, "recovery", None), "recovered": getattr(cx, "recovered", None),
                                      "missing_name": getattr(cx, "missing_name", None), "missing_name_grounding": getattr(cx, "missing_name_grounding", None)})
    return rows, seconds


def named_rows(case_id: str) -> list[dict]:
    """A_named on a new noun case: the O reading's scope, the convention's own named general concept (no model)."""
    inputs = PROTOCOL["case_inputs"][case_id]
    stored = json.loads((RECORDED / "readings" / f"{case_id}.json").read_text())
    raw = dict(stored["interpretation"])
    clause = f"the general concept {inputs['concept_label']} (Wikidata {inputs['concept_qid']})"
    assert clause in stored["convention"]["statement"], clause
    raw["target"] = {"description": inputs["concept_label"], "entity": {"id": inputs["concept_qid"], "label": inputs["concept_label"]},
                     "instance_of": [], "constraints": [], "clause": clause}
    raw["semantic_requirements"] = []
    raw["summary"] = f"Deterministic named-target baseline: every in-scope '{inputs['surface']}' links to {clause}."
    body = InterpretationBody.model_validate(raw)
    kg_path = RECORDED / "kg" / f"{case_id}.json"
    result = evaluate(load_case(case_id), "eurovis-r1", convention_text(stored["convention"]), body, ReplayKG.from_file(kg_path), [])
    rows = occurrence_rows(load_case(case_id), result, "A_named", json.loads(kg_path.read_text()).get("facts", {}))
    for row in rows:
        row["split"], row["kg_gaps"] = "held_out", len(result.kg_gaps)
    return rows


def digest(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def main() -> None:
    first = json.loads((REVISION.parent / "protocol.json").read_text())["splits"]["held_out_contextual"]["cases"]
    held_out = PROTOCOL["splits"]["held_out_revision1"]["cases"]
    cases = held_out if CONDITION == "O" else first + held_out
    out, checks, named = [], {}, []
    for case_id in cases:
        if not (RECORDED / "readings" / f"{case_id}.json").is_file():
            checks[case_id] = {"missing": "no recorded reading"}
            continue
        a, seconds = rows_of(case_id)
        b, _ = rows_of(case_id)
        checks[case_id] = {"rows": len(a), "identical_on_second_replay": digest(a) == digest(b), "sha256": digest(a)[:16], "replay_seconds": round(seconds, 4)}
        out += a
        if CONDITION == "O" and PROTOCOL["case_inputs"][case_id]["template"] == "noun":
            named += named_rows(case_id)
    raw = REVISION / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    (raw / f"predictions_{CONDITION}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, default=str) + "\n" for r in out), encoding="utf-8")
    if named:
        (raw / "predictions_A_named_heldout.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, default=str) + "\n" for r in named), encoding="utf-8")
    dump(REVISION / "summary" / f"replay_{CONDITION}.json", checks)
    bad = [c for c, v in checks.items() if not v.get("identical_on_second_replay")]
    print({"condition": CONDITION, "cases": len(checks), "rows": len(out), "not_identical_or_missing": bad})
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
