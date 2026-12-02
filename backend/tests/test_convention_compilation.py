"""Intent-to-repair compilation and evidence-grounded compliance verification.

The conventions and interpretations here are REVIEWER-AUTHORED fixtures (tests/fixtures/conventions);
the knowledge-graph answers are real Wikidata answers recorded by scripts/record_compilation_kg.py
(tests/fixtures/kg). No test contacts the network or a model provider.
"""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db.models import AnnotationCaseRecord, ReferenceCompilation, ReferenceDecisionVersion
from app.db.session import SessionLocal
from app.reference_planner import compiler
from app.reference_planner.cases import load_case
from app.reference_planner.compilation import evaluate
from app.reference_planner.interpretation import InterpretationBody, grounding
from app.reference_planner.interpretations import convention_text
from app.reference_planner.kg import ReplayKG
from app.reference_planner.schemas import Decision

FIXTURES = Path(__file__).parent / "fixtures"
API = "/api/reference-plans"
SLICES = ["mammotab-los-angeles", "england", "biodivtab-actinobacteria"]


def spec(name: str) -> dict:
    return json.loads((FIXTURES / "conventions" / f"{name}.json").read_text(encoding="utf-8"))


def kg(name: str) -> ReplayKG:
    return ReplayKG.from_file(FIXTURES / "kg" / f"{name}.json")


def run(name: str, saved: list[Decision] | None = None, body: dict | None = None, others=None):
    item = spec(name)
    return evaluate(load_case(item["case_id"]), "conv_test", convention_text(item["convention"]),
                    InterpretationBody.model_validate(body or item["interpretation"]), kg(name), saved or [], others)


def by_id(result, occurrence_id: str):
    return next(a for a in result.assessments if a.occurrence_id == occurrence_id)


# ---- the table slice: club versus season-specific entity ---------------------------------------

def test_table_targets_are_retrieved_beyond_the_linker_candidates_and_checked_on_their_own_statements():
    result = run("mammotab-los-angeles")
    assert result.summary["applicability"] == {"in_scope": 18, "out_of_scope": 22}
    assert result.summary["eligibility"] == {"eligible": 17, "not_eligible": 1, "not_applicable": 22}
    # 2007 AL West: GRASP links the Dodgers; the division column says the Angels' 2007 season.
    angels = by_id(result, "mammotab:SDQMMGHJ:13:3")
    assert (angels.current.id, angels.proposal.title) == ("Q334634", "2007 Los Angeles Angels of Anaheim season")
    assert angels.retrieved and angels.eligibility.status == "eligible" and angels.obligations_status == "passed"
    assert {(o.kind, o.basis) for o in angels.obligations} == {("target", "kg"), ("type", "kg"), ("constraint", "kg")}
    assert angels.semantic.status == "not_performed"
    # 2019: Wikidata has no matching season item: no proposal, and the current club link fails the type obligation.
    gap = by_id(result, "mammotab:SDQMMGHJ:25:6")
    assert gap.proposal is None and gap.assessed == "current" and gap.obligations_status == "failed"
    assert gap.eligibility.status == "not_eligible" and gap.evidence.status == "insufficient"
    assert any("no entity in the knowledge graph" in reason for reason in gap.eligibility.reasons)
    # A concert-tour City cell is outside the convention and untouched.
    concert = by_id(result, "mammotab:2YJWEWJG:30:1")
    assert (concert.applicability.status, concert.eligibility.status, concert.planner_status) == ("out_of_scope", "not_applicable", "retained")


def test_only_eligible_proposals_become_planner_drafts_citing_the_convention():
    result = run("mammotab-los-angeles")
    assert {d.kind for d in result.drafts} == {"explicit_label"}  # an abstention is not a decision
    assert sum(len(d.scope.occurrence_ids) for d in result.drafts) == result.summary["proposed_changes"] == 17
    assert all(d.convention_id == "conv_test" and d.scope.kind == "annotation" for d in result.drafts)
    assert result.plan.committed is False and result.precedence["preserved"]


# ---- BioDivTab: a taxon name at the rank its column names --------------------------------------

def test_biodivtab_rank_comes_from_the_column_header_and_the_name_from_the_cell():
    result = run("biodivtab-actinobacteria")
    assert result.summary["applicability"] == {"in_scope": 52}
    assert result.summary["eligibility"] == {"eligible": 52}
    by_rank: dict[str, set[str]] = {}
    for assessment in result.assessments:
        occurrence = next(o for o in load_case("biodivtab-actinobacteria").occurrences if o.id == assessment.occurrence_id)
        by_rank.setdefault(occurrence.features["column_header"], set()).add(assessment.proposal.id)
        # Both constraints are checked on the target's own Wikidata statements: name (P225) and rank (P105).
        assert [(o.kind, o.basis, o.status) for o in assessment.obligations] == [
            ("target", "kg", "passed"), ("constraint", "kg", "passed"), ("constraint", "kg", "passed")]
        assert assessment.semantic.status == "not_performed"
    # The same surface "Actinobacteria" resolves to the phylum in a phylum column and to the class in a class column.
    assert by_rank == {"phylum": {"Q130914"}, "class": {"Q26262282"}}
    assert result.plan.committed is False and result.precedence["preserved"]


