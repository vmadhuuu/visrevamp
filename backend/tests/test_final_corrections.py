"""Final corrections (evaluation/eurovis/final-corrections, decision 309): the defects Revision 1 exposed.

- A challenge states what the reviewer expects (set an entity, set NIL, keep the current annotation, withhold), recorded
  with the challenge and used to route it.
- OUTSIDE_SCOPE is its own action and never implies NIL: a fix that only excludes an occurrence the reviewer expects
  unlinked is reported as NOT achieving that expectation (the "conversation history" failure), and a one-off NIL
  correction is offered; it stays a draft until authorized.
- Every diagnosis offers an actionable option (a wrong-entity challenge diagnosed as insufficient evidence offers withhold).
- Restricted text never reaches a provider that is not authorized for it.
Scripted providers and recorded fixtures only: no network, no key.
"""

import json

import pytest
from test_contextual_inference import KG, MONEY_CASE, USD, Scripted, _money_setup, quote
from test_convention_compilation import API
from test_refinement import _p3, _setup, _writes, spec

from app.reference_planner import contextual
from app.reference_planner.refinement import (
    ChallengeRequest,
    actions_for,
    diagnose_one,
    effective_label,
)
from app.reference_planner.schemas import Label

ENGLAND = "aida:1113:12"  # proposed Q47762 by the England convention; its current annotation is a link


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(contextual, "_CACHE", {})


def _challenge(client, ids, kind, occurrence_ids, feedback="", **expectation):
    response = client.post(f"{API}/interpretations/{ids['interpretation']}/challenges", json={
        "kind": kind, "occurrence_ids": occurrence_ids, "feedback": feedback, "compilation_id": ids["compilation"]["id"], **expectation})
    assert response.status_code == 201, response.text
    return response.json()


def _what_if(client, ids, challenge_id, *, body=None, decisions=()):
    return client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={
        **({"body": body} if body else {}), "decisions": list(decisions), "compilation_id": ids["compilation"]["id"], "challenge_id": challenge_id}).json()


# ---- 1, 2: the expectation is explicit, validated, recorded with provenance -------------------------------------

def test_an_expected_outcome_is_one_of_four_and_names_a_target_only_where_one_is_meant():
    assert ChallengeRequest(kind="wrong_target", occurrence_ids=["o"], expected_action="set_nil").expected == Label(kind="nil")
    assert ChallengeRequest(kind="wrong_target", occurrence_ids=["o"], expected=Label(kind="entity", id="Q1")).expected_action == "set_entity"
    assert ChallengeRequest(kind="wrong_target", occurrence_ids=["o"], expected=Label(kind="nil")).expected_action == "set_nil"
    for bad in ({"expected_action": "set_entity"}, {"expected_action": "keep_existing", "expected": {"kind": "nil"}},
                {"expected_action": "withhold", "expected": {"kind": "entity", "id": "Q1"}}, {"expected_action": "set_nil", "expected": {"kind": "entity", "id": "Q1"}}):
        with pytest.raises(ValueError):
            ChallengeRequest.model_validate({"kind": "wrong_target", "occurrence_ids": ["o"], **bad})


@pytest.mark.parametrize("expectation", [{"expected_action": "set_entity", "expected": {"kind": "entity", "id": "Q21", "title": "England"}},
                                         {"expected_action": "set_nil"}, {"expected_action": "keep_existing"}, {"expected_action": "withhold"}])
def test_each_expected_outcome_is_recorded_with_the_challenge_and_its_actor(client, monkeypatch, expectation):
    ids = _setup(client, monkeypatch, "england")
    made = _challenge(client, ids, "wrong_target", [ENGLAND], "the reviewer's reason", **expectation)
    stored = client.get(f"{API}/challenges/{made['id']}").json()
    assert stored["expected_action"] == expectation["expected_action"] and stored["feedback"] == "the reviewer's reason"
    assert (stored["expected"] or {}).get("kind") == {"set_entity": "entity", "set_nil": "nil"}.get(expectation["expected_action"])
    suggested = client.get(f"{API}/challenges/{made['id']}/suggestions").json()
    assert suggested["diagnosis"]["expected_action"] == expectation["expected_action"]
    assert suggested["diagnosis"]["actions"], "every diagnosis offers at least one action"


def test_an_invalid_expectation_is_refused_by_the_api_and_records_nothing(client, monkeypatch):
    ids = _setup(client, monkeypatch, "england")
    before = _writes()
    response = client.post(f"{API}/interpretations/{ids['interpretation']}/challenges", json={
        "kind": "wrong_target", "occurrence_ids": [ENGLAND], "compilation_id": ids["compilation"]["id"], "expected_action": "set_entity"})
    assert response.status_code == 422 and _writes() == before


