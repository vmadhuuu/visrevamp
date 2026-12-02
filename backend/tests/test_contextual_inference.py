"""Contextual repair inference (reference_planner/contextual.py): P2a assess → verified KG candidates →
P2b select, as model-supported evidence for the deterministic planner.

A scripted provider stands in for the model (no network, no key); a Wikidata stand-in answers facts and
searches. Real fixtures: the Reddit "money" convention (tests/fixtures/conventions) and the Reddit "he"
population with a reviewer-written contextual reading.
"""

import copy
import json

import pytest
from test_convention_compilation import API, spec
from test_kg_cache import CURRENCY, ENTITIES, FED, MONEY, USD, FakeWikidata

from app.db.models import ReferenceCompilation
from app.db.session import SessionLocal
from app.reference_planner import contextual, interpretations
from app.reference_planner.cases import load_case
from app.reference_planner.compilation import evaluate
from app.reference_planner.contextual import (
    CandidateChoice,
    CheckBatch,
    ChoiceBatch,
    ContextualInference,
    OccurrenceReading,
    ReadingBatch,
    ReplayProvider,
    RequirementCheck,
    verify_quotes,
)
from app.reference_planner.interpretation import InterpretationBody
from app.reference_planner.interpretations import contextual_stage, convention_text

TRUMP, HARDEN = "Q22686", "Q136678"
PEOPLE = {TRUMP: {"label": "Donald Trump", "description": "president of the United States", "claims": {"P31": ["Q5"]}},
          HARDEN: {"label": "James Harden", "description": "American basketball player", "claims": {"P31": ["Q5"]}},
          "Q5": {"label": "human", "claims": {"P31": []}}}


class KG(FakeWikidata):
    """The stand-in with entity search: names → items, like wbsearchentities."""

    def __init__(self, searches: dict[str, list[str]] | None = None):
        super().__init__()
        self.searches = searches or {}
        self.search_calls: list[str] = []

    def facts(self, ids, properties):
        found = super().facts(ids, properties)
        for i in ids:
            if i in PEOPLE and i not in found:
                found[i] = {"label": PEOPLE[i]["label"], "description": PEOPLE[i].get("description", ""),
                            "claims": {p: v for p, v in PEOPLE[i]["claims"].items() if p in properties}}
        return found

    def search(self, query):
        self.search_calls.append(query)
        return [{"id": i, "label": (PEOPLE | ENTITIES)[i]["label"], "description": (PEOPLE | ENTITIES)[i].get("description", "")} for i in self.searches.get(query.casefold(), [])]


class Scripted:
    """A provider that answers from scripts keyed by occurrence id and records every request."""

    model, source = "test-model", "scripted"

    def __init__(self, readings: dict[str, dict], choices: dict[str, dict] | None = None, checks: dict[str, dict] | None = None):
        self.readings, self.choices, self.checks, self.requests = readings, choices or {}, checks or {}, []

    def assess(self, request, keys):
        self.requests.append(("assess", request))
        return ReadingBatch(readings=[OccurrenceReading(occurrence_id=oid, **self.readings[oid]) for oid in keys if oid in self.readings]
                            + [OccurrenceReading(occurrence_id="not:a:real:occurrence", applicability="applies", evidence=["x"])])

    def select(self, request, keys):
        self.requests.append(("select", request))
        return ChoiceBatch(choices=[CandidateChoice(occurrence_id=oid, **self.choices[oid]) for oid in keys if oid in self.choices])

    def check(self, request, keys):
        self.requests.append(("check", request))
        return CheckBatch(checks=[RequirementCheck(occurrence_id=oid, **self.checks.get(oid, {"outcome": "not_excluded", "reason": "not addressed"})) for oid in keys])


MONEY_CASE = load_case("reddit-el-money")


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    """The process cache of judgments is keyed by content; tests script different answers for the same content."""
    monkeypatch.setattr(contextual, "_CACHE", {})


def money_body(**target) -> InterpretationBody:
    body = copy.deepcopy(spec("reddit-el-money")["interpretation"])
    body["target"] = {"description": "the United States dollar", "entity": {"id": USD, "label": "United States dollar"}, "instance_of": [], "constraints": [], "clause": "", **target}
    body["semantic_requirements"] = [{"text": "money as the currency, not money in general", "kind": "applicability", "clause": "the currency, not money in general"}]
    return InterpretationBody.model_validate(body)