def test_a_text_constraint_reads_its_text_from_a_field():
    body = spec("biodivtab-actinobacteria")["interpretation"]
    body["target"]["constraints"][0]["value"] = {"source": "literal", "entity": {"id": "Q1", "label": "x"}}
    with pytest.raises(ValueError, match="reads its text from a field"):
        InterpretationBody.model_validate(body)


# ---- the text slice: country versus national team ----------------------------------------------

def test_text_uses_the_same_mechanism_and_exclusions_keep_datelines_as_the_country():
    result = run("england")
    assert result.summary["applicability"] == {"in_scope": 27, "out_of_scope": 10}
    assert result.summary["eligibility"] == {"no_change": 25, "eligible": 1, "needs_review": 1, "not_applicable": 10}
    dateline = by_id(result, "aida:1054:3")  # "BIRMINGHAM , England 1996-08-31"
    assert dateline.applicability.status == "out_of_scope" and "outside scope" in dateline.applicability.reasons[0]
    team = by_id(result, "aida:1054:4")
    assert (team.planner_status, team.eligibility.status, team.resulting.id) == ("retained", "no_change", "Q1321565")
    # CleanCoNLL corroborates this proposal: eligible.
    gascoigne = by_id(result, "aida:1078:4")
    assert gascoigne.eligibility.status == "eligible"
    assert [i.stance for i in gascoigne.evidence.items if i.kind == "human_reference"] == ["supports"]


def test_a_reviewer_refinement_changes_the_proposal():
    body = spec("england")["interpretation"]
    body["outside_scope"].append({"field": "before", "op": "ends_with", "values": ["in"], "clause": ""})
    refined = run("england", body=body)
    assert by_id(refined, "aida:1113:12").applicability.status == "out_of_scope"
    assert refined.summary["eligibility"].get("needs_review", 0) == 0


# ---- grounding: the agent may not silently invent scope ----------------------------------------

def test_every_element_must_quote_the_authorized_text_and_named_entities_are_checked():
    item = spec("mammotab-los-angeles")
    body = InterpretationBody.model_validate(item["interpretation"])
    marks = {g["element"]: g["grounded"] for g in grounding(body, convention_text(item["convention"]))}
    assert marks["applies_when[0]"] and marks["target"] and not marks["assumptions[0]"]
    item["interpretation"]["applies_when"][0]["clause"] = "every baseball table"  # not in the convention
    wrong = item["interpretation"]["target"]["constraints"][0]["value"]["map"][0]
    wrong["entity"]["label"] = "Los Angeles Angels"  # Q334634 is the Dodgers
    result = run("mammotab-los-angeles", body=item["interpretation"])
    assert not next(g for g in result.grounding if g["element"] == "applies_when[0]")["grounded"]
    assert result.summary["entity_mismatches"] == 1


# ---- the ledger, staleness and read-only guarantees through the API ------------------------------

def _convention(client, name: str) -> dict:
    item = spec(name)
    created = client.post(f"{API}/cases/{item['case_id']}/conventions", json=item["convention"]).json()
    return client.post(f"{API}/conventions/{created['id']}/authorize", json={"expected_version": 1, "reason": "ok"}).json()


def _writes():
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(ReferenceDecisionVersion)),
                db.scalar(select(func.count()).select_from(AnnotationCaseRecord)))


@pytest.mark.parametrize("name", SLICES)
def test_interpret_approve_compile_lifecycle_writes_no_decision_or_annotation(client, monkeypatch, name):
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg(name))
    draft = client.post(f"{API}/cases/{spec(name)['case_id']}/conventions", json=spec(name)["convention"]).json()
    assert client.post(f"{API}/conventions/{draft['id']}/interpretations", json=spec(name)["interpretation"]).status_code == 409
    convention = client.post(f"{API}/conventions/{draft['id']}/authorize", json={"expected_version": 1, "reason": "ok"}).json()
    created = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec(name)["interpretation"])
    assert created.status_code == 201, created.text
    interpretation = created.json()
    assert (interpretation["state"], interpretation["proposed_by"]["kind"], interpretation["convention_version"]) == ("proposed", "reviewer", 2)
    before = _writes()
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={})
    assert compiled.status_code == 201, compiled.text
    assert compiled.json()["stale"] == ["the compiled interpretation is proposed, not approved"]
    assert _writes() == before  # a compilation stores KG answers only
    approved = client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "matches my intent"})
    assert approved.json()["state"] == "approved"
    recompiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).json()
    assert recompiled["stale"] == []
    # Reading recomputes offline from the snapshot: no new compilation row, no write.
    with SessionLocal() as db:
        rows = db.scalar(select(func.count()).select_from(ReferenceCompilation))
    latest = client.get(f"{API}/interpretations/{interpretation['id']}/compilation").json()
    assert latest["summary"] == recompiled["summary"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ReferenceCompilation)) == rows
    assert _writes() == before