# ---- 3, 4, 7: NIL versus scope exclusion (the "conversation history" failure) -----------------------------------

def test_a_refinement_that_only_excludes_an_occurrence_expected_unlinked_is_flagged_and_never_counts_as_addressing_it(client, monkeypatch):
    from app.reference_planner.interpretation import InterpretationBody, Predicate
    from app.reference_planner.refinement import RefinementProposal

    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "wrong_target", [ENGLAND], "this mention refers to nothing", expected_action="set_nil")
    suggested = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
    assert suggested["diagnosis"]["actions"][0] == "nil_correction" and suggested["diagnosis"]["p3_warranted"]
    kinds = [o["kind"] for o in suggested["options"]]
    assert {"nil_correction", "exception", "target_correction"} <= set(kinds)
    # P3 answers with a scope restriction: it excludes the occurrence (OUTSIDE_SCOPE), which keeps the link.
    revised = InterpretationBody.model_validate(spec("england")["interpretation"])
    revised.outside_scope.append(Predicate(field="before", op="ends_with", values=["in"], clause="A dateline place name stays the country"))
    fake = _p3(monkeypatch, RefinementProposal(outcome="refinement", distinction="a dateline place is not governed", body=revised, rationale="narrow"))
    option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={}).json()
    assert option["kind"] == "agent_revision" and option["preview"]["complete"]
    sent = json.loads(fake.calls[0]["input"][1]["content"])
    assert sent["challenge"]["reviewer_expected_outcome"]["action"] == "set_nil"  # P3 is told what the reviewer expects
    after = next(d["after"] for d in option["preview"]["diffs"] if d["occurrence_id"] == ENGLAND)
    assert after["action"] == "outside_scope"
    row = option["expectation"]["occurrences"][0]
    assert option["expectation"]["status"] == "incomplete" and row["achieved"] is False and row["effective"]["kind"] == "entity"
    assert "keeps the link" in row["detail"]
    assert option["constraints"]["addresses_counterexample"] is False and option["constraints"]["supported"] is False
    assert any("Does not achieve what you expected" in r for r in option["constraints"]["reasons"])
    # The exact exception is offered too, and is equally reported as not producing NIL.
    exception = next(o for o in suggested["options"] if o["kind"] == "exception")
    assert "never removes a link" in exception["note"]
    assert _what_if(client, ids, challenge["id"], body=exception["body"])["expectation"]["status"] == "incomplete"


