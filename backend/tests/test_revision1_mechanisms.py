"""Revision 1 of the EuroVis evaluation (evaluation/eurovis/revision1): the three corrected mechanisms.

- Wikidata labels: English, then the language-independent "mul" label (an English-only request dropped items such as
  The Prestige as "not in Wikidata").
- Candidate recovery (decision 307): ONE bounded pass, only for a grounded referent name P2b reported missing; abstentions
  say why (candidate missing, not represented, ambiguous, insufficient evidence, uncertain).
- Repair actions (decision 306): keep / set_entity / set_nil / withhold; a NIL proposal only under the convention's own
  unlink rule (human authority, verbatim clause) and a verified non-referential finding.
- Challenge routing (decision 308): the failure source from the concern, the reviewer's expectation and the pinned
  trace; P3 only for a semantic boundary.
Scripted providers and a Wikidata stand-in: no network, no key.
"""

from types import SimpleNamespace

import httpx
import pytest
from test_contextual_inference import (
    HARDEN,
    HE,
    HE_BODY,
    KG,
    MONEY_CASE,
    TRUMP,
    USD,
    Scripted,
    _money_setup,
    by_id,
    quote,
)
from test_convention_compilation import API

from app.reference_planner import contextual
from app.reference_planner.compilation import evaluate
from app.reference_planner.contextual import (
    Candidate,
    CandidateChoice,
    ChoiceBatch,
    ContextualResult,
    grounding_of,
    title_alias,
)
from app.reference_planner.interpretation import InterpretationBody, unlink_rule
from app.reference_planner.interpretations import contextual_stage, convention_text
from app.reference_planner.kg import WikidataKG
from app.reference_planner.refinement import diagnose_one
from app.reference_planner.schemas import Label


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(contextual, "_CACHE", {})


TRUMP_OCCURRENCE = next(o for o in HE.occurrences if o.id == "reddit:comment:dsitmn5:4")  # title: "Trump breaks with American tradition…"


# ---- Wikidata labels -------------------------------------------------------------------------------------

def test_an_item_whose_english_name_is_only_its_mul_label_is_verified_with_that_label():
    def answer(request: httpx.Request) -> httpx.Response:
        assert "mul" in request.url.params["languages"].split("|")
        return httpx.Response(200, json={"entities": {
            "Q46551": {"labels": {"mul": {"value": "The Prestige"}}, "descriptions": {"en": {"value": "2006 film directed by Christopher Nolan"}}, "claims": {}},
            "Q1": {"labels": {"en": {"value": "universe"}, "mul": {"value": "Universe"}}, "descriptions": {}, "claims": {}}}})

    facts = WikidataKG(httpx.Client(transport=httpx.MockTransport(answer))).facts(["Q46551", "Q1"], ["P31"])
    assert facts["Q46551"]["label"] == "The Prestige" and facts["Q1"]["label"] == "universe"  # English first, then mul


# ---- candidate recovery ----------------------------------------------------------------------------------

def test_a_referent_name_is_grounded_only_when_the_source_writes_it_or_a_hint_it_expands():
    assert grounding_of("Trump", TRUMP_OCCURRENCE, []) == "verbatim in the source"
    assert grounding_of("Donald Trump", TRUMP_OCCURRENCE, ["Trump"]).startswith("a fuller form of “Trump”")
    assert grounding_of("Donald Trump", TRUMP_OCCURRENCE, []) == ""  # not written, no grounded hint
    assert grounding_of("Barack Obama", TRUMP_OCCURRENCE, ["Trump"]) == ""  # does not contain the hint
    assert title_alias(TRUMP_OCCURRENCE, "Donald Trump", ["Trump"]) == "Trump"


class TwoRounds(Scripted):
    """Scripted, with a second script for the recovery pass's one re-ask."""

    def __init__(self, readings, choices, again):
        super().__init__(readings, choices)
        self.again, self.rounds = again, 0

    def select(self, request, keys):
        self.requests.append(("select", request))
        script = self.choices if self.rounds == 0 else self.again
        self.rounds += 1
        return ChoiceBatch(choices=[CandidateChoice(occurrence_id=oid, **script[oid]) for oid in keys if oid in script])


