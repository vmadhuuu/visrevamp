"""Mechanical check of S3's ACCEPT path through the REAL HTTP API: challenge -> P3 -> preview -> policy passes ->
authorize (PATCH + approve) -> recompile -> state. Also checks the two other policy rejections (b, c). Not a result.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/harness_accept.py

harness_smoke.py exercised only rejection (a) and the instance fallback. This harness completes the check before any
real simulation. Everything is SYNTHETIC and SANDBOXED:
- it works on a temporary copy of the recordings, with the provider key blanked, so no model is called;
- P3 is a scripted stand-in: the frozen reading plus one outside-scope predicate ("power" followed by engine / engines
  / shot / controllers, i.e. verb and modifier uses). It is built only to exercise the code path, and it is not a
  convention;
- the oracle answers are synthetic, chosen per variant to make the policy accept or reject. No reference is read.
Case reddit-el-power. The challenged occurrence is dzzqidu:2 ("power shot"), which B2 set to NIL, read as
non-referential. Its synthetic expected answer is its existing link, so the diagnosis is semantic -> P3.
Writes only the JSON at $SMOKE_OUT (default: a temporary directory).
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

copy = Path(tempfile.mkdtemp(prefix="final-accept-")) / "recordings"
shutil.copytree(fs_common.RECORDINGS, copy, ignore=shutil.ignore_patterns("ui-*"))
fs_common.RECORDINGS = copy
os.environ.update({"OPENAI_API_KEY": "", "OPEN_API_KEY": ""})

import api_system  # noqa: E402
import oracle_sim  # noqa: E402
from oracle_sim import Answer, Oracle, Run, step_s3  # noqa: E402
from test_convention_compilation import _FakeClient  # noqa: E402

from app.reference_planner import compiler, refinement  # noqa: E402
from app.reference_planner.interpretation import InterpretationBody, Predicate  # noqa: E402

CASE = "reddit-el-power"
CHALLENGED = "reddit:comment:dzzqidu:2"
WORDS = ["engine", "engines", "shot", "controllers"]


def setup() -> tuple[list[dict], _FakeClient]:
    reading = json.loads((copy / "readings" / f"{CASE}.json").read_text())
    body = InterpretationBody.model_validate(reading["interpretation"])
    body.outside_scope.append(Predicate(field="after", op="has_word", values=WORDS, clause="SYNTHETIC STAND-IN ONLY: not a convention"))
    fake = _FakeClient(refinement.RefinementProposal(outcome="refinement", distinction="synthetic stand-in", body=body, rationale="synthetic"))
    compiler.available = lambda: (True, "", "synthetic-stand-in")  # type: ignore[assignment]
    refinement.provider_client = lambda: (fake, "synthetic-stand-in")  # type: ignore[assignment]
    return [r for r in fs_common.read_jsonl(fs_common.RAW / "predictions_B2.jsonl") if r["case"] == CASE], fake


def variant(name: str, b2: list[dict], factory, answers: dict[str, str], pre_reviewed: list[str]) -> dict:  # noqa: ANN001
    state = {r["occurrence_id"]: r["resulting"] for r in b2}
    baseline = {r["occurrence_id"]: r["baseline"] for r in b2}
    order = [*pre_reviewed, CHALLENGED, *sorted(o for o in state if o != CHALLENGED and o not in pre_reviewed)]
    refs = {o: Answer(a, "SYNTHETIC answer") for o, a in answers.items()}
    run = Run(condition="S3", seed=0, state=dict(state), case_of=dict.fromkeys(state, CASE), order=order, initial=dict(state), baseline=baseline)
    oracle, system = Oracle(refs), factory()
    oracle_sim.BUDGETS[:] = [0, 10]
    steps = [step_s3(run, oracle, oid, system, 10) for oid in [*pre_reviewed, CHALLENGED]]
    last = steps[-1]
    out = {"variant": name, "kinds": [s.get("kind") for s in steps], "challenge": last.get("challenge"), "authorization": last.get("authorization"),
           "verification": last.get("verification"), "changes": last.get("changes"), "queried": list(oracle.queried),
           "unqueried_never_read": set(oracle.queried) == set(run.reviewed)}
    attempt_after = {}
    if last.get("kind") == "refinement_authorized":
        c = system.cases[CASE]
        compiled = {a["occurrence_id"]: a for a in c["compiled"]["assessments"]}
        # recompile check: the authorized plan = the previewed plan, and nothing outside the preview changed
        preview = system._last_after if hasattr(system, "_last_after") else None
        attempt_after = {o: api_system.resulting(compiled[o]) for o in compiled}
        out["recompiled"] = {"actions": {o: compiled[o]["action"] for o in compiled}, "labels": attempt_after, "preview_after_labels": preview}
        out["recompile_equals_preview_on_affected"] = all(api_system.resulting(compiled[o]) == lab for o, lab in (preview or {}).items())
        out["unaffected_unchanged"] = all(same_or_decision(attempt_after[o], state[o]) for o in compiled if o not in (preview or {}))
        out["final_state"] = run.state
    return out


def same_or_decision(a: str | None, b: str | None) -> bool:
    return oracle_sim.same(a, b)


def main() -> None:
    b2, fake = setup()
    base = {r["occurrence_id"]: r["baseline"] for r in b2}
    b2_state = {r["occurrence_id"]: r["resulting"] for r in b2}
    factory = api_system.ApiSystem.factory()
    original_challenge = api_system.ApiSystem.challenge

    def challenge(self, case_id, oid, answer, with_reason):  # noqa: ANN001, ANN202
        attempt = original_challenge(self, case_id, oid, answer, with_reason)
        self._last_after = attempt.get("after_labels")
        return attempt

    api_system.ApiSystem.challenge = challenge  # type: ignore[method-assign]
    results = [
        # accept: every affected occurrence's synthetic answer is the label the exclusion leaves (its existing link)
        variant("accept", b2, factory, dict(base), []),
        # b: one affected occurrence was already reviewed with B2's label, which the exclusion would undo
        variant("reject_b_contradiction", b2, factory, {**base, "reddit:comment:ds7npa2:5": b2_state["reddit:comment:ds7npa2:5"]}, ["reddit:comment:ds7npa2:5"]),
        # c: the verified affected occurrences' synthetic answers are B2's labels, so the exclusion would end them wrong
        variant("reject_c_verification", b2, factory, {**b2_state, CHALLENGED: base[CHALLENGED]}, []),
    ]
    out = {"_note": "SYNTHETIC mechanics check with a scripted P3 stand-in and synthetic answers; not a result, not evidence",
           "case": CASE, "challenged": CHALLENGED, "stand_in_predicate": {"field": "after", "op": "has_word", "values": WORDS},
           "p3_stand_in_calls": len(getattr(fake, "calls", []) or []), "variants": results}
    target = Path(os.environ.get("SMOKE_OUT", tempfile.mkdtemp(prefix="final-accept-out-"))) / "harness_accept_S3_synthetic.json"
    target.write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps([{k: v.get(k) for k in ("variant", "kinds", "authorization", "recompile_equals_preview_on_affected", "unaffected_unchanged",
                                              "unqueried_never_read")} | {"verified": [(x["occurrence_id"][-10:], x["ends_correct"]) for x in v.get("verification") or []],
                                                                         "changes": [(c["occurrence_id"][-10:], c["from"], c["to"], c.get("propagated")) for c in v.get("changes") or []]}
                      for v in results], indent=1, default=str), "->", target)


if __name__ == "__main__":
    main()
