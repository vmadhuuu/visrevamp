"""Decision 318: refinement eligibility, no-op challenges, candidate diagnosis, execution failures, preview causes.

- A wrong-target challenge whose expected outcome the plan already produces is `no_discrepancy`: nothing to repair or refine.
- An expected entity that was among the verified candidates and that the selection read past is a semantic boundary, so
  P3 is reachable for an expected ENTITY, not only for NIL; an expected entity outside the candidates stays retrieval.
- An expected NIL where the reading already holds the unlink rule and the occurrence was withheld only because its
  quotation could not be verified is `execution` (the condition exists; its execution failed), never P3.
- P3's answer says whether the condition was missing (a refinement) or already in the reading (no generalization).
- Every previewed change carries its cause: an added requirement, a re-read, a re-selection, or the planner.
Development cases and scripted providers only (reddit-el-money); no held-out population, no network, no key.
"""

from types import SimpleNamespace

import pytest
from test_contextual_inference import KG, MONEY_CASE, USD, Scripted, _money_setup, quote
from test_convention_compilation import API
from test_refinement import _p3

from app.reference_planner import contextual
from app.reference_planner.contextual import Candidate, ContextualResult
from app.reference_planner.refinement import actions_for, change_cause, diagnose_one, planned_label
from app.reference_planner.schemas import Label

ENTITY = lambda qid: Label(kind="entity", id=qid)  # noqa: E731


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(contextual, "_CACHE", {})


def _assessment(action="withhold", current=None, proposal=None, **ctx):
    trace = ContextualResult(occurrence_id="o", **({"status": "applies", "selection": "selected", "selected": "Q1",
                                                    "candidates": [Candidate(id="Q1", label="a"), Candidate(id="Q2", label="b")]} | ctx))
    return SimpleNamespace(contextual=trace, action=action, current=current or Label(kind="entity", id="Q7"), proposal=proposal)


# ---- diagnosis ---------------------------------------------------------------------------------------------------

def test_a_challenge_whose_expected_outcome_the_plan_already_gives_is_no_discrepancy():
    proposing = _assessment(action="set_entity", proposal=ENTITY("Q1"))
    assert diagnose_one("wrong_target", ENTITY("Q1"), proposing, False, False, "set_entity")[0] == "no_discrepancy"
    unlinking = _assessment(action="set_nil")
    assert diagnose_one("wrong_target", Label(kind="nil"), unlinking, True, True, "set_nil")[0] == "no_discrepancy"
    keeping = _assessment(action="keep", current=ENTITY("Q1"))
    assert diagnose_one("wrong_target", None, keeping, False, False, "keep_existing")[0] == "no_discrepancy"
    # a different expectation is still a discrepancy
    assert diagnose_one("wrong_target", ENTITY("Q2"), proposing, False, False, "set_entity")[0] != "no_discrepancy"
    # an incomplete trace (no planned action) is never taken for agreement
    assert planned_label(SimpleNamespace(contextual=None)) is None


def test_an_expected_entity_among_the_verified_candidates_is_a_semantic_boundary_not_retrieval_or_a_selection_error():
    passed_over = _assessment(action="set_entity", proposal=ENTITY("Q1"))  # selected Q1, expected Q2, both verified candidates
    assert diagnose_one("wrong_target", ENTITY("Q2"), passed_over, False, False, "set_entity")[0] == "semantic_applicability"
    rejected_all = _assessment(selection="candidate_missing", selected=None)  # "a particular thread, not the concept": Q2 was there
    source, basis = diagnose_one("wrong_target", ENTITY("Q2"), rejected_all, False, False, "set_entity")
    assert source == "semantic_applicability" and "Q2 was among the 2 verified candidates" in basis
    # an entity retrieval never found is still a retrieval failure
    assert diagnose_one("wrong_target", ENTITY("Q9"), rejected_all, False, False, "set_entity")[0] == "retrieval"
    # an abstention between candidates stays a per-occurrence choice
    ambiguous = _assessment(selection="ambiguous", selected=None)
    assert diagnose_one("wrong_target", ENTITY("Q2"), ambiguous, False, False, "set_entity")[0] == "incorrect_target"