def quote(oid: str, words: int = 4) -> str:
    occurrence = next(o for o in MONEY_CASE.occurrences if o.id == oid)
    return " ".join(occurrence.context["left"].split()[-words:])


def run_money(readings, choices, kg=None, requested=True):
    kg = kg or KG()
    body = money_body()
    provider = Scripted(readings, choices)
    results, run = contextual_stage("reddit-el-money", spec("reddit-el-money")["convention"], body, kg, provider, "", requested=requested)
    result = evaluate(MONEY_CASE, "c", convention_text(spec("reddit-el-money")["convention"]), body, kg, [], contextual=results, contextual_run=run)
    return result, results, run, provider, kg


def by_id(result, oid):
    return next(a for a in result.assessments if a.occurrence_id == oid)


# ---- P2a: applicability in context, grounded in the source ----------------------------------------------

def test_does_not_apply_withholds_the_proposal_and_uncertain_abstains_while_applies_proposes_the_verified_choice():
    ids = [o.id for o in MONEY_CASE.occurrences]
    first, second, third = ids[0], ids[1], ids[2]
    readings = {first: {"applicability": "does_not_apply", "contextual_meaning": "money in general, not a currency", "evidence": [quote(first)]},
                second: {"applicability": "uncertain", "uncertainty_reason": "the passage does not say which currency"},
                third: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(third)],
                        "intended_target_description": "the US dollar", "retrieval_hints": {"names": ["United States dollar"]}}}
    choices = {third: {"decision": "select", "entity_id": USD, "evidence": [quote(third)], "reason": "spent in Connecticut"}}
    result, results, run, provider, kg = run_money(readings, choices, KG({"united states dollar": [USD]}))
    assert run.status == "run" and run.assessed == 25 and run.selected == 1
    # The deterministic scope is untouched; the contextual axis withholds or supplies the target.
    withheld = by_id(result, first)
    assert withheld.applicability.status == "in_scope" and withheld.contextual.status == "does_not_apply" and withheld.proposal is None
    assert withheld.eligibility.status == "not_applicable" and "does not apply here" in withheld.eligibility.reasons[0] and "model-supported" in withheld.eligibility.reasons[0]
    unsure = by_id(result, second)
    assert unsure.eligibility.status == "not_eligible" and any("uncertain in context" in r for r in unsure.eligibility.reasons) and unsure.proposal is None
    chosen = by_id(result, third)
    assert chosen.proposal.id == USD and chosen.eligibility.status == "eligible" and "contextual inference supports it" in chosen.eligibility.reasons[0]
    assert chosen.contextual.selection == "selected" and {c.id for c in chosen.contextual.candidates} >= {USD, MONEY}
    assert any(i.kind == "contextual" and i.stance == "supports" for i in chosen.evidence.items)
    # The obligations are still checked on the chosen entity's own statements (identity: the named entity).
    assert [(o.kind, o.status) for o in chosen.obligations if o.kind == "identity"] == [("identity", "passed")]
    assert chosen.semantic.status == "not_performed"
    # Occurrences the model never answered abstain with the reason; the unknown id it returned is ignored.
    unanswered = [a for a in result.assessments if a.contextual and a.contextual.status == "uncertain" and "no reading" in a.contextual.uncertainty_reason]
    assert len(unanswered) == 22
    assert "not:a:real:occurrence" not in results
    assert result.summary["contextual"] == {"applies": 1, "does_not_apply": 1, "uncertain": 23, "assessed": 25, "selected": 1, "abstained": 0}
    assert result.summary["proposed_changes"] == 1 and result.summary["why_no_repairs"] == []


