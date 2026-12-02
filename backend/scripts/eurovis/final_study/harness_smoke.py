"""Mechanical smoke check of the S3 harness through the REAL HTTP API. It is not a result and it is not evidence.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/harness_smoke.py <case>

It works on a TEMPORARY COPY of the recordings with the provider key blanked, so nothing is asked live and nothing in the
package changes. P3 is a scripted stand-in that returns the current reading with one added outside-scope condition, a
"refinement" built only to exercise the code path. The oracle answers are SYNTHETIC: every occurrence's answer is
"no link" (or $SMOKE_ANSWER). This checks that challenges, diagnosis, routing, the P3 call, the preview, the authorization policy,
authorize-and-recompile and the instance fallback all run, and that the policy's bookkeeping holds. It writes only to
the scratch directory given by $SMOKE_OUT, or to a temporary directory.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3]),
                str(Path(__file__).resolve().parents[3] / "tests")]
import fs_common  # noqa: E402

copy = Path(tempfile.mkdtemp(prefix="final-smoke-")) / "recordings"
shutil.copytree(fs_common.RECORDINGS, copy, ignore=shutil.ignore_patterns("ui-*"))
fs_common.RECORDINGS = copy
os.environ.update({"OPENAI_API_KEY": "", "OPEN_API_KEY": ""})

import api_system  # noqa: E402
import oracle_sim  # noqa: E402
from test_convention_compilation import _FakeClient  # noqa: E402

from app.reference_planner import compiler, refinement  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody, Predicate  # noqa: E402

CASE = sys.argv[1] if len(sys.argv) > 1 else "reddit-el-power"


def main() -> None:
    reading = json.loads((copy / "readings" / f"{CASE}.json").read_text())
    body = InterpretationBody.model_validate(reading["interpretation"])
    body.outside_scope.append(Predicate(field="after", op="starts_with", values=[" of"], clause="SMOKE TEST ONLY: not a convention"))
    fake = _FakeClient(refinement.RefinementProposal(outcome="refinement", distinction="smoke-test stand-in", body=body, rationale="smoke"))
    compiler.available = lambda: (True, "", "smoke-stand-in")  # type: ignore[assignment]
    refinement.provider_client = lambda: (fake, "smoke-stand-in")  # type: ignore[assignment]
    b2 = [r for r in fs_common.read_jsonl(fs_common.RAW / "predictions_B2.jsonl") if r["case"] == CASE]
    pool = [r["occurrence_id"] for r in b2]
    answers = {o: oracle_sim.Answer(os.environ.get("SMOKE_ANSWER", "nil:"), "SYNTHETIC smoke answer") for o in pool}
    oracle_sim.BUDGETS[:] = [0, len(pool)]
    run = oracle_sim.simulate("S3", 1, pool, {o: CASE for o in pool}, {r["occurrence_id"]: r["resulting"] for r in b2},
                              {r["occurrence_id"]: r["baseline"] for r in b2}, answers, api_system.ApiSystem.factory())
    out = {"_note": "SMOKE TEST with a scripted P3 stand-in and synthetic answers; mechanics only, not a result", "case": CASE,
           "steps": [{k: s.get(k) for k in ("queried", "kind", "challenge", "authorization", "verification", "changes")} for s in run.steps],
           "oracle_queried_equals_reviewed": sorted(run.reviewed) == sorted(set(run.reviewed)), "judgments": run.spent(), "pool": len(pool),
           "kinds": {k: sum(1 for s in run.steps if s.get("kind") == k) for k in {s.get("kind") for s in run.steps}},
           "p3_stand_in_calls": len(fake.calls) if hasattr(fake, "calls") else None}
    target = Path(os.environ.get("SMOKE_OUT", tempfile.mkdtemp(prefix="final-smoke-out-"))) / f"harness_smoke_{CASE}.json"
    target.write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps({k: out[k] for k in ("case", "judgments", "pool", "kinds", "p3_stand_in_calls")}), "->", target)


if __name__ == "__main__":
    main()