def _he(choices, again=None, searches=None, name_hint="Trump"):
    contextual._CACHE.clear()  # each call scripts new answers for the same content
    body = InterpretationBody.model_validate(HE_BODY)
    o = TRUMP_OCCURRENCE
    readings = {o.id: {"applicability": "applies", "contextual_meaning": "the president in the title", "evidence": [o.document_title.strip()[:25]],
                       "intended_target_description": "the US president", "retrieval_hints": {"names": [name_hint]}}}
    kg = KG(searches or {"trump": [HARDEN], "donald trump": [TRUMP]})
    provider = TwoRounds(readings, {o.id: choices}, {o.id: again} if again else {})
    convention = {"statement": "A personal pronoun “he” links to the person it refers to in the comment or its thread; when the referent cannot be established, leave it unlinked.",
                  "applies_when": "the pronoun he", "granularity": "the person (a human)", "authority": "", "exceptions": ""}
    results, run = contextual_stage("reddit-el-he", convention, body, kg, provider, "", requested=True)
    result = evaluate(HE, "c", convention_text(convention), body, kg, [], contextual=results, contextual_run=run)
    return results[o.id], run, kg, provider, by_id(result, o.id)


def test_recovery_runs_once_for_a_grounded_missing_referent_and_the_re_ask_can_select_it():
    missing = {"decision": "candidate_missing", "missing_referent_name": "Donald Trump", "reason": "Trump is not a candidate"}
    found = {"decision": "select", "entity_id": TRUMP, "evidence": [TRUMP_OCCURRENCE.document_title.strip()[:25]], "reason": "the title names him"}
    result, run, kg, provider, assessment = _he(missing, found)
    assert result.selection == "selected" and result.selected == TRUMP and result.recovered
    assert [c.sources for c in result.candidates if c.id == TRUMP] == [["recovery"]]
    assert kg.search_calls.count("Donald Trump") == 1 and provider.rounds == 2  # one search of the name, one re-ask
    assert run.recovery_runs == 1 and run.recovered == 1 and result.recovery[0].startswith("trigger: candidate missing")
    assert assessment.action == "set_entity" and assessment.proposal.id == TRUMP and assessment.eligibility.status == "eligible"


def test_recovery_does_not_run_for_an_ungrounded_or_unnamed_referent_and_the_abstention_says_why():
    ungrounded, _, kg, provider, assessment = _he({"decision": "candidate_missing", "missing_referent_name": "Barack Obama", "reason": "x"})
    assert ungrounded.recovery == [] and provider.rounds == 1 and "Barack Obama" not in kg.search_calls
    assert ungrounded.abstention() == "candidate_missing" and assessment.action == "withhold" and assessment.abstention == "candidate_missing"
    unnamed, _, _, provider, assessment = _he({"decision": "candidate_missing", "missing_referent_name": "", "reason": "an unnamed group"})
    assert unnamed.recovery == [] and provider.rounds == 1 and unnamed.abstention() == "not_represented" and assessment.abstention == "not_represented"
    ambiguous, *_ = _he({"decision": "ambiguous", "reason": "two"})
    assert ambiguous.abstention() == "ambiguous"


def test_a_recovery_search_that_adds_nothing_verified_leaves_the_abstention_and_asks_no_more():
    result, run, kg, provider, _ = _he({"decision": "candidate_missing", "missing_referent_name": "Donald Trump", "reason": "x"},
                                       searches={"trump": [HARDEN], "donald trump": []})
    assert provider.rounds == 1 and result.selection == "candidate_missing" and run.recovery_runs == 1 and run.recovered == 0
    assert result.recovery[-1] == "no new verified candidate: the abstention stands"


# ---- repair actions and NIL ------------------------------------------------------------------------------

NIL_CONVENTION = {"statement": "A personal pronoun “he” links to the person it refers to. When it refers to no one, it stays unlinked.",
                  "applies_when": "the pronoun he", "granularity": "the person", "authority": "", "exceptions": ""}


