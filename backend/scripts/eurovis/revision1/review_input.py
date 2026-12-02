"""Revision 1, Phase 3: the inputs of the review-suggestion simulation (no gold, no model).

Per R case: the case fixture (label-free), each occurrence's computed outcome under R as the field encodes it (planner
outcome, proposed target, contextual reading) and whether the plan proposes to repair it, and the MiniLM context
neighbours the field uses (cached vectors; context_similarity.neighbours). Written to revision1/raw/review_input.json
for frontend/eurovis-capture/review_eval.ts.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/review_input.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.context_similarity import neighbours  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
rows = [json.loads(line) for line in (REVISION / "raw" / "predictions_R.jsonl").read_text().splitlines()]
out = {}
for case_id in sorted({r["case"] for r in rows}):
    mine = [r for r in rows if r["case"] == case_id]
    near = neighbours(case_id)
    out[case_id] = {"case": load_case(case_id).model_dump(mode="json"), "split": mine[0]["split"], "basis": near.get("basis"),
                    "neighbours": near.get("neighbours") or {},
                    "occurrences": [{"id": r["occurrence_id"], "outcome": "|".join(str(x) for x in (r["outcome"], r["proposal"], (r.get("contextual") or {}).get("status"))),
                                     "repair": r["outcome"] == "proposed_repair"} for r in mine]}
(REVISION / "raw" / "review_input.json").write_text(json.dumps(out, ensure_ascii=False) + "\n")
print({c: (v["basis"], len(v["occurrences"]), sum(o["repair"] for o in v["occurrences"])) for c, v in out.items()})
