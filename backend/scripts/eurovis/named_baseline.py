"""EuroVis evaluation, 6.1 amendment A-named (deterministic, no model, no gold).

As specified, A compiles P1's frozen reading without P2. P1 made every held-out target contextual, so A abstains on
all 315 occurrences. A-named is the deterministic pipeline on the part of each NOUN convention a deterministic planner
can execute: the convention's own named general-sense target (e.g. "the general concept history (Wikidata Q309)"),
with P1's scope predicates, the same everywhere in scope. Pronoun and table conventions name no target, so A-named
does not exist for them. Wikidata: the 6.1 snapshot first, live only for what it lacks (recorded in recorded/kg-named/).

Run: cd backend && .venv/bin/python -I scripts/eurovis/named_baseline.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PROTOCOL, RAW, RECORDED, dump, occurrence_rows  # noqa: E402

from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import convention_text  # noqa: E402
from app.reference_planner.kg import (  # noqa: E402
    ChainKG,
    RecordingKG,
    ReplayKG,
    WikidataKG,
    merge_snapshot,
)


def named_body(case_id: str, spec: dict) -> InterpretationBody:
    inputs = PROTOCOL["case_inputs"][case_id]
    raw = dict(spec["interpretation"])
    clause = f"the general concept {inputs['concept_label']} (Wikidata {inputs['concept_qid']})"
    assert clause in spec["convention"]["statement"], clause
    raw["target"] = {"description": inputs["concept_label"], "entity": {"id": inputs["concept_qid"], "label": inputs["concept_label"]},
                     "instance_of": [], "constraints": [], "clause": clause}
    raw["semantic_requirements"] = []  # read only by P2, which A-named does not run
    raw["summary"] = f"Deterministic named-target baseline: every in-scope '{inputs['surface']}' links to {clause}."
    return InterpretationBody.model_validate(raw)


def main() -> None:
    out: list[dict] = []
    for case_id, inputs in PROTOCOL["case_inputs"].items():
        if inputs["template"] != "noun":
            continue
        spec = json.loads((RECORDED / "readings" / f"{case_id}.json").read_text())
        body = named_body(case_id, spec)
        snapshot = json.loads((RECORDED / "kg" / f"{case_id}.json").read_text())
        extra_path = RECORDED / "kg-named" / f"{case_id}.json"
        if extra_path.is_file():
            merge_snapshot(snapshot, json.loads(extra_path.read_text()))
        live = RecordingKG(WikidataKG())
        kg = ChainKG(ReplayKG(snapshot), live)
        case = load_case(case_id)
        result = evaluate(case, "eurovis", convention_text(spec["convention"]), body, kg, [])
        if live.entities or live.searches or live.selects:
            dump(extra_path, live.snapshot())
        facts = {**snapshot.get("facts", {}), **live.snapshot().get("facts", {})}
        rows = occurrence_rows(case, result, "A_named", facts)
        out += rows
        print(case_id, {r["outcome"]: sum(1 for x in rows if x["outcome"] == r["outcome"]) for r in rows}, "| kg gaps", len(result.kg_gaps))
    (RAW / "predictions_A_named.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in out), encoding="utf-8")
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
