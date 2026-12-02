"""The final study's oracle simulation (scripts/eurovis/final_study/oracle_sim.py): budget accounting, oracle isolation,
the fixed-scope propagation boundary and the S3 authorization policy, on a synthetic pool with a stub system.
No model, no network, no benchmark data."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_study"


@pytest.fixture(scope="module")
def sim():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("oracle_sim_under_test", SCRIPTS / "oracle_sim.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["oracle_sim_under_test"] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


Q1, Q2, NIL = "entity:Q1", "entity:Q2", "nil:"
# case a: o1..o4 all currently Q1; the right answers differ. case b: p1, p2 currently Q1 (another convention).
CASE_OF = {"o1": "a", "o2": "a", "o3": "a", "o4": "a", "p1": "b", "p2": "b"}
INITIAL = {o: Q1 for o in CASE_OF}


def refs(sim, **answers):
    base = {"o1": Q2, "o2": Q2, "o3": Q1, "o4": NIL, "p1": Q1, "p2": Q2} | answers
    return {o: sim.Answer(r, f"reason for {o}") for o, r in base.items()}


def run(sim, condition, references, order, system=None, budget=None):
    sim.BUDGETS[:] = [0, 1, 2, 3, 4, 5, 6] if budget is None else budget
    r = sim.Run(condition=condition, seed=0, state=dict(INITIAL), case_of=CASE_OF, order=order, initial=dict(INITIAL), baseline=dict(INITIAL))
    oracle = sim.Oracle(references)
    r.snapshot()
    while r.spent() < max(sim.BUDGETS) and (oid := r.next_unreviewed()):
        if condition == "S1":
            r.steps.append(sim.step_s1(r, oracle, oid))
        elif condition == "S2":
            r.steps.append(sim.step_s2(r, oracle, oid))
        else:
            r.steps.append(sim.step_s3(r, oracle, oid, system, max(sim.BUDGETS)))
        r.snapshot()
    return r, oracle


def test_instance_only_changes_exactly_the_queried_occurrence_and_the_oracle_answers_only_what_is_queried(sim):
    r, oracle = run(sim, "S1", refs(sim), ["o1", "o3", "o2", "o4", "p1", "p2"], budget=[0, 1])
    assert oracle.queried == ["o1"] and r.state == INITIAL | {"o1": Q2}
    assert r.snapshots[0] == INITIAL and r.snapshots[1]["o1"] == Q2


def test_fixed_scope_propagates_inside_the_convention_to_unreviewed_occurrences_with_the_same_annotation_only(sim):
    r, oracle = run(sim, "S2", refs(sim), ["o3", "o1", "o2", "o4", "p1", "p2"], budget=[0, 1, 2])
    # o3 confirms Q1 (no change); o1 says Q2: o2 and o4 (unreviewed, same convention, same Q1) follow; o3 (reviewed) and case b do not
    assert oracle.queried == ["o3", "o1"]
    assert r.state == {"o1": Q2, "o2": Q2, "o3": Q1, "o4": Q2, "p1": Q1, "p2": Q1}
    propagated = [c for c in r.steps[1]["changes"] if c.get("propagated")]
    assert {c["occurrence_id"] for c in propagated} == {"o2", "o4"}


def test_alc_is_the_normalised_trapezoid_and_accuracy_skips_undecidable_references(sim):
    sim.BUDGETS[:] = [0, 10, 20]
    assert sim.alc([0.5, 0.5, 0.5]) == pytest.approx(0.5)
    assert sim.alc([0.0, 0.5, 1.0]) == pytest.approx(0.5)
    references = refs(sim, o4="undecidable")
    assert sim.accuracy(INITIAL, references, list(CASE_OF)) == (2, 5)  # o3 and p1 are right; o4 is not judged


class Stub:
    """A system whose P3 returns a refinement with the given previewed labels and expectation status."""

    def __init__(self, after, status="achieves", kind="agent_revision"):
        self.after, self.status, self.kind = after, status, kind
        self.corrections, self.authorized = [], 0

    def challenge(self, case_id, oid, answer, with_reason):
        return {"challenge_id": "c", "source": "semantic_applicability", "routed_actions": ["agent_revision"], "p3_called": True,
                "p3_kind": self.kind, "expectation": {"status": self.status}, "extra": [o for o in self.after if o != oid], "after_labels": dict(self.after)}

    def authorize(self, case_id, attempt):
        self.authorized += 1
        return dict(self.after)

    def correct(self, case_id, oid, answer):
        self.corrections.append(oid)


def test_a_refinement_whose_expectation_is_not_achieved_is_rejected_and_the_occurrence_is_corrected_alone(sim):
    stub = Stub({"o1": Q1, "o2": Q2}, status="incomplete")
    r, _ = run(sim, "S3", refs(sim), ["o1", "o2", "o3", "o4", "p1", "p2"], stub, budget=[0, 1])
    step = r.steps[0]
    assert step["kind"] == "instance_fallback" and step["authorization"]["rejected_because"][0].startswith("a:")
    assert stub.authorized == 0 and stub.corrections == ["o1"] and r.state["o1"] == Q2 and r.state["o2"] == Q1


def test_verification_queries_are_charged_to_the_budget_and_a_wrong_propagation_is_rejected(sim):
    # o1 -> Q2 is right, but the refinement also sends o4 (whose answer is NIL) to Q2
    stub = Stub({"o1": Q2, "o4": Q2, "o2": Q2})
    r, oracle = run(sim, "S3", refs(sim), ["o1", "o4", "o2", "o3", "p1", "p2"], stub, budget=[0, 3])
    first = r.steps[0]
    assert [v["occurrence_id"] for v in first["verification"]] == ["o4", "o2"]  # V = 2, in the seed's order
    assert first["authorization"]["accepted"] is False and any(w.startswith("c:") for w in first["authorization"]["rejected_because"])
    assert oracle.queried[:3] == ["o1", "o4", "o2"] and r.spent() >= 3
    assert r.state["o1"] == Q2 and r.state["o4"] == NIL and r.state["o2"] == Q2  # every judged occurrence ends at its answer


def test_an_authorized_refinement_changes_unreviewed_occurrences_and_harm_is_counted(sim):
    # verification sees o2 (right), but the refinement also changes o3 (right before, wrong after): one harmful propagation
    stub = Stub({"o1": Q2, "o2": Q2, "o3": Q2})
    sim.BUDGETS[:] = [0, 2]
    references = refs(sim)
    r = sim.Run(condition="S3", seed=0, state=dict(INITIAL), case_of=CASE_OF, order=["o1", "o2", "o4", "o3", "p1", "p2"], initial=dict(INITIAL), baseline=dict(INITIAL))
    oracle = sim.Oracle(references)
    sim.V = 1
    try:
        r.steps.append(sim.step_s3(r, oracle, "o1", stub, 2))
    finally:
        sim.V = 2
    assert r.steps[0]["kind"] == "refinement_authorized" and stub.authorized == 1
    harmful = [c for c in r.steps[0]["changes"] if c.get("propagated") and c["occurrence_id"] == "o3"]
    assert harmful and references["o3"].reference == Q1 and r.state["o3"] == Q2
    assert "o3" not in oracle.queried  # the oracle never revealed the harmed occurrence


def test_without_resolved_references_the_simulation_reports_blocked(sim, tmp_path, monkeypatch):
    monkeypatch.setattr(sim, "RESOLVED", tmp_path / "none.json")
    monkeypatch.setattr(sim, "SUMMARY", tmp_path)
    monkeypatch.setattr(sys, "argv", ["oracle_sim.py", "--conditions", "S1"])
    sim.main()
    assert '"BLOCKED"' in (tmp_path / "oracle_status.json").read_text()
