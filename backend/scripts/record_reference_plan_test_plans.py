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
# The walkthrough's Step 3 (blanket + missing target + context constraint): blocked and unresolved outcomes.
STREET = {"kind": "entity", "id": "Q11690", "title": "Wall Street"}
blanket_ws = draft("draft-1", kind="explicit_label", label=STREET, scope=WALL)
missing_ws = draft("draft-2", kind="explicit_label", label={"kind": "missing", "description": "US financial industry (metonymy); no distinct KB entity"},
                   scope={"kind": "annotation", "occurrence_ids": ["aida:1030:5"]})
forbid_ws = draft("draft-3", kind="forbid_label", label=STREET,
                  scope={"kind": "subgroup", "surface": "Wall Street", "conditions": [{"field": "context", "op": "contains", "value": "stock"}]})
plans = {
    "_generated_by": "backend/scripts/record_reference_plan_test_plans.py",
    "wallStreetSaved": dump("wall-street", []),
    "wallStreetCleanconllPreview": dump("wall-street", [clean_ws]),
    "osceSavedCleanconll": dump("osce", [clean_osce]),
    "osceNilPolicyConflictPreview": dump("osce", [clean_osce, link_osce]),
    "wallStreetConstraintPreview": dump("wall-street", [blanket_ws, missing_ws, forbid_ws]),
}
OUT.write_text(json.dumps(plans, indent=1) + "\n")
print(f"wrote {OUT}")


# Generic stress-test plans, built the same way for every case (no case-specific decisions):
# - saved: no decisions;
# - adopt: adopt the first non-working source (a competing reference, else an AI source) for every mention;
# - by_group: per desk (a label-free feature), adopt the AI's most common proposal in that desk, scoped by a
#   feature condition; desks with one mention are left alone. This is the multi-target pattern.
def stress_plans(case_id):
    from collections import Counter

    case = load_case(case_id)
    surface = case.occurrences[0].surface
    corpus = {"kind": "corpus", "surface": surface, "justification": "recorded stress test"}
    others = [name for name in case.references if name != case.working_reference]
    ai = sorted({p.source for o in case.occurrences for p in o.predictions})
    model = "refined" if "refined" in ai else ai[0]
    adopt = draft("draft-1", kind="select_reference", reference=(others or ai)[0], scope=corpus)
    by_group = []
    desks = sorted({o.features.get("desk", "") for o in case.occurrences})
    for desk in desks:
        members = [o for o in case.occurrences if o.features.get("desk") == desk]
        proposals = Counter(p.label.id for o in members for p in o.predictions if p.source == model and p.label.kind == "entity")
        if len(members) < 2 or not proposals:
            continue
        target = proposals.most_common(1)[0][0]
        title = next(p.label.title for o in members for p in o.predictions if p.label.id == target)
        by_group.append(draft(f"draft-{len(by_group) + 1}", kind="explicit_label", label={"kind": "entity", "id": target, "title": title},
                              scope={"kind": "subgroup", "surface": surface,
                                     "conditions": [{"field": "feature", "key": "desk", "op": "equals", "value": desk}]}))
    # correct: one mention corrected to its linker's best alternative candidate (an ordinary correction).
    current = {o.id: case.current(o).key() for o in case.occurrences}
    pick = next((o, c["label"]) for o in case.occurrences for p in o.predictions if p.source == model
                for c in p.candidates if c["label"]["kind"] == "entity" and f"entity:{c['label']['id']}" != current[o.id])
    correct = draft("draft-1", kind="explicit_label", label=pick[1], scope={"kind": "annotation", "occurrence_ids": [pick[0].id]})
    return {"saved": dump(case_id, []), "adopt": dump(case_id, [adopt]), "byGroup": dump(case_id, by_group), "correct": dump(case_id, [correct])}


plans["stress"] = {case_id: stress_plans(case_id) for case_id in ("osce", "world-cup", "england", "washington")}
OUT.write_text(json.dumps(plans, indent=1) + "\n")
print("stress plans:", {k: {n: p["counts"] for n, p in v.items()} for k, v in plans["stress"].items()})
