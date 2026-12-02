"""The final evaluation's five conditions (scripts/eurovis/final_eval/experiment.py), on synthetic states and a stub system.

No held-out population, reference, model or network: in-memory occurrences "d*" (derivation) and "t*" (test).
- TEST occurrences are never queried or verified; propagation and authorized refinements may change them.
- S2 propagates by label identity; S3 propagates only after the matched verification passes.
- S4 authorizes any executable refinement; S5 applies policy (a)/(b)/(c) and verifies derivation occurrences only.
- Scoring classes: beneficial, harmful, lateral, unresolved, applicability_only, preserved, unchanged_wrong.
- Human judgment kinds (amendment A-1): withhold and not_applicable keep the existing annotation, stay distinct, propagate per occurrence.
- Semantic decisions (amendment A-2): the decision behind each annotation is recorded, so annotation outcome agreement and
  semantic decision agreement are reported separately (a preserved annotation is not credited with the right reasoning).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_eval"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_study"))
# The harness rebinds the shared fs_common module to final-eval (as fe.py must for the final-study scripts). Import it,
# then restore fs_common and drop the rebound imports, so no other test in this session sees final-eval paths.
import fs_common  # noqa: E402

_saved = dict(vars(fs_common))
experiment = pytest.importorskip("experiment")
vars(fs_common).clear()
vars(fs_common).update(_saved)
for _name in ("experiment", "fe", "oracle_sim", "api_system"):
    sys.modules.pop(_name, None)
Answer, Oracle = experiment.Answer, experiment.Oracle

E = lambda q: f"entity:{q}"  # noqa: E731


def _run(condition, state, split, seed=1):
    run = experiment.Run(condition, seed, "synthetic", state, {o: E("Q0") for o in state}, split)
    run.order = sorted(o for o in state if split[o] == "derivation")  # deterministic order for the test
    return run


def test_s2_propagates_by_label_identity_into_the_test_split_and_s3_verifies_derivation_only_first():
    state = {"d1": E("X"), "d2": E("X"), "d3": E("X"), "t1": E("X"), "t2": E("Z")}
    split = {"d1": "derivation", "d2": "derivation", "d3": "derivation", "t1": "test", "t2": "test"}
    refs = {"d1": Answer(E("Y")), "d2": Answer(E("Y")), "d3": Answer(E("X"))}
    run = _run("S2", state, split)
    record = experiment.step(run, Oracle(refs), "d1", None, 3)
    assert run.state["t1"] == E("Y") and run.state["t2"] == E("Z") and record["kind"] == "propagation"
    # S3: verification of d2 (Y) passes, d3 (X) fails -> the propagation is refused; t1 stays
    run = _run("S3", state, split)
    record = experiment.step(run, Oracle(refs), "d1", None, 3)
    assert [v["occurrence_id"] for v in record["verification"]] == ["d2", "d3"] and not record["propagation"]["accepted"]
    assert run.state["t1"] == E("X") and run.state["d2"] == E("Y") and run.state["d3"] == E("X")
    assert set(run.reviewed) == {"d1", "d2", "d3"}  # charged judgments, all derivation


class Stub:
    """A system whose challenge always offers one refinement changing d2 and t1 to Y."""

    def __init__(self, expectation="achieves"):
        self.expectation, self.corrected, self.authorized = expectation, [], 0
        self.unguarded = False

    def challenge(self, case_id, oid, answer, with_reason):
        assert case_id.endswith("--derivation")
        return {"challenge_id": "c", "source": "semantic_applicability", "routed_actions": ["agent_revision"], "p3_called": True,
                "p3_kind": "agent_revision", "failure": "missing_condition", "expectation": {"status": self.expectation},
                "after_labels": {oid: answer.reference, "d2": E("Y")}}  # the derivation view: no test occurrence in a preview

    def authorize(self, case_id, attempt):
        self.authorized += 1
        attempt["recompile_causes"] = {"t1": "added_requirement", "d2": "added_requirement"}
        attempt["decisions"] = {o: "link" for o in attempt["after_labels"]}
        return dict(attempt["after_labels"])

    def correct(self, case_id, oid, answer):
        assert case_id.endswith("--derivation")  # refinement work never touches the test view
        self.corrected.append(oid)

    def apply_to_test(self, case_id):
        """The frozen interpretation compiled on the test view: t1 -> Y; t2 keeps its label but is now outside the convention."""
        self.applied = getattr(self, "applied", 0) + 1
        return {"t1": (E("Y"), "applies", "link"), "t2": (E("Z"), "does_not_apply", "outside"), "_contextual": "run"}


def test_s4_authorizes_without_checks_and_s5_checks_expectation_and_verifies_derivation():
    state = {"d1": E("X"), "d2": E("X"), "t1": E("X"), "t2": E("Z")}
    split = {"d1": "derivation", "d2": "derivation", "t1": "test", "t2": "test"}
    refs = {"d1": Answer(E("Y")), "d2": Answer(E("X"))}  # the refinement is wrong for d2
    s4 = _run("S4", state, split)
    experiment.step(s4, Oracle(refs), "d1", Stub(expectation="incomplete"), 2)
    assert s4.state["t1"] == E("Y") and s4.applicability_only == {"t2"}  # unguarded: applied although the check failed
    s5 = _run("S5", state, split)
    stub = Stub()
    record = experiment.step(s5, Oracle(refs), "d1", stub, 2)
    assert record["authorization"]["rejected_because"] == ["c"] and stub.authorized == 0  # d2 verified wrong -> rejected
    assert s5.state["t1"] == E("X") and s5.state["d1"] == E("Y") and "t1" not in s5.reviewed
    assert not getattr(stub, "applied", 0)  # a rejected refinement is never applied to unseen occurrences
    s5a = _run("S5", state, split)
    record = experiment.step(s5a, Oracle(refs), "d1", Stub(expectation="not_checked"), 2)
    assert record["authorization"]["rejected_because"] == ["a"]


def test_scoring_classes():
    y, x, z = E("Y"), E("X"), E("Z")
    assert experiment.classify(x, y, Answer(y), False) == "beneficial"
    assert experiment.classify(y, x, Answer(y), False) == "harmful"
    assert experiment.classify(x, z, Answer(y), False) == "lateral"
    assert experiment.classify(x, z, Answer("undecidable"), False) == "unresolved"
    assert experiment.classify(x, x, Answer(y), True) == "applicability_only"
    assert experiment.classify(x, x, Answer(y), False) == "unchanged_wrong"
    assert experiment.classify(y, y, Answer(y), False) == "preserved"
    assert experiment.classify(x, x, Answer("undecidable"), False) == "unchanged_undecidable"


def test_withhold_and_not_applicable_keep_each_occurrences_existing_annotation_and_stay_distinct():
    J = experiment.Judgment
    refs = {"d1": J("withhold:", "W_NO_JURISDICTION", "withhold"), "d2": J("not_applicable:", "NA_OTHER_SENSE", "not_applicable"),
            "d3": J(E("Y"), "", "entity"), "t1": J("undecidable", "", "undecidable")}
    baseline = {"d1": E("A"), "d2": "nil:", "d3": E("B"), "t1": E("C")}
    resolved = experiment.resolve(refs, baseline)
    assert resolved["d1"].reference == E("A") and resolved["d1"].kind == "withhold"
    assert resolved["d2"].reference == "nil:" and resolved["d2"].kind == "not_applicable"
    assert resolved["d3"].reference == E("Y") and not resolved["t1"].decidable
    # S2: a withholding propagates as "withhold the others too": each returns to ITS OWN existing annotation
    state = {"d1": E("X"), "d4": E("X"), "t2": E("X")}
    split = {"d1": "derivation", "d4": "derivation", "t2": "test"}
    run = experiment.Run("S2", 1, "synthetic", state, {"d1": E("A"), "d4": E("D"), "t2": E("T")}, split)
    run.order = ["d1", "d4"]
    experiment.step(run, Oracle({"d1": J(E("A"), "", "withhold"), "d4": J(E("D"), "", "entity")}), "d1", None, 2)
    assert run.state == {"d1": E("A"), "d4": E("D"), "t2": E("T")}


def test_decisions_are_recorded_and_outcome_agreement_is_reported_separately_from_decision_agreement():
    """A-2: t2's reference is not_applicable. B2 kept its annotation (a link decision): the annotation is right but the
    reasoning is not. After S4 applies an interpretation that excludes t2, the same annotation carries the right decision."""
    assert [experiment.decision_of(a, lbl) for a, lbl in (("set_entity", E("A")), ("set_nil", "nil:"), ("withhold", E("A")),
            ("outside_scope", E("A")), ("keep", E("A")), ("keep", "nil:"))] == ["link", "nil", "withhold", "outside", "link", "nil"]
    J = experiment.Judgment
    state = {"d1": E("X"), "d2": E("X"), "t1": E("X"), "t2": E("Z")}
    split = {"d1": "derivation", "d2": "derivation", "t1": "test", "t2": "test"}
    refs = {"t1": J(E("Y"), "", "entity"), "t2": J(E("Z"), "NA_OTHER_SENSE", "not_applicable")}
    run = _run("S4", state, split)
    run.decision = dict(run.initial_decision)  # B2: every occurrence kept (link)
    record = experiment.step(run, Oracle({"d1": Answer(E("Y")), "d2": Answer(E("X"))}), "d1", Stub(expectation="incomplete"), 2)
    assert record["decision_changes"] == [{"occurrence_id": "t2", "from": "link", "to": "outside", "why": "refinement_frozen", "split": "test"}]
    agreement = experiment.agreement_of([run], ["t1", "t2"], refs)
    start, final = agreement["initial_B2"], agreement["final_per_seed_mean"]
    assert start["not_applicable"] == {"n": 1, "outcome": 1, "decision": 0, "both": 0, "outcome_without_decision": 1}
    assert final["not_applicable"] == {"n": 1, "outcome": 1, "decision": 1, "both": 1, "outcome_without_decision": 0}
    assert start["entity"]["outcome"] == 0 and final["entity"] == {"n": 1, "outcome": 1, "decision": 1, "both": 1, "outcome_without_decision": 0}
    assert final["all"]["n"] == 2 and final["all"]["both"] == 2
    # an instance correction records the reviewer decision's kind (defer -> withhold), not a link
    run = _run("S1", {"d1": E("X")}, {"d1": "derivation"})
    experiment.step(run, Oracle({"d1": J(E("Q0"), "W_AMBIGUOUS", "withhold")}), "d1", None, 1)
    assert run.decision["d1"] == "withhold"
