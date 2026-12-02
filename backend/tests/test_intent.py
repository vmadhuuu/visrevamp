"""The reviewer's intent recovered from loose words (decision 304): checked against the population and the convention,
label-blind, cached, applied to the reading as requirements, asked about only where the words conflict with it, and
never a reason to block the interpretation. The provider is faked; nothing here calls a model."""

import json

import pytest

from app.reference_planner import compiler, intent
from app.reference_planner.cases import load_case
from app.reference_planner.intent import (
    FidelityAnswer,
    FidelityBatch,
    IntentAnswer,
    UsageKindAnswer,
    apply,
    checked,
    recover,
    request_for,
)
from app.reference_planner.interpretation import (
    InterpretationBody,
    SemanticRequirement,
    authority_of,
    binding,
)

API = "/api/reference-plans"
CASE = "reddit-el-country"
LOOSE = ("'a country' / 'the country' , 'that country' can be linked to a general entity called country. not to any particular country. "
         "if the thread mentions 'my country ' , 'our country'  etc, then link it to the specific country that's mentioned in the thread header.")


class _Parsed:
    def __init__(self, value):
        self.output_parsed = value


class _Fake:
    """Stands in for the provider: returns the given answers in turn and records what it was sent."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []
        self.responses = self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return _Parsed(self.answers.pop(0))


def _ids(case, *needles):
    """Occurrence ids whose text around the mention contains each needle, in order."""
    out = []
    for needle in needles:
        found = [o.id for o in case.occurrences
                 if needle.casefold() in " ".join(f"{o.context.get('left', '')} {o.surface} {o.context.get('right', '')}".split()).casefold()]
        assert found, needle
        out.append(found[0])
    return out


def _answer(case) -> IntentAnswer:
    generic = _ids(case, "a different country", "another country")
    mine = _ids(case, "my own country")
    this = _ids(case, "this country truly has", "this country income tax")
    the = _ids(case, "The country has made")
    return IntentAnswer(principle="Link each mention to the country it actually refers to; the general concept only when none is meant.", kinds=[
        UsageKindAnswer(name="“a different country”", description="no particular country", occurrence_ids=generic + ["not-an-occurrence"],
                        treatment="Link to the general country concept.", basis="stated", clause="'a country' / 'the country' , 'that country'"),
        UsageKindAnswer(name="“my own country”", description="the writer's country", occurrence_ids=mine + generic[:1],  # a duplicate: first kind wins
                        treatment="Link to the country the thread names.", basis="stated", clause="words the reviewer never wrote"),
        UsageKindAnswer(name="“this country”", description="the writer's country", occurrence_ids=this,
                        treatment="Link to the country the thread identifies.", basis="inferred", clause="ignored for an inferred usage"),
        UsageKindAnswer(name="“the country”", description="points back to a named country", occurrence_ids=the,
                        treatment="Link to the country named nearby.", basis="conflict", clause="'the country'",
                        literal_treatment="Link to the general country concept.", example_occurrence_id=the[0], example_quote="a quote from elsewhere"),
        UsageKindAnswer(name="“country”", description="a conflict without its literal reading", occurrence_ids=_ids(case, "choose country over party"),
                        treatment="Link to the country meant.", basis="conflict", clause="'a country'"),
    ])


def test_the_answer_is_checked_against_the_population_and_the_convention():
    case = load_case(CASE)
    result = checked(_answer(case), case, LOOSE, "test-model", case.occurrences)
    kinds = {k.name: k for k in result.kinds}
    ids = [i for k in result.kinds for i in k.occurrence_ids]
    assert "not-an-occurrence" not in ids and len(ids) == len(set(ids))  # unknown ids dropped; each occurrence once
    assert kinds["“a different country”"].basis == "stated" and kinds["“a different country”"].clause == "'a country' / 'the country' , 'that country'"
    assert kinds["“my own country”"].basis == "inferred" and kinds["“my own country”"].clause == ""  # a clause not in the text is not "your words"
    assert kinds["“this country”"].clause == ""
    assert kinds["“country”"].basis == "inferred" and kinds["“country”"].literal_requirement is None  # a conflict needs its literal reading
    the = kinds["“the country”"]
    assert the.basis == "conflict" and the.literal_requirement is not None
    # The example is the mention in its own source words, never the model's quotation.
    assert "The country has made" in the.quote and "elsewhere" not in the.quote
    assert the.requirement.origin == f"intent:conflict:{the.id}" and "rather than the literal wording" in the.requirement.text
    assert the.literal_requirement.origin == f"intent:literal:{the.id}" and the.literal_requirement.clause == "'the country'"
    assert result.principle_requirement.origin == "intent:principle" and result.total == len(case.occurrences)
    assert set(result.unassigned) == {o.id for o in case.occurrences} - set(ids)


def test_the_requirements_join_the_reading_and_a_conflict_starts_on_the_reviewers_words():
    """Decision 320: a conflict follows the reviewer's literal words unless they choose the intent (then "approved")."""
    case = load_case(CASE)
    result = checked(_answer(case), case, LOOSE, "test-model", case.occurrences)
    own = [SemanticRequirement(text=f"the reading's own requirement {i}", kind="target") for i in range(10)]
    body = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "surface", "op": "in", "values": ["country"]}],
                                              "target": {"description": "the country meant", "contextual": True}})
    body = body.model_copy(update={"semantic_requirements": own})
    applied = apply(body, result)
    origins = [r.origin for r in applied.semantic_requirements]
    assert len(origins) == 12 and origins[-len(result.kinds) - 1] == "intent:principle"  # the limit holds; the intent's come last, all of them
    assert origins[: 12 - len(result.kinds) - 1] == [""] * (12 - len(result.kinds) - 1)  # the reading's own are kept first, trimmed only to fit
    conflict = next(k for k in result.kinds if k.basis == "conflict")
    assert f"intent:literal:{conflict.id}" in origins and f"intent:conflict:{conflict.id}" not in origins  # the words by default
    literal = next(r for r in applied.semantic_requirements if r.origin == f"intent:literal:{conflict.id}")
    assert literal.authority == "human" and binding(literal, LOOSE)  # the words' requirement binds
    assert all(r.authority == "agent" and not binding(r, LOOSE) for r in applied.semantic_requirements
               if r.origin.startswith("intent:") and not r.origin.startswith("intent:literal"))  # the agent's interpretation only guides
    chosen = apply(applied, result, {conflict.id})  # re-applying replaces the earlier intent requirements
    assert sum(r.origin.startswith("intent:") for r in chosen.semantic_requirements) == len(result.kinds) + 1
    approved = next(r for r in chosen.semantic_requirements if r.origin == f"intent:conflict:{conflict.id}")
    assert approved.authority == "approved" and binding(approved, LOOSE)
    assert f"intent:literal:{conflict.id}" not in [r.origin for r in chosen.semantic_requirements]


