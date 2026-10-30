"""Record real planner outputs for the frontend tests (frontend/src/test/referencePlans.json).

Plans contain labels, ids and reasons only (no source text). Re-run after changing planner
semantics:  .venv/bin/python -I scripts/record_reference_plan_test_plans.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.planner import plan  # noqa: E402
from app.reference_planner.schemas import Decision  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "frontend/src/test/referencePlans.json"
WALL = {"kind": "corpus", "surface": "Wall Street", "justification": "one expert reference for the surface"}
OSCE = {"kind": "corpus", "surface": "OSCE", "justification": "one organisation; one policy"}


def draft(did, **body):
    return Decision(id=did, rationale=body.pop("rationale", "recorded for frontend tests"), **body)


def dump(case_id, decisions):
    return json.loads(plan(load_case(case_id), decisions).model_dump_json())


clean_ws = draft("draft-1", kind="select_reference", reference="cleanconll", scope=WALL)
clean_osce = draft("dec_saved", kind="select_reference", reference="cleanconll", scope=OSCE)
link_osce = draft("draft-1", kind="nil_policy", nil_policy="link_from_sources", sources=["refined"], scope=OSCE)
plans = {
    "_generated_by": "backend/scripts/record_reference_plan_test_plans.py",
    "wallStreetSaved": dump("wall-street", []),
    "wallStreetCleanconllPreview": dump("wall-street", [clean_ws]),
    "osceSavedCleanconll": dump("osce", [clean_osce]),
    "osceNilPolicyConflictPreview": dump("osce", [clean_osce, link_osce]),
}
OUT.write_text(json.dumps(plans, indent=1) + "\n")
print(f"wrote {OUT}")