def test_the_one_off_nil_correction_produces_nil_only_in_preview_until_authorized_and_the_authorized_plan_equals_it(client, monkeypatch):
    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "wrong_target", [ENGLAND], "refers to nothing", expected_action="set_nil")
    nil = next(o for o in client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"] if o["kind"] == "nil_correction")
    assert nil["decisions"][0]["label"] == {"kind": "nil", "id": None, "title": None, "description": None}
    before = _writes()
    preview = _what_if(client, ids, challenge["id"], decisions=nil["decisions"])
    assert preview["complete"] and preview["expectation"]["status"] == "achieves" and _writes() == before  # non-destructive
    previewed = {o["occurrence_id"]: effective_label(o) for o in preview["candidate_plan"]["outcomes"]}
    assert previewed[ENGLAND]["kind"] == "nil"
    # Authorization (as View 3 does it): the compiled proposal's drafts and the NIL correction, each saved explicitly; the
    # authorized plan then equals the preview, occurrence by occurrence.
    for draft in [*ids["compilation"]["drafts"], nil["decisions"][0]]:
        saved = client.post(f"{API}/cases/{ids['case']}/decisions", json={**draft, "actor": "reviewer"})
        assert saved.status_code == 201, saved.text
    authorized = {o["occurrence_id"]: effective_label(o) for o in client.get(f"{API}/cases/{ids['case']}/plan").json()["outcomes"]}
    assert authorized == previewed


def test_an_explicit_entity_expectation_on_a_table_is_offered_preset_and_checked(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    oid = "mammotab:SDQMMGHJ:13:3"
    dodgers = {"kind": "entity", "id": "Q334634", "title": "Los Angeles Dodgers"}
    challenge = _challenge(client, ids, "wrong_target", [oid], "this row is the Dodgers", expected_action="set_entity", expected=dodgers)
    options = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    correction = next(o for o in options if o["kind"] == "target_correction")
    assert correction["expected"]["id"] == "Q334634"
    decision = {"kind": "explicit_label", "label": dodgers, "scope": {"kind": "annotation", "occurrence_ids": [oid]}, "rationale": "the row"}
    assert _what_if(client, ids, challenge["id"], decisions=[decision])["expectation"]["status"] == "achieves"
    assert _what_if(client, ids, challenge["id"], decisions=[])["expectation"]["status"] == "incomplete"


# ---- 5, 6: every diagnosis is actionable; P3 only for semantic boundaries --------------------------------------

def test_a_wrong_entity_challenge_diagnosed_as_insufficient_evidence_offers_withhold(client, monkeypatch):
    first = MONEY_CASE.occurrences[0].id
    provider = Scripted({first: {"applicability": "uncertain", "contextual_meaning": "unclear which currency", "evidence": [quote(first)]}}, {})
    interpretation = _money_setup(client, monkeypatch, KG({"united states dollar": [USD]}), provider)
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    made = client.post(f"{API}/interpretations/{interpretation['id']}/challenges",
                       json={"kind": "wrong_target", "occurrence_ids": [first], "feedback": "not this one", "compilation_id": compiled["id"]}).json()
    suggested = client.get(f"{API}/challenges/{made['id']}/suggestions").json()
    assert suggested["diagnosis"]["source"] == "insufficient_evidence" and suggested["diagnosis"]["actions"] == ["withhold"]
    assert suggested["options"][0]["kind"] == "withhold" and suggested["options"][0]["routed"]
    assert client.post(f"{API}/challenges/{made['id']}/agent-revision", json={}).status_code == 409  # never P3


def test_stating_withhold_or_keep_routes_by_what_the_reviewer_expects():
    from types import SimpleNamespace

    from app.reference_planner.contextual import Candidate, ContextualResult

    ctx = ContextualResult(occurrence_id="o", status="applies", selection="selected", selected="Q2", candidates=[Candidate(id="Q1", label="a"), Candidate(id="Q2", label="b")])
    linked = SimpleNamespace(contextual=ctx, current=Label(kind="entity", id="Q1"))
    unlinked = SimpleNamespace(contextual=ctx, current=Label(kind="nil"))
    assert diagnose_one("wrong_target", None, linked, False, False, "withhold")[0] == "insufficient_evidence"
    # decision 318: keeping the current link, which was a verified candidate the selection passed over, is a target boundary
    assert diagnose_one("wrong_target", None, linked, False, False, "keep_existing")[0] == "semantic_applicability"
    assert diagnose_one("wrong_target", None, unlinked, False, False, "keep_existing")[0] == "semantic_applicability"  # keep "no link"
    assert diagnose_one("wrong_target", None, linked, False, False)[0] == "incorrect_target"  # not every wrong entity is semantic


def test_every_source_maps_to_an_action_and_an_expected_nil_adds_the_nil_correction():
    plain = type("C", (), {"expected_action": None})
    nil = type("C", (), {"expected_action": "set_nil"})
    entity = type("C", (), {"expected_action": "set_entity"})
    for source, first in [("semantic_applicability", "agent_revision"), ("incorrect_target", "target_correction"), ("retrieval", "contextual_reassessment"),
                          ("insufficient_evidence", "withhold"), ("intent_misinterpretation", "intent_review")]:
        assert actions_for([source], plain)[0] == first
    assert actions_for(["semantic_applicability"], nil) == ["nil_correction", "agent_revision", "exception"]
    assert actions_for(["intent_misinterpretation"], nil) == ["intent_review", "nil_correction"]
    assert "target_correction" in actions_for(["semantic_applicability"], entity)
    assert actions_for(["insufficient_evidence", "incorrect_target"], plain) == ["withhold", "target_correction"]


# ---- 10: restricted text ---------------------------------------------------------------------------------------

def test_restricted_text_is_never_sent_to_a_provider_the_dataset_does_not_authorize(client, monkeypatch):
    from test_convention_compilation import _FakeClient

    from app.reference_planner import compiler, refinement
    from app.reference_planner.refinement import RefinementProposal

    ids = _setup(client, monkeypatch, "england")  # AIDA (Reuters): restricted
    fake = _FakeClient(RefinementProposal(outcome="no_generalization", distinction="x", body=None))
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr(refinement, "provider_client", lambda: (fake, "test-model"))
    challenge = _challenge(client, ids, "wrong_target", [ENGLAND], "refers to nothing", expected_action="set_nil")
    refused = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={})
    assert refused.status_code == 503 and "not available for this dataset" in refused.json()["detail"]
    assert fake.calls == []  # nothing was sent
    # The non-AI fixes stay available: the NIL correction and the exact exception.
    kinds = {o["kind"] for o in client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]}
    assert {"nil_correction", "exception"} <= kinds