def _verdicts(**flags) -> FidelityBatch:
    return FidelityBatch(verdicts=[FidelityAnswer(id=key, verdict=verdict, reviewer_words=words, explanation="departs")
                                   for key, (verdict, words) in flags.items()])


def test_the_fidelity_check_only_demotes_what_departs_from_the_words():
    """Decision 320: a usage, the principle or a paraphrase the check flags is withheld (or replaced by the reviewer's
    own words) until approved; consistent ones stay non-binding guidance; reviewer_words are kept only when verbatim."""
    case = load_case(CASE)
    result = checked(_answer(case), case, LOOSE, "test-model", case.occurrences)
    body = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "surface", "op": "in", "values": ["country"]}],
                                              "target": {"description": "the thing the writer talks about", "contextual": True,
                                                         "clause": "link it to the specific country that's mentioned in the thread header"},
                                              "semantic_requirements": [
                                                  {"text": "Link to the country whose people are discussed", "kind": "target",
                                                   "clause": "link it to the specific country that's mentioned in the thread header"},
                                                  {"text": "an invented rule", "kind": "target", "clause": "words nobody wrote"}]})
    stated = next(k for k in result.kinds if k.basis == "stated")
    flagged = intent.with_verdicts(body, result, LOOSE, _verdicts(principle=("redefines_target", "not to any particular country"),
                                                                  **{stated.id: ("redefines_target", "not in the convention at all")},
                                                                  r1=("redefines_target", ""), target=("widens_scope", ""), r2=("consistent", "")))
    kind = next(k for k in flagged.kinds if k.id == stated.id)
    assert kind.fidelity.departs and kind.fidelity.reviewer_words == "" and kind.approval_requirement.authority == "approved"
    assert flagged.principle_fidelity.reviewer_words == "not to any particular country"
    applied = apply(body, flagged, convention_text=LOOSE)
    origins = [r.origin for r in applied.semantic_requirements]
    assert "intent:principle" not in origins and stated.requirement.origin not in origins  # withheld until approved
    texts = [r.text for r in applied.semantic_requirements]
    assert "Link to the country whose people are discussed" not in texts  # the flagged paraphrase ...
    assert "As the reviewer wrote: “link it to the specific country that's mentioned in the thread header”" in texts  # ... is the words
    assert "an invented rule" in texts and next(r for r in applied.semantic_requirements if r.text == "an invented rule").authority == "agent"
    assert applied.target.description.startswith("As the reviewer wrote:")
    approved = apply(body, flagged, {stated.id, "principle"}, convention_text=LOOSE)
    by_origin = {r.origin: r for r in approved.semantic_requirements}
    assert by_origin[f"intent:approved:{stated.id}"].authority == "approved" and by_origin["intent:approved:principle"].authority == "approved"