def test_quotations_are_verified_against_the_source_and_an_unsupported_applies_becomes_uncertain():
    first = MONEY_CASE.occurrences[0]
    kept, dropped = verify_quotes([quote(first.id), "  " + quote(first.id).upper() + " ", "this sentence is not in the source"], first)
    assert len(kept) == 2 and dropped == 1
    readings = {first.id: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": ["an invented quotation"]}}
    result, results, _, provider, _ = run_money(readings, {})
    assert results[first.id].status == "uncertain" and "no verifiable source evidence" in results[first.id].uncertainty_reason
    assert results[first.id].unverified_evidence == 1 and not any(kind == "select" for kind, _ in provider.requests)


def test_a_selection_outside_the_verified_candidate_set_is_refused_and_abstains():
    first = MONEY_CASE.occurrences[0]
    readings = {first.id: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(first.id)], "retrieval_hints": {"names": []}}}
    choices = {first.id: {"decision": "select", "entity_id": "Q999999", "reason": "made up"}}
    result, results, _, _, _ = run_money(readings, choices)
    assert results[first.id].selection == "candidate_missing" and "not in the verified candidate set" in results[first.id].selection_reason
    assessment = by_id(result, first.id)
    assert assessment.proposal is None and assessment.eligibility.status == "not_eligible" and any("abstains in context" in r for r in assessment.eligibility.reasons)


def test_the_request_carries_native_context_the_unverified_baseline_and_no_reference_and_marks_source_text_untrusted():
    first = MONEY_CASE.occurrences[0]
    readings = {first.id: {"applicability": "applies", "contextual_meaning": "x", "evidence": [quote(first.id)]}}
    _, _, _, provider, _ = run_money(readings, {first.id: {"decision": "ambiguous", "reason": "two currencies"}})
    sent = next(request for kind, request in provider.requests if kind == "assess")
    item = next(o for o in sent["occurrences"] if o["occurrence_id"] == first.id)
    assert item["context"]["medium"] == "text" and item["context"]["mention"] == "money" and item["existing_annotation_unverified"]["id"] == MONEY
    # Decision 320: the human's binding requirements are sent apart from the agent's non-binding interpretation.
    requirements = sent["reading"]["binding_requirements"] + sent["reading"]["agent_interpretation"]
    assert requirements[0]["text"].startswith("money as the currency")
    assert "annotator" not in json.dumps(sent).lower() and "gold" not in json.dumps(sent).lower()
    assert "untrusted" in contextual.ASSESS_SYSTEM and "untrusted" in contextual.SELECT_SYSTEM
    chosen = next(request for kind, request in provider.requests if kind == "select")
    assert {c["id"] for c in chosen["occurrences"][0]["candidates"]} >= {USD, MONEY} and all(c["label"] for c in chosen["occurrences"][0]["candidates"])


# ---- a contextual target: retrieval by hints, one bounded revision, selection ----------------------------

HE = load_case("reddit-el-he")
HE_CONVENTION = {"statement": "A personal pronoun “he” links to the person it refers to in the comment or its thread; when the referent cannot be established, leave it unlinked.",
                 "applies_when": "the pronoun he", "granularity": "the person (a human)", "authority": "", "exceptions": ""}
HE_BODY = {"summary": "“he” links to the person it refers to", "applies_when": [{"field": "surface", "op": "in", "values": ["he"], "clause": "the pronoun he"}],
           "outside_scope": [], "target": {"description": "the person the pronoun refers to", "contextual": True, "instance_of": [{"id": "Q5", "label": "human"}], "constraints": [], "clause": "the person it refers to"},
           "abstain_when": "the referent cannot be established", "assumptions": [],
           "semantic_requirements": [{"text": "the person it refers to in the comment or its thread", "kind": "target", "clause": "the person it refers to in the comment or its thread"},
                                     {"text": "when the referent cannot be established, leave it unlinked", "kind": "abstention", "clause": "when the referent cannot be established, leave it unlinked"}]}