def test_an_existing_unlink_condition_that_failed_its_evidence_check_is_execution_not_a_missing_condition():
    ungrounded = _assessment(status="uncertain", selection="not_run", selected=None, candidates=[], unverified_evidence=1,
                             uncertainty_reason="no verifiable source evidence: 1 quotation(s) were not in the source")
    source, basis = diagnose_one("wrong_target", Label(kind="nil"), ungrounded, True, True, "set_nil")
    assert source == "execution" and "already holds the unlink rule" in basis
    # without the unlink rule in the reading, the same occurrence names a missing condition (or a misread convention)
    assert diagnose_one("wrong_target", Label(kind="nil"), ungrounded, False, False, "set_nil")[0] == "semantic_applicability"
    assert diagnose_one("wrong_target", Label(kind="nil"), ungrounded, True, False, "set_nil")[0] == "intent_misinterpretation"
    # an uncertain reading with nothing dropped is not an execution failure
    unsettled = _assessment(status="uncertain", selection="not_run", selected=None, candidates=[])
    assert diagnose_one("wrong_target", Label(kind="nil"), unsettled, True, True, "set_nil")[0] == "semantic_applicability"


def test_every_new_source_is_actionable_and_no_discrepancy_offers_nothing_to_change():
    nil, entity, keep = (SimpleNamespace(expected_action=a) for a in ("set_nil", "set_entity", "keep_existing"))
    assert actions_for(["no_discrepancy"], entity) == ["unresolved"] and actions_for(["no_discrepancy"], nil) == ["unresolved"]
    assert actions_for(["execution"], nil) == ["nil_correction", "target_correction"]
    assert actions_for(["semantic_applicability"], entity) == ["agent_revision", "exception", "target_correction"]
    assert actions_for(["semantic_applicability"], keep) == ["agent_revision", "exception", "target_correction"]


# ---- preview causes ------------------------------------------------------------------------------------------------

def test_a_previewed_change_names_its_cause():
    base = ContextualResult(occurrence_id="o", status="applies", selection="selected", selected="Q1", key="k1")
    checked = base.model_copy(update={"status": "non_referential", "checks": [{"outcome": "fails"}]})
    reread = base.model_copy(update={"status": "does_not_apply", "key": "k2"})
    reselected = base.model_copy(update={"selected": "Q2", "key": "k2"})
    wrap = lambda c: SimpleNamespace(contextual=c)  # noqa: E731
    assert change_cause(wrap(base), wrap(checked)) == "added_requirement"
    assert change_cause(wrap(base), wrap(reread)) == "reread"
    assert change_cause(wrap(base), wrap(reselected)) == "reselection"
    assert change_cause(wrap(base), wrap(base)) == "planner" and change_cause(wrap(None), wrap(base)) == "planner"


# ---- through the API (development case reddit-el-money) ------------------------------------------------------------

def _compiled(client, monkeypatch, select):
    first = MONEY_CASE.occurrences[0].id
    provider = Scripted({first: {"applicability": "applies", "contextual_meaning": "money spent", "evidence": [quote(first)],
                                 "retrieval_hints": {"names": ["United States dollar"]}}}, {first: select | {"evidence": [quote(first)]}})
    interpretation = _money_setup(client, monkeypatch, KG({"united states dollar": [USD]}), provider)
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    return first, interpretation, compiled


def _challenge(client, interpretation, compiled, oid, **expectation):
    made = client.post(f"{API}/interpretations/{interpretation['id']}/challenges", json={
        "kind": "wrong_target", "occurrence_ids": [oid], "feedback": "the currency is meant here", "compilation_id": compiled["id"], **expectation})
    assert made.status_code == 201, made.text
    return made.json()


