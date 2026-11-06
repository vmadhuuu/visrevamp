"""Teach by examples: authoring the SAME structured convention from marked occurrences.

Uses the reviewer-authored BioDivTab and England fixtures (tests/fixtures/conventions) and their
recorded Wikidata answers (tests/fixtures/kg). No test contacts the network or a model provider.
"""

import json

import pytest
from sqlalchemy import func, select

from app.db.models import (
    Annotation,
    AnnotationCaseRecord,
    ReferenceConvention,
    ReferenceConventionVersion,
    ReferenceDecisionVersion,
    ReferenceInterpretation,
)
from app.db.session import SessionLocal
from app.reference_planner import compiler
from app.reference_planner.cases import load_case
from app.reference_planner.examples import (
    Example,
    ScopeDraft,
    example_prompt,
    scope_report,
    suggest_scope,
)
from app.reference_planner.interpretation import InterpretationBody, OccurrenceException, Predicate
from app.reference_planner.interpretations import convention_text
from tests.test_convention_compilation import _FakeClient, kg, spec

API = "/api/reference-plans"
BIO = "biodivtab-actinobacteria"


def by_header(case_id: str, header: str) -> list[str]:
    return [o.id for o in load_case(case_id).occurrences if o.features.get("column_header") == header]


def bio_examples() -> list[Example]:
    phylum, klass = by_header(BIO, "phylum"), by_header(BIO, "class")
    return [Example(occurrence_id=phylum[0], judgment="applies", origin="View 3 list"),
            Example(occurrence_id=phylum[5], judgment="applies", origin="View 4 selection"),
            Example(occurrence_id=klass[0], judgment="does_not_apply", origin="View 3 list"),
            Example(occurrence_id=klass[3], judgment="unsure", origin="View 3 list")]


def writes():
    with SessionLocal() as db:
        return tuple(db.scalar(select(func.count()).select_from(m)) for m in
                     (ReferenceConvention, ReferenceConventionVersion, ReferenceInterpretation, ReferenceDecisionVersion, Annotation, AnnotationCaseRecord))


# ---- the deterministic parts: scope inspection and suggestion ------------------------------------

def test_table_examples_suggest_the_column_that_separates_them():
    case = load_case(BIO)
    suggestion = suggest_scope(case, bio_examples())
    assert suggestion["applies_when"] == [{"field": "feature", "key": "column_header", "op": "in", "values": ["phylum"], "clause": "", "origin": ""}]
    assert suggestion["outside_scope"] == [] and suggestion["exceptions"] == []
    draft = ScopeDraft(applies_when=[Predicate.model_validate(p) for p in suggestion["applies_when"]], examples=bio_examples())
    report = scope_report(case, draft)
    assert report["conditions"][0]["matches"] == len(by_header(BIO, "phylum"))
    assert report["conditions"][0]["examples"]["applies"] == {"match": 2, "miss": 0}
    assert report["conditions"][0]["examples"]["does_not_apply"] == {"match": 0, "miss": 1}
    assert report["agreement"] == {"agrees": 3, "undecided": 1}  # "unsure" never counts either way
    assert set(report["in_scope"]) == set(by_header(BIO, "phylum"))


def test_text_examples_use_the_same_mechanism_and_inseparable_negatives_become_named_exceptions():
    case = load_case("england")
    cricket = [o.id for o in case.occurrences if o.features["desk"] == "CRICKET"]
    soccer = [o.id for o in case.occurrences if o.features["desk"] == "SOCCER"]
    examples = [Example(occurrence_id=cricket[0], judgment="applies"), Example(occurrence_id=cricket[1], judgment="applies"),
                Example(occurrence_id=soccer[0], judgment="does_not_apply")]
    suggestion = suggest_scope(case, examples)
    assert suggestion["applies_when"][0]["key"] == "desk" and suggestion["applies_when"][0]["values"] == ["CRICKET"]
    # A negative example identical in every context field to a positive one (same article, same
    # features) cannot be a rule: it becomes a named exception, said so.
    same = {}
    for o in case.occurrences:
        same.setdefault((o.document_title, tuple(sorted(o.features.items()))), []).append(o.id)
    first, twin = next(ids for ids in same.values() if len(ids) > 1 and ids[0] in cricket)[:2]
    examples = [Example(occurrence_id=first, judgment="applies"), *examples[1:]]
    clash = suggest_scope(case, [*examples, Example(occurrence_id=twin, judgment="does_not_apply")])
    assert [e["occurrence_id"] for e in clash["exceptions"]] == [twin]
    assert clash["exceptions"][0]["origin"] == "example" and any("named exceptions" in note for note in clash["notes"])