def test_a_claimed_human_authority_needs_the_reviewers_verbatim_words():
    forged = SemanticRequirement(text="t", kind="target", clause="words nobody wrote", authority="human")
    real = SemanticRequirement(text="t", kind="target", clause="'the country'", authority="human")
    assert authority_of(forged, LOOSE) == "agent" and not binding(forged, LOOSE)
    assert authority_of(real, LOOSE) == "human" and binding(real, LOOSE)


def test_the_request_is_label_blind_and_the_answer_is_cached(monkeypatch):
    case = load_case(CASE)
    sent = json.dumps(request_for(case, LOOSE))
    for occurrence in case.occurrences:  # no current link, prediction or reference reaches the model
        for label in [case.current(occurrence), *[p.label for p in occurrence.predictions], *occurrence.references.values()]:
            if label.id:
                assert f'"{label.id}"' not in sent
    assert "predictions" not in sent and "references" not in sent
    monkeypatch.setattr(intent, "_CACHE", {})
    fake = _Fake(_answer(case))
    first = recover(case, LOOSE, fake, "test-model")
    again = recover(case, LOOSE, fake, "test-model")
    assert len(fake.calls) == 1 and not first.cached and again.cached and again.kinds == first.kinds
    assert fake.calls[0]["input"][0]["content"] == intent.INTENT_SYSTEM


def test_the_compiler_is_told_the_intent_and_retried_when_its_reading_leaves_usages_out(monkeypatch):
    case = load_case(CASE)
    result = checked(_answer(case), case, LOOSE, "test-model", case.occurrences)
    narrow = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "before", "op": "ends_with", "values": ["my own"]}],
                                                "target": {"description": "the general country concept", "entity": {"id": "Q6256", "label": "country"}}})
    wide = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "surface", "op": "in", "values": ["country"]}],
                                              "target": {"description": "the country meant", "contextual": True}})
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    fake = _Fake(narrow, wide)
    convention = {"statement": LOOSE, "applies_when": "", "granularity": "", "authority": "", "exceptions": ""}
    body, provenance = compiler.propose(case, convention, LOOSE, fake, intent=result)
    assert body == wide and provenance["prompt_version"].endswith("+" + compiler.INTENT_VERSION)
    request = json.loads(fake.calls[0]["input"][1]["content"])
    assert request["reviewer_intent"]["principle"] == result.principle and "reviewer_intent" in fake.calls[0]["input"][0]["content"]
    retry = fake.calls[1]["input"][-1]["content"]
    assert "leave out" in retry and "CONTEXTUAL" in retry


@pytest.fixture()
def fake_provider(monkeypatch):
    case = load_case(CASE)
    body = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "surface", "op": "in", "values": ["country"]}],
                                              "target": {"description": "the country meant", "contextual": True}})
    fake = _Fake(_answer(case), body, _verdicts(k2=("redefines_target", "")))  # the intent, the reading, the fidelity check
    monkeypatch.setattr(intent, "_CACHE", {})
    monkeypatch.setattr(intent, "_FIDELITY_CACHE", {})
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr("app.api.reference_planner.provider_client", lambda: (fake, "test-model"))
    monkeypatch.setattr("app.api.reference_planner._relation_kg", lambda case_id: None)
    real = compiler.propose
    monkeypatch.setattr("app.api.reference_planner.propose_interpretation", lambda *a, **k: real(*a, client=fake, **k))
    return fake