def test_an_expected_entity_the_selection_saw_and_rejected_reaches_p3_which_says_whether_a_condition_is_missing(client, monkeypatch):
    from app.reference_planner.refinement import RefinementProposal

    oid, interpretation, compiled = _compiled(client, monkeypatch, {"decision": "candidate_missing", "reason": "a particular sum, not the currency"})
    trace = next(a for a in compiled["assessments"] if a["occurrence_id"] == oid)["contextual"]
    assert trace["selection"] == "candidate_missing" and USD in [c["id"] for c in trace["candidates"]]
    made = _challenge(client, interpretation, compiled, oid, expected_action="set_entity", expected={"kind": "entity", "id": USD})
    diagnosis = client.get(f"{API}/challenges/{made['id']}/suggestions").json()["diagnosis"]
    assert diagnosis["source"] == "semantic_applicability" and diagnosis["p3_warranted"]
    assert diagnosis["actions"][0] == "agent_revision" and "target_correction" in diagnosis["actions"]
    _p3(monkeypatch, RefinementProposal(outcome="no_generalization", why_included="it names money spent", body=None,
                                         distinction="the reading already links money spent to the currency; the selection misapplied it"))
    reply = client.post(f"{API}/challenges/{made['id']}/agent-revision", json={})
    assert reply.status_code == 200 and reply.json()["kind"] == "no_generalization" and reply.json()["failure"] == "existing_condition"


def test_a_no_op_challenge_is_reported_and_never_sent_to_p3(client, monkeypatch):
    oid, interpretation, compiled = _compiled(client, monkeypatch, {"decision": "select", "entity_id": USD, "reason": "spent"})
    planned = next(a for a in compiled["assessments"] if a["occurrence_id"] == oid)
    expected = {"kind": "entity", "id": USD} if planned["action"] == "set_entity" else None
    if expected is None:  # the plan keeps the current annotation: expecting it kept is the no-op
        made = _challenge(client, interpretation, compiled, oid, expected_action="keep_existing")
    else:
        made = _challenge(client, interpretation, compiled, oid, expected_action="set_entity", expected=expected)
    diagnosis = client.get(f"{API}/challenges/{made['id']}/suggestions").json()["diagnosis"]
    assert diagnosis["source"] == "no_discrepancy" and diagnosis["actions"] == ["unresolved"] and not diagnosis["p3_warranted"]
    assert client.post(f"{API}/challenges/{made['id']}/agent-revision", json={}).status_code == 409


# ---- re-inference control -----------------------------------------------------------------------------------------

def test_the_re_inference_control_salt_changes_keys_only_when_set(monkeypatch):
    from app.core.config import get_settings
    from app.reference_planner.contextual import _digest, _salt

    get_settings.cache_clear()
    monkeypatch.delenv("REFERENCE_CONTEXTUAL_SALT", raising=False)
    assert _salt() == {}  # default: every recorded key replays unchanged
    plain = _digest({**_salt(), "x": 1})
    assert plain == _digest({"x": 1})
    monkeypatch.setenv("REFERENCE_CONTEXTUAL_SALT", "control-1")
    get_settings.cache_clear()
    try:
        assert _salt() == {"control_salt": "control-1"} and _digest({**_salt(), "x": 1}) != plain
    finally:
        monkeypatch.delenv("REFERENCE_CONTEXTUAL_SALT", raising=False)
        get_settings.cache_clear()


# ---- explicit convention targets in candidate sets -----------------------------------------------------------------