def test_suggestions_read_context_only_never_links_references_or_gold():
    case = load_case(BIO)
    flipped = case.model_copy(deep=True)
    for occurrence in flipped.occurrences:  # change every current link: the suggestion must not move
        occurrence.predictions[0].label.id = "Q1"
    assert suggest_scope(flipped, bio_examples()) == suggest_scope(case, bio_examples())
    sent = json.dumps(example_prompt(case, bio_examples()))
    assert "Q25326" not in sent and "Q10876" not in sent and "unsure" not in sent  # label-free; unsure examples are not sent


# ---- the API: scope, preview, authorization, provenance ----------------------------------------

def _structured() -> dict:
    """What the builder sends: the reviewer's text with each condition spelled out, and its body."""
    item = spec(BIO)
    return {"convention": item["convention"], "body": item["interpretation"],
            "examples": [e.model_dump() for e in bio_examples()]}


def test_preview_of_a_draft_is_a_full_compilation_that_writes_nothing(client, monkeypatch):
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg(BIO))
    before = writes()
    response = client.post(f"{API}/cases/{BIO}/convention-drafts/preview", json=_structured())
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["interpretation_state"] == "draft" and preview["plan"]["committed"] is False
    assert preview["summary"]["eligibility"] == {"eligible": 52} and preview["precedence"]["preserved"]
    # The scope of the fixture covers both ranks, so the "does not apply" class example disagrees: shown, not hidden.
    assert preview["agreement"] == {"agrees": 2, "disagrees": 1, "undecided": 1}
    assert writes() == before
    assert "biodivtab-cea" not in response.text  # never the gold


def test_authorization_is_explicit_versioned_and_keeps_the_examples_as_provenance(client):
    before = writes()
    payload = {**_structured(), "reason": "the rank comes from the column", "suggestion_id": "sug_forged"}
    response = client.post(f"{API}/cases/{BIO}/convention-drafts/authorize", json=payload)
    assert response.status_code == 201, response.text
    convention, interpretation = response.json()["convention"], response.json()["interpretation"]
    assert (convention["status"], convention["version"]) == ("authorized", 2)
    assert interpretation["state"] == "proposed"  # still needs its own approval
    assert interpretation["proposed_by"]["kind"] == "reviewer"  # a forged suggestion id cannot claim the agent
    assert [(e["occurrence_id"], e["judgment"], e["origin"]) for e in interpretation["examples"]] == [
        (e.occurrence_id, e.judgment, e.origin) for e in bio_examples()]
    assert all(g["grounded"] for g in interpretation["grounding"] if g["element"] != "assumptions[0]")
    assert writes()[3:] == before[3:]  # no decision or annotation
    history = client.get(f"{API}/conventions/{convention['id']}/versions").json()
    assert [v["action"] for v in history] == ["created", "authorized"]
    # Edits and undo keep the examples' provenance.
    edited = client.patch(f"{API}/interpretations/{interpretation['id']}", json={
        "expected_version": 1, "body": {**_structured()["body"], "summary": "narrower"}, "reason": "edit"}).json()
    assert len(edited["examples"]) == 4
    undone = client.post(f"{API}/interpretations/{interpretation['id']}/revert", json={"expected_version": 2, "reason": "undo"}).json()
    assert len(undone["examples"]) == 4 and undone["body"]["summary"] == _structured()["body"]["summary"]
    approved = client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": undone["version"], "reason": "ok"})
    assert approved.json()["state"] == "approved"


