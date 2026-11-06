"""Record what live Wikidata answers for the test conventions (tests/fixtures/conventions/*.json).

Compiles each reviewer-authored interpretation against live Wikidata through a RecordingKG and
writes the answers to tests/fixtures/kg/<case>.json with the retrieval date, so tests and offline
demonstrations (REFERENCE_KG_REPLAY) replay real KG data instead of a hand-made stand-in.

Run (backend venv, network): .venv/bin/python -I scripts/record_compilation_kg.py [fixture ...]
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.compilation import evaluate  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody  # noqa: E402
from app.reference_planner.interpretations import convention_text  # noqa: E402
from app.reference_planner.kg import RecordingKG, WikidataKG  # noqa: E402

FIXTURES = BACKEND / "tests" / "fixtures"


def main() -> None:
    out = FIXTURES / "kg"
    out.mkdir(exist_ok=True)
    only = set(sys.argv[1:])  # record just these fixtures (names without .json); default all
    for path in sorted((FIXTURES / "conventions").glob("*.json")):
        if only and path.stem not in only:
            continue
        spec = json.loads(path.read_text(encoding="utf-8"))
        kg = RecordingKG(WikidataKG())
        result = evaluate(load_case(spec["case_id"]), "conv_fixture", convention_text(spec["convention"]),
                          InterpretationBody.model_validate(spec["interpretation"]), kg, [])
        snapshot = {**kg.snapshot(), "retrieved_at": datetime.now(UTC).date().isoformat(),
                    "recorded_by": "backend/scripts/record_compilation_kg.py", "convention": path.name}
        (out / path.name).write_text(json.dumps(snapshot, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        print(path.name, result.summary)


if __name__ == "__main__":
    main()