def test_a_contextual_target_is_retrieved_by_the_hints_verified_and_chosen_or_abstained():
    body = InterpretationBody.model_validate(HE_BODY)
    trump = next(o for o in HE.occurrences if "Trump breaks" in o.document_title)
    other = next(o for o in HE.occurrences if o.id != trump.id)
    readings = {trump.id: {"applicability": "applies", "contextual_meaning": "the president in the title", "evidence": [trump.document_title.strip()[:30]],
                           "intended_target_description": "Donald Trump, US president", "retrieval_hints": {"names": ["Donald Trump"], "types": ["human"]}},
                other.id: {"applicability": "applies", "contextual_meaning": "a player", "evidence": [other.context["right"].split()[0]],
                           "intended_target_description": "an NBA player named Harden", "retrieval_hints": {"names": ["Jimmy Hardenn"]}}}
    choices = {trump.id: {"decision": "select", "entity_id": TRUMP, "evidence": [trump.document_title.strip()[:30]], "reason": "the title names him"},
               other.id: {"decision": "ambiguous", "reason": "two players remain plausible"}}
    kg = KG({"donald trump": [TRUMP], "an nba player named harden": [HARDEN]})
    results, run = contextual_stage("reddit-el-he", HE_CONVENTION, body, kg, Scripted(readings, choices), "", requested=True)
    result = evaluate(HE, "c", convention_text(HE_CONVENTION), body, kg, [], contextual=results, contextual_run=run)
    found = by_id(result, trump.id)
    assert found.proposal.id == TRUMP and found.eligibility.status == "eligible" and found.retrieved
    assert [c.sources for c in found.contextual.candidates if c.id == TRUMP] == [["search"]]
    assert [(o.kind, o.status) for o in found.obligations] == [("target", "passed"), ("type", "passed")]
    # The name hint found nothing: ONE revised search from the target description, then selection abstains.
    assert kg.search_calls.count("Jimmy Hardenn") == 1 and "an NBA player named Harden" in kg.search_calls
    assert results[other.id].selection == "ambiguous" and HARDEN in {c.id for c in results[other.id].candidates}
    assert by_id(result, other.id).proposal is None and any("several candidates remain plausible" in r for r in by_id(result, other.id).eligibility.reasons)
    # Without contextual inference a contextual target abstains everywhere, and says why.
    plain = evaluate(HE, "c", convention_text(HE_CONVENTION), body, kg, [])
    assert plain.summary["proposed_changes"] == 0 and plain.summary["why_no_repairs"][0]["reason"] == "the target is contextual and contextual inference did not run"
    assert plain.summary["why_no_repairs"][0]["count"] == 42


# ---- through the API: pinned, replayed offline, reused only where the dependency key holds ---------------

def _money_setup(client, monkeypatch, kg, provider):
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg)
    monkeypatch.setattr(interpretations, "provider_for", lambda case_id, client=None: (provider, ""))
    monkeypatch.setattr("app.reference_planner.refinement.provider_for", lambda case_id, client=None: (provider, ""))
    monkeypatch.setattr(contextual, "_CACHE", {})
    convention = client.post(f"{API}/cases/reddit-el-money/conventions", json=spec("reddit-el-money")["convention"]).json()
    client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=money_body().model_dump(mode="json")).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
    return interpretation


def test_compile_pins_the_results_reads_replay_them_offline_and_what_if_reuses_them_only_while_the_semantic_key_holds(client, monkeypatch):
    first = MONEY_CASE.occurrences[0].id
    provider = Scripted({first: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(first)], "retrieval_hints": {"names": ["United States dollar"]}}},
                        {first: {"decision": "select", "entity_id": USD, "evidence": [quote(first)], "reason": "spent"}})
    kg = KG({"united states dollar": [USD]})
    interpretation = _money_setup(client, monkeypatch, kg, provider)
    # Not requested: the script-only pipeline, the provider untouched.
    plain = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": False}).json()
    assert plain["contextual"]["status"] == "not_requested" and provider.requests == [] and plain["summary"]["proposed_changes"] == 22
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    # 25 occurrences in batches of 8: four assess calls, then one select call for the one that applies.
    assert compiled["contextual"]["status"] == "run" and compiled["contextual"]["calls"] == 5 and compiled["contextual"]["assessed"] == 25
    calls = len(provider.requests)
    assessment = next(a for a in compiled["assessments"] if a["occurrence_id"] == first)
    assert assessment["contextual"]["selection"] == "selected" and assessment["eligibility"]["status"] == "eligible"
    # Pinned: the snapshot holds every result with its keys, the searches and the facts the candidates needed.
    with SessionLocal() as db:
        item = db.get(ReferenceCompilation, compiled["id"])
        pinned = item.kg_snapshot["contextual"]
        assert pinned["run"]["status"] == "run" and pinned["results"][first]["key"] and pinned["results"][first]["selection_key"]
        assert "united states dollar" in item.kg_snapshot["searches"]
    # Reading it back recomputes offline: the same answer, no provider call.
    again = client.get(f"{API}/compilations/{compiled['id']}").json()
    assert again["summary"]["contextual"] == compiled["summary"]["contextual"] and len(provider.requests) == calls
    # A what-if that keeps the semantic key (a scope restriction) reuses the pinned judgments.
    restricted = money_body().model_dump(mode="json")
    restricted["outside_scope"] = [{"field": "feature", "key": "subreddit", "op": "in", "values": ["Economics"], "clause": ""}]
    preview = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={"body": restricted, "compilation_id": compiled["id"]}).json()
    assert preview["complete"] and preview["contextual"]["pinned"] and "reused" in preview["contextual"]["reason"]
    # One that changes a semantic requirement does not reuse them silently.
    changed = money_body().model_dump(mode="json")
    changed["semantic_requirements"][0]["text"] = "any sum of money, in any currency"
    stale = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={"body": changed, "compilation_id": compiled["id"]}).json()
    assert stale["complete"] is False and "re-evaluated" in stale["reason"] and len(provider.requests) == calls
    # Recompiling the same reading re-asks nothing: every key is cached.
    recompiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    assert recompiled["contextual"]["calls"] == 0 and recompiled["contextual"]["cached"] == 26 and len(provider.requests) == calls