def test_an_invalid_example_or_body_is_rejected_before_anything_is_written(client):
    before = writes()
    bad = {**_structured(), "reason": "x", "examples": [{"occurrence_id": "not-an-occurrence", "judgment": "applies"}]}
    assert client.post(f"{API}/cases/{BIO}/convention-drafts/authorize", json=bad).status_code == 422
    body = json.loads(json.dumps(_structured()["body"]))
    body["applies_when"][0]["key"] = "no_such_feature"
    assert client.post(f"{API}/cases/{BIO}/convention-drafts/authorize", json={**_structured(), "body": body, "reason": "x"}).status_code == 422
    assert client.post(f"{API}/cases/{BIO}/examples/scope", json={"examples": [{"occurrence_id": "nope", "judgment": "applies"}]}).status_code == 422
    assert writes() == before


def test_scope_endpoint_reports_each_condition(client):
    draft = {"applies_when": [{"field": "feature", "key": "column_header", "op": "in", "values": ["phylum", "class"]}],
             "outside_scope": [{"field": "feature", "key": "table_source", "op": "in", "values": ["augmented"]}],
             "examples": [e.model_dump() for e in bio_examples()]}
    report = client.post(f"{API}/cases/{BIO}/examples/scope", json=draft).json()
    assert [c["element"] for c in report["conditions"]] == ["applies_when[0]", "outside_scope[0]"]
    assert report["conditions"][0]["matches"] == 52
    assert len(report["in_scope"]) == 52 - report["conditions"][1]["matches"]


# ---- the agent: optional, never fabricated -----------------------------------------------------

def test_without_a_provider_the_agent_suggestion_is_unavailable_and_nothing_is_fabricated(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "openai_api_key", None)
    response = client.post(f"{API}/cases/{BIO}/examples/suggest-convention",
                           json={"convention": spec(BIO)["convention"], "examples": [e.model_dump() for e in bio_examples()]})
    assert response.status_code == 503 and "reviewer can still write" in response.json()["detail"]


def test_an_agent_suggestion_is_marked_as_the_agents_until_the_reviewer_changes_it(client, monkeypatch):
    item = spec(BIO)
    good = InterpretationBody.model_validate(item["interpretation"])
    with_exception = good.model_copy(update={"exceptions": [OccurrenceException(occurrence_id=by_header(BIO, "class")[0], reason="agent named it")]})
    fake = _FakeClient(with_exception)
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    real = compiler.propose
    monkeypatch.setattr("app.api.reference_planner.propose_interpretation", lambda *a, **k: real(*a, client=fake, **k))
    response = client.post(f"{API}/cases/{BIO}/examples/suggest-convention",
                           json={"convention": item["convention"], "examples": [e.model_dump() for e in bio_examples()]})
    assert response.status_code == 200, response.text
    suggestion = response.json()
    assert suggestion["body"]["exceptions"] == []  # the agent never names occurrences
    assert suggestion["proposed_by"]["prompt_version"].endswith("+examples-v1")
    sent = fake.calls[0]["input"]
    assert "examples" in json.loads(sent[1]["content"]) and "never quote them" in sent[0]["content"]
    authorize = lambda body: client.post(f"{API}/cases/{BIO}/convention-drafts/authorize", json={  # noqa: E731
        "convention": item["convention"], "body": body, "examples": [], "reason": "ok", "suggestion_id": suggestion["suggestion_id"]}).json()
    as_suggested = authorize(suggestion["body"])["interpretation"]["proposed_by"]
    assert (as_suggested["kind"], as_suggested["model"]) == ("agent", "test-model")
    edited = authorize({**suggestion["body"], "summary": "my words"})["interpretation"]["proposed_by"]
    assert (edited["kind"], edited["edited_from"]) == ("reviewer", "agent")


@pytest.mark.parametrize("judgment", ["applies", "does_not_apply", "unsure"])
def test_every_judgment_is_accepted_and_repeats_are_not(judgment):
    case = load_case(BIO)
    from app.reference_planner.examples import check_examples

    first = case.occurrences[0].id
    assert check_examples([Example(occurrence_id=first, judgment=judgment)], case) == []
    assert check_examples([Example(occurrence_id=first, judgment=judgment), Example(occurrence_id=first, judgment="applies")], case)
    assert convention_text(spec(BIO)["convention"])  # the fixture text is non-empty