def _nil_run(authority: str, readings_for):
    body = InterpretationBody.model_validate({**HE_BODY, "semantic_requirements": [
        {"text": "a he that refers to no one carries no link", "kind": "unlink", "clause": "When it refers to no one, it stays unlinked", "authority": authority}]})
    linked = [o for o in HE.occurrences if HE.current(o).kind == "entity"][:3]
    kg = KG()
    provider = Scripted(readings_for(linked))
    results, run = contextual_stage("reddit-el-he", NIL_CONVENTION, body, kg, provider, "", requested=True)
    return evaluate(HE, "c", convention_text(NIL_CONVENTION), body, kg, [], contextual=results, contextual_run=run), linked, body


def _words(o, n=3):
    return " ".join(o.context["left"].split()[-n:])


def test_a_nil_proposal_needs_the_conventions_own_unlink_rule_and_a_verified_non_referential_finding():
    def readings(linked):
        first, second, third = linked
        return {first.id: {"applicability": "non_referential", "contextual_meaning": "part of a quoted phrase", "evidence": [_words(first)]},
                second.id: {"applicability": "uncertain", "uncertainty_reason": "the referent cannot be established"},
                third.id: {"applicability": "non_referential", "contextual_meaning": "x", "evidence": ["not in the source at all"]}}

    result, (first, second, third), body = _nil_run("human", readings)
    assert unlink_rule(body, convention_text(NIL_CONVENTION)) is not None
    nil = by_id(result, first.id)
    assert nil.action == "set_nil" and nil.proposal.kind == "nil" and nil.eligibility.status == "eligible"
    assert [(o.kind, o.status) for o in nil.obligations] == [("unlink", "passed")]
    draft = next(d for d in result.drafts if d.label.kind == "nil")
    assert draft.scope.occurrence_ids == [first.id] and "no link" in draft.rationale
    assert next(o for o in result.plan.outcomes if o.occurrence_id == first.id).proposed.kind == "nil"
    assert result.precedence["preserved"] and result.summary["actions"]["set_nil"] == 1
    # "The referent cannot be established" withholds; an unverified non-referential finding is uncertain: neither unlinks.
    assert by_id(result, second.id).action == "withhold" and by_id(result, second.id).proposal is None
    assert by_id(result, third.id).contextual.status == "uncertain" and by_id(result, third.id).action == "withhold"


def test_an_agent_inferred_unlink_rule_never_removes_a_link():
    def readings(linked):
        return {linked[0].id: {"applicability": "non_referential", "contextual_meaning": "part of a phrase", "evidence": [_words(linked[0])]}}

    result, (first, *_), body = _nil_run("agent", readings)
    assert unlink_rule(body, convention_text(NIL_CONVENTION)) is None
    kept = by_id(result, first.id)
    # Decision 309: "not governed here" is its own action, outside_scope (the link stays); it was folded into "keep" before.
    assert kept.action == "outside_scope" and kept.proposal is None and kept.eligibility.status == "not_applicable"
    assert "no unlink rule" in kept.eligibility.reasons[0] and not any(d.label.kind == "nil" for d in result.drafts)


# ---- challenge routing -----------------------------------------------------------------------------------

def _trace(status="applies", selection="selected", selected="Q1", candidates=("Q1", "Q2"), missing=""):
    ctx = ContextualResult(occurrence_id="o", status=status, selection=selection, selected=selected if selection == "selected" else None,
                           candidates=[Candidate(id=c, label=c) for c in candidates], missing_name=missing)
    return SimpleNamespace(contextual=ctx)


ENTITY = lambda qid: Label(kind="entity", id=qid)  # noqa: E731


