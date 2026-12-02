"""Revision 1: challenge routing (refinement.diagnose_one, decision 308) on the predeclared failure-type set.

Each item is an occurrence of the FIRST evaluation with its recorded B trace (evaluation/eurovis/raw/predictions_B.jsonl:
contextual status, selection, selected entity, verified candidate ids), a reviewer concern and expectation, and the
true failure source judged from the text (sets/failure_types.json, written before this ran). The router reads only the
concern, the expectation and the trace, plus two facts of the reading: whether the convention's words state an unlink
rule, and whether the reading carries one (interpretation.unlink_rule on the frozen reading). Offline; no model, no gold.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/routing_eval.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from app.reference_planner.contextual import Candidate, ContextualResult  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody, unlink_rule  # noqa: E402
from app.reference_planner.interpretations import convention_text  # noqa: E402
from app.reference_planner.refinement import ROUTES, diagnose_one  # noqa: E402
from app.reference_planner.schemas import Label  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
FIRST = REVISION.parent
SET = json.loads((REVISION / "sets" / "failure_types.json").read_text())
UNLINK_WORDS = ("unlinked", "no link", " nil", "not linked")  # as refinement.diagnose reads the convention


def main() -> None:
    traces = {(r["case"], r["occurrence_id"]): r for r in map(json.loads, (FIRST / "raw" / "predictions_B.jsonl").read_text().splitlines())}
    rows = []
    for item in SET["items"]:
        trace = traces[(item["case"], item["occurrence_id"])]
        cx = trace["contextual"]
        ctx = None if cx is None else ContextualResult(
            occurrence_id=item["occurrence_id"], status=cx["status"], selection=cx["selection"], selected=cx["selected"],
            candidates=[Candidate(id=c, label=c) for c in cx["candidates"]], meaning=cx["meaning"])
        reading = json.loads((FIRST / "recorded" / "readings" / f"{item['case']}.json").read_text())
        text = convention_text(reading["convention"])
        body = InterpretationBody.model_validate(reading["interpretation"])
        stated = any(word in text.casefold() for word in UNLINK_WORDS)
        in_reading = unlink_rule(body, text) is not None
        expected = Label.model_validate(item["expected"]) if item["expected"] else None
        source, basis = diagnose_one(item["concern"], expected, SimpleNamespace(contextual=ctx), stated, in_reading)
        rows.append({"id": item["id"], "case": item["case"], "occurrence_id": item["occurrence_id"], "concern": item["concern"],
                     "expected": item["expected"], "trace": None if cx is None else {k: cx[k] for k in ("status", "selection", "selected")},
                     "true_source": item["true_source"], "routed_source": source, "route": ROUTES[source], "basis": basis,
                     "correct": source == item["true_source"], "trace_dependent": item["concern"] == "wrong_target",
                     "semantic_boundary": item["semantic_boundary"]})
    trace_dependent = [r for r in rows if r["trace_dependent"]]
    summary = {
        "n": len(rows), "correct": f"{sum(r['correct'] for r in rows)}/{len(rows)}",
        "trace_dependent_correct": f"{sum(r['correct'] for r in trace_dependent)}/{len(trace_dependent)}",
        "concern_determined_correct": f"{sum(r['correct'] for r in rows if not r['trace_dependent'])}/{len(rows) - len(trace_dependent)}",
        "by_true_source": {s: f"{sum(r['correct'] for r in rows if r['true_source'] == s)}/{sum(r['true_source'] == s for r in rows)}" for s in SET["sources"]},
        "confusion": dict(Counter(f"{r['true_source']} -> {r['routed_source']}" for r in rows)),
        "p3_warranted": [r["id"] for r in rows if r["routed_source"] == "semantic_applicability"],
        "p3_on_true_boundaries": f"{sum(r['routed_source'] == 'semantic_applicability' for r in rows if r['semantic_boundary'])}/{sum(r['semantic_boundary'] for r in rows)}",
        "p3_on_non_boundaries": f"{sum(r['routed_source'] == 'semantic_applicability' for r in rows if not r['semantic_boundary'])}/{sum(not r['semantic_boundary'] for r in rows)}",
        "misrouted": [{k: r[k] for k in ("id", "case", "concern", "true_source", "routed_source", "basis")} for r in rows if not r["correct"]],
    }
    out = REVISION / "raw" / "routing.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    (REVISION / "summary").mkdir(exist_ok=True)
    (REVISION / "summary" / "routing.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