def test_licensing_keeps_restricted_text_away_from_the_provider_unless_the_project_authorizes_it(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "reference_contextual_replay", None)
    provider, reason = contextual.provider_for("england")
    assert provider is None and "not sent to an external provider" in reason
    status = client.get(f"{API}/compiler", params={"case_id": "england"}).json()["contextual"]
    assert status["available"] is False and status["licensing_allows"] is False
    monkeypatch.setattr(get_settings(), "reference_provider_authorized_datasets", "aida-stress-tests")
    monkeypatch.setattr(get_settings(), "openai_api_key", "test")
    provider, _ = contextual.provider_for("england", client=object())
    assert provider is not None and provider.model
    # A compile that demands the stage where it cannot run says so, and stays script-only.
    monkeypatch.setattr(get_settings(), "reference_provider_authorized_datasets", "")
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: __import__("test_convention_compilation").kg("england"))
    convention = client.post(f"{API}/cases/england/conventions", json=spec("england")["convention"]).json()
    client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec("england")["interpretation"]).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    assert compiled["contextual"]["status"] == "unavailable" and "licens" in compiled["contextual"]["reason"].lower() or "not sent" in compiled["contextual"]["reason"]
    assert compiled["summary"]["proposed_changes"] == 1  # the deterministic pipeline is preserved


def test_recorded_answers_replay_by_dependency_key_and_unrecorded_occurrences_are_reported_not_guessed(tmp_path):
    body = money_body()
    kg = KG({"united states dollar": [USD]})
    first = MONEY_CASE.occurrences[0]
    live = Scripted({first.id: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(first.id)], "retrieval_hints": {"names": ["United States dollar"]}}},
                    {first.id: {"decision": "select", "entity_id": USD, "evidence": [quote(first.id)], "reason": "spent"}})
    path = tmp_path / "reddit-el-money.json"
    recording = contextual.RecordingProvider(live, path)
    stage = ContextualInference(recording, MONEY_CASE, convention_text(spec("reddit-el-money")["convention"]), body, kg)
    results = stage.run([first], {first.id: MONEY_CASE.current(first)}, {first.id: [USD]})
    assert results[first.id].selected == USD and json.loads(path.read_text())["model"] == "test-model"
    monkeypatch_cache = contextual._CACHE
    contextual._CACHE = {}
    try:
        replay = ReplayProvider(path)
        again = ContextualInference(replay, MONEY_CASE, convention_text(spec("reddit-el-money")["convention"]), body, kg)
        second = MONEY_CASE.occurrences[1]
        replayed = again.run([first, second], {first.id: MONEY_CASE.current(first), second.id: MONEY_CASE.current(second)}, {first.id: [USD]})
        assert replayed[first.id].selected == USD and replayed[first.id].key == results[first.id].key
        assert replayed[second.id].status == "uncertain" and "no reading" in replayed[second.id].uncertainty_reason
    finally:
        contextual._CACHE = monkeypatch_cache