def test_the_routing_table_names_the_failure_source_and_reserves_p3_for_semantic_boundaries():
    plain = SimpleNamespace(contextual=None)
    cases = [
        ("misread_intent", None, _trace(), False, False, "intent_misinterpretation"),
        ("insufficient_evidence", None, _trace(), False, False, "insufficient_evidence"),
        ("outside_scope", None, _trace(), False, False, "semantic_applicability"),
        ("wrong_target", Label(kind="nil"), _trace(status="does_not_apply", selection="not_run"), True, False, "intent_misinterpretation"),
        ("wrong_target", Label(kind="nil"), _trace(), True, True, "semantic_applicability"),
        ("wrong_target", None, plain, False, False, "semantic_applicability"),
        ("wrong_target", ENTITY("Q309"), _trace(status="does_not_apply", selection="not_run"), False, False, "semantic_applicability"),
        ("wrong_target", ENTITY("Q309"), _trace(status="uncertain", selection="not_run"), False, False, "insufficient_evidence"),
        ("wrong_target", None, _trace(selection="candidate_missing", missing="The Prestige"), False, False, "retrieval"),
        # decision 318: the expected entity was a verified candidate and the selection read the occurrence otherwise: a semantic
        # boundary (P3 decides whether a condition is missing), no longer a per-occurrence selection error
        ("wrong_target", ENTITY("Q2"), _trace(), False, False, "semantic_applicability"),
        ("wrong_target", ENTITY("Q2"), _trace(selection="candidate_missing"), False, False, "semantic_applicability"),
        ("wrong_target", ENTITY("Q9"), _trace(selection="candidate_missing"), False, False, "retrieval"),
        ("wrong_target", ENTITY("Q9"), _trace(), False, False, "retrieval"),
        ("wrong_target", Label(kind="missing", description="an unnamed group"), _trace(), False, False, "retrieval"),
        ("wrong_target", None, _trace(selection="ambiguous"), False, False, "insufficient_evidence"),
        ("wrong_target", ENTITY("Q2"), _trace(selection="ambiguous"), False, False, "incorrect_target"),
        ("wrong_target", None, _trace(), False, False, "incorrect_target"),
    ]
    for kind, expected, assessment, stated, in_reading, source in cases:
        assert diagnose_one(kind, expected, assessment, stated, in_reading)[0] == source, (kind, expected, source)


def test_p3_is_refused_through_the_api_when_the_failure_is_not_a_semantic_boundary(client, monkeypatch):
    first = MONEY_CASE.occurrences[0].id
    provider = Scripted({first: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(first)], "retrieval_hints": {"names": ["United States dollar"]}}},
                        {first: {"decision": "select", "entity_id": USD, "evidence": [quote(first)], "reason": "spent"}})
    interpretation = _money_setup(client, monkeypatch, KG({"united states dollar": [USD]}), provider)
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    challenge = client.post(f"{API}/interpretations/{interpretation['id']}/challenges",
                            json={"kind": "wrong_target", "occurrence_ids": [first], "feedback": "another currency", "compilation_id": compiled["id"]}).json()
    suggested = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
    assert suggested["diagnosis"]["source"] == "incorrect_target" and suggested["diagnosis"]["route"] == "target_correction"
    assert not suggested["diagnosis"]["p3_warranted"]
    refused = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={})
    assert refused.status_code == 409 and "Not a semantic refinement" in refused.json()["detail"]
    # The same occurrence, challenged as "should carry no link": a semantic boundary, routed to P3.
    nil = client.post(f"{API}/interpretations/{interpretation['id']}/challenges",
                      json={"kind": "wrong_target", "occurrence_ids": [first], "feedback": "money in general", "compilation_id": compiled["id"],
                            "expected": {"kind": "nil"}}).json()
    assert nil["expected"]["kind"] == "nil"
    assert client.get(f"{API}/challenges/{nil['id']}/suggestions").json()["diagnosis"]["source"] == "semantic_applicability"
    misread = client.post(f"{API}/interpretations/{interpretation['id']}/challenges",
                          json={"kind": "misread_intent", "occurrence_ids": [first], "feedback": "you misread me", "compilation_id": compiled["id"]}).json()
    routed = client.get(f"{API}/challenges/{misread['id']}/suggestions").json()
    assert routed["diagnosis"]["route"] == "intent_review" and client.post(f"{API}/challenges/{misread['id']}/agent-revision", json={}).status_code == 409
