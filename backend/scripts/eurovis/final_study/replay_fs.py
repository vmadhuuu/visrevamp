"""Final study: OFFLINE replay of B2 and the deterministic B1 baseline (no network, no model, no gold).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/replay_fs.py

B2: the frozen reading, the recorded Wikidata snapshot and the recorded P2 answers give each occurrence's plan; computed
twice, which must be byte-identical. B1 (noun conventions only): B2's frozen reading's scope with the convention's own
named general concept as a fixed target, compiled deterministically (no P2). B0 is each occurrence's baseline label.
Writes raw/predictions_{B0,B1,B2}.jsonl (with the resulting annotation of each condition) and summary/replay.json.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from common import dump, occurrence_rows  # noqa: E402
from fs_common import (  # noqa: E402
    RAW,
    RECORDINGS,
    STUDY,
    SUMMARY,
    cases,
    modality,
    template_of,
    write_jsonl,
)

from app.reference_planner import contextual  # noqa: E402
from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.contextual import ReplayProvider  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import contextual_stage, convention_text  # noqa: E402
from app.reference_planner.kg import ReplayKG  # noqa: E402

CONVENTIONS = json.loads((STUDY / "conventions.json").read_text())["cases"]


def resulting(action: str | None, proposal: str | None, baseline: str | None) -> str | None:
    """The annotation an occurrence carries after the plan is applied (protocol conditions_6_1)."""
    if action == "set_entity":
        return proposal
    if action == "set_nil":
        return "nil:"
    return baseline


def b2_rows(case_id: str) -> tuple[list[dict], float]:
    stored = json.loads((RECORDINGS / "readings" / f"{case_id}.json").read_text())
    body = InterpretationBody.model_validate(stored["interpretation"])
    case = load_case(case_id)
    kg_path = RECORDINGS / "kg" / f"{case_id}.json"
    facts = json.loads(kg_path.read_text()).get("facts", {})
    contextual._CACHE.clear()
    t = time.perf_counter()
    results, run = contextual_stage(case_id, stored["convention"], body, ReplayKG.from_file(kg_path), ReplayProvider(RECORDINGS / "contextual" / f"{case_id}.json"), "", requested=True)
    result = evaluate(case, "eurovis-final", convention_text(stored["convention"]), body, ReplayKG.from_file(kg_path), [], contextual=results, contextual_run=run)
    seconds = time.perf_counter() - t
    rows = occurrence_rows(case, result, "B2", facts)
    for row, a in zip(rows, result.assessments, strict=True):
        cx = a.contextual
        nil = a.action == "set_nil"
        row.update({"modality": modality(case_id), "template": template_of(case_id), "action": a.action, "abstention": a.abstention or None,
                    "proposal": "nil:" if nil else row["proposal"],
                    "stage_status": run.status, "stage_unanswered": run.unanswered, "stage_kg_gaps": len(run.kg_gaps) + len(result.kg_gaps)})
        row["resulting"] = resulting(a.action, row["proposal"], row["baseline"])
        if cx is not None and row.get("contextual") is not None:
            row["contextual"].update({"recovery": cx.recovery, "recovered": cx.recovered, "missing_name": cx.missing_name,
                                      "non_referential": cx.status == "non_referential"})
    return rows, seconds


def b1_rows(case_id: str) -> list[dict]:
    inputs = CONVENTIONS[case_id]["inputs"]
    stored = json.loads((RECORDINGS / "readings" / f"{case_id}.json").read_text())
    raw = dict(stored["interpretation"])
    clause = f"the general concept {inputs['concept_label']} (Wikidata {inputs['concept_qid']})"
    assert clause in stored["convention"]["statement"], clause
    raw["target"] = {"description": inputs["concept_label"], "entity": {"id": inputs["concept_qid"], "label": inputs["concept_label"]},
                     "instance_of": [], "constraints": [], "clause": clause}
    raw["semantic_requirements"] = []
    raw["summary"] = f"Deterministic fixed-target baseline: every in-scope '{inputs['surface']}' links to {clause}."
    body = InterpretationBody.model_validate(raw)
    kg_path = RECORDINGS / "kg" / f"{case_id}.json"
    case = load_case(case_id)
    result = evaluate(case, "eurovis-final", convention_text(stored["convention"]), body, ReplayKG.from_file(kg_path), [])
    rows = occurrence_rows(case, result, "B1", json.loads(kg_path.read_text()).get("facts", {}))
    for row, a in zip(rows, result.assessments, strict=True):
        row.update({"modality": "text", "template": "noun", "action": a.action, "kg_gaps": len(result.kg_gaps)})
        row["resulting"] = resulting(a.action, row["proposal"], row["baseline"])
    return rows


def digest(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def main() -> None:
    b0, b1, b2, checks = [], [], [], {}
    for case_id in cases():
        if not (RECORDINGS / "readings" / f"{case_id}.json").is_file():
            checks[case_id] = {"missing": "no recorded reading"}
            continue
        first, seconds = b2_rows(case_id)
        second, _ = b2_rows(case_id)
        checks[case_id] = {"rows": len(first), "identical_on_second_replay": digest(first) == digest(second), "sha256_16": digest(first)[:16], "replay_seconds": round(seconds, 4)}
        b2 += first
        b0 += [{"case": r["case"], "occurrence_id": r["occurrence_id"], "condition": "B0", "modality": r["modality"], "template": r["template"],
                "surface": r["surface"], "baseline": r["baseline"], "baseline_title": r["baseline_title"], "resulting": r["baseline"]} for r in first]
        if template_of(case_id) == "noun":
            b1 += b1_rows(case_id)
    write_jsonl(RAW / "predictions_B0.jsonl", b0)
    write_jsonl(RAW / "predictions_B1.jsonl", b1)
    write_jsonl(RAW / "predictions_B2.jsonl", b2)
    dump(SUMMARY / "replay.json", checks)
    bad = [c for c, v in checks.items() if not v.get("identical_on_second_replay")]
    print({"cases": len(checks), "rows_B2": len(b2), "rows_B1": len(b1), "not_identical_or_missing": bad})
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