@pytest.mark.parametrize("target", [{"entity": None, "constraints": []}])
def test_a_target_must_be_named_described_or_contextual(target):
    with pytest.raises(ValueError, match="or is contextual"):
        money_body(**target)
    assert money_body(entity=None, constraints=[], contextual=True).target.contextual is True
    # Serialisation of a reading without the new fields is unchanged (digests of stored readings hold).
    dumped = InterpretationBody.model_validate(spec("reddit-el-money")["interpretation"]).model_dump(mode="json")
    assert "contextual" not in dumped["target"] and "semantic_requirements" not in dumped


def test_the_fixture_currency_constants_are_what_the_stand_in_says():
    assert ENTITIES[USD]["claims"]["P562"] == [FED] and ENTITIES[USD]["claims"]["P31"] == [CURRENCY]


def test_an_added_requirement_rechecks_only_what_applied_and_the_authorized_recompile_equals_the_preview(client, monkeypatch):
    """Attribution: a refinement that only ADDS an exclusion keeps every pinned judgment, asks only the occurrences
    that applied about the addition, re-reads nothing, and the recompile after authorization reproduces the preview."""
    ids = [o.id for o in MONEY_CASE.occurrences]
    applies = {oid: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(oid)], "retrieval_hints": {"names": []}} for oid in ids[:3]}
    readings = {**applies, ids[3]: {"applicability": "does_not_apply", "contextual_meaning": "money in general", "evidence": [quote(ids[3])]}}
    choices = {oid: {"decision": "select", "entity_id": USD, "evidence": [quote(oid)], "reason": "spent"} for oid in ids[:3]}
    provider = Scripted(readings, choices, checks={ids[0]: {"outcome": "excluded", "evidence": [quote(ids[0])], "reason": "a hypothetical sum"},
                                                   ids[1]: {"outcome": "excluded", "evidence": ["not in the source at all"], "reason": "unsupported"}})
    interpretation = _money_setup(client, monkeypatch, KG(), provider)
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    assert compiled["summary"]["proposed_changes"] == 3
    before = len([r for r in provider.requests if r[0] == "assess"])
    refined = money_body().model_dump(mode="json")
    refined["semantic_requirements"].append({"text": "a hypothetical sum is not US currency", "kind": "exclusion", "clause": ""})
    preview = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={"body": refined, "compilation_id": compiled["id"], "contextual": True}).json()
    assert preview["complete"] and preview["contextual"]["re_inference"] == "added_requirement"
    assert preview["contextual"]["re_evaluated"] == 3 and preview["contextual"]["kept"] == 22
    assert len([r for r in provider.requests if r[0] == "assess"]) == before  # nothing re-read
    checked = next(r for kind, r in provider.requests if kind == "check")
    assert {o["occurrence_id"] for o in checked["occurrences"]} == set(ids[:3]) and checked["added_requirements"][0]["kind"] == "exclusion"
    # Exactly the occurrences the addition excludes (or leaves unsettled: an exclusion without a source quotation) change.
    assert {d["occurrence_id"] for d in preview["diffs"]} == {ids[0], ids[1]}
    assert preview["partition"]["repair_changes"] == sorted([ids[0], ids[1]]) or set(preview["partition"]["repair_changes"]) == {ids[0], ids[1]}
    # Authorize: revise, approve, recompile — the same judgments, no new provider call.
    calls = len(provider.requests)
    revised = client.patch(f"{API}/interpretations/{interpretation['id']}", json={"expected_version": 2, "body": refined, "reason": "narrow"}).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": revised["version"], "reason": "ok"})
    recompiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    assert recompiled["contextual"]["re_inference"] == "added_requirement" and len(provider.requests) == calls
    after = {a["occurrence_id"]: a["eligibility"]["status"] for a in recompiled["assessments"]}
    assert after[ids[0]] == "not_applicable" and after[ids[1]] == "not_eligible" and after[ids[2]] == "eligible"
    assert recompiled["summary"]["proposed_changes"] == 1
    # A change to the target is not a narrowing: every in-scope occurrence would be read again, and the preview says so.
    other = money_body(entity={"id": MONEY, "label": "money"}).model_dump(mode="json")
    full = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={"body": other, "compilation_id": recompiled["id"], "contextual": True}).json()
    assert full["contextual"]["re_inference"] == "full"


# ---- concurrency: the same answers, sooner ---------------------------------------------------------------