def test_interpret_with_ai_returns_the_intent_and_a_reading_that_carries_it(client, fake_provider):
    convention = {"statement": LOOSE, "applies_when": "", "granularity": "", "authority": "reviewer", "exceptions": "", "actor": "reviewer"}
    response = client.post(f"{API}/cases/{CASE}/examples/suggest-convention", json={"convention": convention, "examples": []})
    assert response.status_code == 200, response.text
    suggestion = response.json()
    mapped = suggestion["intent"]
    assert mapped and suggestion["intent_note"] is None and len(fake_provider.calls) == 3  # the intent, the reading, the fidelity check
    assert fake_provider.calls[2]["input"][0]["content"] == intent.FIDELITY_SYSTEM
    origins = [r["origin"] for r in suggestion["body"]["semantic_requirements"]]
    expected = [(k["literal_requirement"] or k["requirement"])["origin"] if k["basis"] == "conflict" else k["requirement"]["origin"]
                for k in mapped["kinds"] if not (k["fidelity"] and k["fidelity"]["verdict"] != "consistent")]
    assert origins == ["intent:principle"] + expected and "intent:inferred:k2" not in origins  # k2 departs: withheld
    assert suggestion["proposed_by"]["intent"] == {"model": "test-model", "prompt_version": intent.INTENT_VERSION, "cached": False,
                                                   "fidelity": {"checked": True, "prompt_version": intent.FIDELITY_VERSION, "flagged": 1}}
    # Nothing was stored: the suggestion is only a proposal.
    assert client.get(f"{API}/cases/{CASE}/conventions").json() == []


def test_a_dataset_whose_text_stays_local_is_interpreted_from_the_words_alone(client, monkeypatch):
    from app.reference_planner.cases import provider_policy

    restricted = "msnbc-sharp"
    assert provider_policy(restricted)[0] is False
    monkeypatch.setattr("app.api.reference_planner.provider_client", lambda: pytest.fail("no intent call for a restricted dataset"))
    body = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "surface", "op": "in", "values": ["Sharp"]}],
                                              "target": {"description": "the person meant", "contextual": True}})
    fake = _Fake(body)
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr("app.api.reference_planner._relation_kg", lambda case_id: None)
    real = compiler.propose
    monkeypatch.setattr("app.api.reference_planner.propose_interpretation", lambda *a, **k: real(*a, client=fake, **k))
    convention = {"statement": "Sharp is the person meant", "applies_when": "", "granularity": "", "authority": "reviewer", "exceptions": "", "actor": "reviewer"}
    suggestion = client.post(f"{API}/cases/{restricted}/examples/suggest-convention", json={"convention": convention, "examples": []}).json()
    assert suggestion["intent"] is None and "not sent to a provider" in suggestion["intent_note"]
    assert "reviewer_intent" not in fake.calls[0]["input"][1]["content"]


def test_a_failed_intent_call_never_blocks_the_interpretation(client, monkeypatch):
    case = load_case(CASE)
    body = InterpretationBody.model_validate({"summary": "s", "applies_when": [{"field": "surface", "op": "in", "values": ["country"]}],
                                              "target": {"description": "the country meant", "contextual": True}})

    class _Broken(_Fake):
        def parse(self, **kwargs):
            if kwargs["input"][0]["content"] == intent.INTENT_SYSTEM:  # the intent call fails; the reading's call answers
                raise ValueError("the provider returned no structured answer")
            return super().parse(**kwargs)

    fake = _Broken(body)
    monkeypatch.setattr(intent, "_CACHE", {})
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr("app.api.reference_planner.provider_client", lambda: (fake, "test-model"))
    monkeypatch.setattr("app.api.reference_planner._relation_kg", lambda case_id: None)
    real = compiler.propose
    monkeypatch.setattr("app.api.reference_planner.propose_interpretation", lambda *a, **k: real(*a, client=fake, **k))
    convention = {"statement": LOOSE, "applies_when": "", "granularity": "", "authority": "reviewer", "exceptions": "", "actor": "reviewer"}
    response = client.post(f"{API}/cases/{CASE}/examples/suggest-convention", json={"convention": convention, "examples": []})
    assert response.status_code == 200, response.text
    suggestion = response.json()
    assert suggestion["intent"] is None and "follows your words only" in suggestion["intent_note"]
    assert suggestion["body"]["applies_when"][0]["values"] == ["country"] and not suggestion["body"].get("semantic_requirements")
    assert "reviewer_intent" not in fake.calls[0]["input"][1]["content"] and len(case.occurrences) == 19