def test_a_contextual_target_names_its_explicit_entities_as_candidates_and_a_deterministic_one_does_not():
    from app.reference_planner.interpretation import InterpretationBody
    from app.reference_planner.interpretations import explicit_targets

    contextual_body = InterpretationBody.model_validate({
        "summary": "workers", "applies_when": [{"field": "surface", "op": "in", "values": ["workers"], "clause": "the word workers"}], "outside_scope": [], "exceptions": [], "abstain_when": "", "assumptions": [], "semantic_requirements": [],
        "target": {"description": "otherwise the general concept worker (Wikidata Q327055)", "entity": None, "instance_of": [], "constraints": [],
                   "contextual": True, "clause": "the specific entity … otherwise the general concept worker (Wikidata Q327055)."}})
    text = "“workers” links to … otherwise the general concept worker (Wikidata Q327055). When it does not refer to anything it stays unlinked."
    assert explicit_targets(text, contextual_body) == ["Q327055"]
    assert explicit_targets("plain words, no ids", contextual_body.model_copy(update={"target": contextual_body.target.model_copy(
        update={"description": "the general idea", "clause": "the general idea"})})) == []
    fixed = contextual_body.model_copy(update={"target": contextual_body.target.model_copy(update={"entity": {"id": "Q327055", "label": "worker"}, "contextual": False})})
    assert explicit_targets(text, fixed) == []  # a deterministic target is resolved directly


def test_the_contextual_stage_passes_explicit_targets_to_retrieval_for_every_in_scope_occurrence(monkeypatch):
    from test_contextual_inference import money_body

    from app.reference_planner import interpretations
    from app.reference_planner.contextual import ContextualInference

    seen = {}

    def capture(self, occurrences, baselines, convention_ids):
        seen.update(convention_ids)
        return {}

    monkeypatch.setattr(ContextualInference, "run", capture)
    body = money_body()
    body = body.model_copy(update={"target": body.target.model_copy(update={"entity": None, "contextual": True, "constraints": [],
                                                                           "clause": "otherwise the general concept money (Wikidata Q1368)"})})
    convention = {"statement": "“money” links to … otherwise the general concept money (Wikidata Q1368).", "applies_when": "money", "granularity": "", "authority": "", "exceptions": ""}
    interpretations.contextual_stage("reddit-el-money", convention, body, KG({}), Scripted({}, {}), "", requested=True)
    assert seen and all("Q1368" in ids for ids in seen.values())


# ---- reproduction of earlier packages ------------------------------------------------------------------------------

def test_the_pre_318_switch_restores_the_earlier_routing_and_candidate_sets(monkeypatch):
    from app.core.config import get_settings
    from app.reference_planner.interpretation import InterpretationBody
    from app.reference_planner.interpretations import explicit_targets

    monkeypatch.setenv("REFERENCE_COMPAT_PRE_318", "1")
    get_settings.cache_clear()
    try:
        passed_over = _assessment(action="set_entity", proposal=ENTITY("Q1"))
        assert diagnose_one("wrong_target", ENTITY("Q2"), passed_over, False, False, "set_entity")[0] == "incorrect_target"
        assert diagnose_one("wrong_target", ENTITY("Q1"), passed_over, False, False, "set_entity")[0] != "no_discrepancy"
        rejected_all = _assessment(selection="candidate_missing", selected=None)
        assert diagnose_one("wrong_target", ENTITY("Q2"), rejected_all, False, False, "set_entity")[0] == "retrieval"
        ungrounded = _assessment(status="uncertain", selection="not_run", selected=None, candidates=[], unverified_evidence=1)
        assert diagnose_one("wrong_target", Label(kind="nil"), ungrounded, True, True, "set_nil")[0] == "semantic_applicability"
        body = InterpretationBody.model_validate({
            "summary": "w", "applies_when": [{"field": "surface", "op": "in", "values": ["w"], "clause": "w"}], "outside_scope": [], "exceptions": [],
            "abstain_when": "", "assumptions": [], "semantic_requirements": [],
            "target": {"description": "the general concept (Wikidata Q327055)", "entity": None, "instance_of": [], "constraints": [], "contextual": True, "clause": "(Wikidata Q327055)"}})
        assert explicit_targets("(Wikidata Q327055)", body) == []
    finally:
        monkeypatch.delenv("REFERENCE_COMPAT_PRE_318", raising=False)
        get_settings.cache_clear()