def test_editing_the_convention_makes_its_interpretation_stale(client, monkeypatch):
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg("england"))
    convention = _convention(client, "england")
    interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec("england")["interpretation"]).json()
    client.patch(f"{API}/conventions/{convention['id']}", json={"expected_version": 2, "reason": "narrower",
                                                                "convention": {**spec("england")["convention"], "applies_when": "cricket reports"}})
    listed = client.get(f"{API}/conventions/{convention['id']}/interpretations").json()[0]
    assert listed["state"] == "stale" and "changed" in listed["stale_reason"] or "draft" in listed["stale_reason"]
    assert client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "x"}).status_code == 409
    assert client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).status_code == 409


def test_a_reviewer_edit_is_a_new_version_proposed_by_the_reviewer_and_undo_restores(client):
    convention = _convention(client, "england")
    interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec("england")["interpretation"]).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
    body = {**spec("england")["interpretation"], "summary": "narrower"}
    revised = client.patch(f"{API}/interpretations/{interpretation['id']}", json={"expected_version": 2, "body": body, "reason": "edit"}).json()
    assert (revised["version"], revised["status"], revised["body"]["summary"]) == (3, "proposed", "narrower")
    assert client.patch(f"{API}/interpretations/{interpretation['id']}", json={"expected_version": 2, "body": body, "reason": "stale"}).status_code == 409
    undone = client.post(f"{API}/interpretations/{interpretation['id']}/revert", json={"expected_version": 3, "reason": "undo"}).json()
    assert (undone["status"], undone["body"]["summary"]) == ("approved", spec("england")["interpretation"]["summary"])
    actions = [v["action"] for v in client.get(f"{API}/interpretations/{interpretation['id']}/versions").json()]
    assert actions == ["created", "approved", "revised", "reverted"]


# ---- the compiler agent ------------------------------------------------------------------------

class _Parsed:
    def __init__(self, body):
        self.output_parsed = body


class _FakeClient:
    """Stands in for the provider; returns given drafts in turn and records what it was sent."""

    def __init__(self, *bodies):
        self.bodies, self.calls = list(bodies), []
        self.responses = self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return _Parsed(self.bodies.pop(0))


def test_the_agent_gets_one_grounding_retry_and_its_proposal_is_marked_as_agent_output(monkeypatch):
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    item = spec("mammotab-los-angeles")
    good = InterpretationBody.model_validate(item["interpretation"])
    bad = good.model_copy(deep=True)
    bad.applies_when[0].clause = "every baseball table"
    client = _FakeClient(bad, good)
    body, provenance = compiler.propose(load_case(item["case_id"]), item["convention"], convention_text(item["convention"]), client)
    assert body == good and provenance == {"kind": "agent", "model": "test-model", "prompt_version": compiler.PROMPT_VERSION,
                                       "relations_checked": False, "unsupported": []}  # no KG given: relations not checked
    assert "not verbatim" in client.calls[1]["input"][-1]["content"]
    sent = json.dumps(client.calls[0]["input"])
    assert "gold" not in sent.lower() and "grasp" not in sent.lower()  # a label-free profile, no source names


def test_without_a_configured_provider_the_agent_is_unavailable_and_says_so(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "openai_api_key", None)
    status = client.get(f"{API}/compiler").json()
    assert status["available"] is False and "reviewer can still write" in status["reason"]
    convention = _convention(client, "england")
    assert client.post(f"{API}/conventions/{convention['id']}/interpretations/propose", json={}).status_code == 503


class _RejectingFirst(_FakeClient):
    """The provider's first answer parses as JSON but fails the body's cross-field validation."""

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            InterpretationBody.model_validate({**spec("biodivtab-actinobacteria")["interpretation"], "target": {
                "description": "x", "constraints": [{"properties": ["P105"], "compare": "entity", "value": {"source": "field", "field": "surface", "parse": "entity", "map": []}}]}})
        return _Parsed(self.bodies.pop(0))


def test_a_validator_rejection_is_fed_back_once_not_repaired(monkeypatch):
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    item = spec("biodivtab-actinobacteria")
    good = InterpretationBody.model_validate(item["interpretation"])
    client = _RejectingFirst(good)
    body, _ = compiler.propose(load_case(item["case_id"]), item["convention"], convention_text(item["convention"]), client)
    assert body == good and len(client.calls) == 2
    assert "rejected by the validator" in client.calls[1]["input"][-1]["content"] and "maps its values to entities" in client.calls[1]["input"][-1]["content"]