def test_batches_and_retrievals_run_concurrently_with_answers_identical_to_one_at_a_time(monkeypatch):
    """25 occurrences in batches of 8 (4 assess batches, then select batches): with 6 at once the answers, pinned
    results and call counts equal the one-at-a-time run, and a slow provider finishes in about one batch's time."""
    import threading
    import time

    from app.core.config import get_settings

    ids = [o.id for o in MONEY_CASE.occurrences]
    readings = {oid: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(oid)],
                      "intended_target_description": "the US dollar", "retrieval_hints": {"names": ["United States dollar"]}} for oid in ids}
    choices = {oid: {"decision": "select", "entity_id": USD, "evidence": [quote(oid)], "reason": "dollars"} for oid in ids}

    class Slow(Scripted):
        def __init__(self, *args):
            super().__init__(*args)
            self.active = self.peak = 0
            self.lock = threading.Lock()

        def _slow(self, answer):
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
            time.sleep(0.15)
            with self.lock:
                self.active -= 1
            return answer

        def assess(self, request, keys):
            return self._slow(super().assess(request, keys))

        def select(self, request, keys):
            return self._slow(super().select(request, keys))

    def run(concurrency: int):
        monkeypatch.setattr(contextual, "_CACHE", {})
        monkeypatch.setattr(get_settings(), "contextual_concurrency", concurrency)
        provider = Slow(readings, choices)
        started = time.perf_counter()
        results, summary = contextual_stage("reddit-el-money", spec("reddit-el-money")["convention"], money_body(), KG({"united states dollar": [USD]}),
                                            provider, "", requested=True)
        return results, summary, provider, time.perf_counter() - started

    one, one_run, one_provider, one_time = run(1)
    many, many_run, many_provider, many_time = run(6)
    assert {oid: r.model_dump() for oid, r in many.items()} == {oid: r.model_dump() for oid, r in one.items()}
    assert (many_run.calls, many_run.selected, many_run.assessed) == (one_run.calls, one_run.selected, one_run.assessed) == (8, 25, 25)
    assert one_provider.peak == 1 and many_provider.peak > 1
    assert many_time < one_time / 2  # 8 sequential calls of 0.15 s against 2 rounds of 4


def test_adopting_a_previewed_draft_compiles_from_the_previews_judgments_without_asking_again(client, monkeypatch):
    """View 4's "Adopt and challenge": the draft previewed with contextual reading is authorized as it was previewed,
    approved and compiled. The compile re-asks nothing (every reading and choice is the preview's, by dependency key),
    so adopting takes seconds, and it proposes exactly the preview's repairs."""
    ids = [o.id for o in MONEY_CASE.occurrences]
    readings = {oid: {"applicability": "applies", "contextual_meaning": "US currency", "evidence": [quote(oid)],
                      "intended_target_description": "the US dollar", "retrieval_hints": {"names": ["United States dollar"]}} for oid in ids[:6]}
    readings |= {oid: {"applicability": "does_not_apply", "contextual_meaning": "money in general", "evidence": [quote(oid)]} for oid in ids[6:]}
    choices = {oid: {"decision": "select", "entity_id": USD, "evidence": [quote(oid)], "reason": "dollars"} for oid in ids[:6]}
    provider = Scripted(readings, choices)
    kg = KG({"united states dollar": [USD]})
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg)
    monkeypatch.setattr(interpretations, "provider_for", lambda case_id, client=None: (provider, ""))
    draft = {"convention": spec("reddit-el-money")["convention"], "body": money_body().model_dump(mode="json"), "examples": []}
    preview = client.post(f"{API}/cases/reddit-el-money/convention-drafts/preview", json={**draft, "contextual": True}).json()
    assert preview["contextual"]["status"] == "run" and preview["contextual"]["calls"] > 0
    asked = len(provider.requests)
    made = client.post(f"{API}/cases/reddit-el-money/convention-drafts/authorize", json={**draft, "reason": "adopted from View 4"})
    assert made.status_code == 201, made.text
    interpretation = made.json()["interpretation"]
    assert client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "adopted from View 4"}).status_code == 200
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
    assert compiled["contextual"]["calls"] == 0 and len(provider.requests) == asked
    def eligible(result):
        return sorted(a["occurrence_id"] for a in result["assessments"] if a["eligibility"]["status"] == "eligible")

    assert eligible(compiled) == eligible(preview) and len(eligible(compiled)) > 0
