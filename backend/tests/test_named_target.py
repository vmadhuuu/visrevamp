"""A convention may NAME its target entity instead of describing it.

Seen live (Reddit "people", 2026-11-11): "The generic plural "people" links to people (Wikidata Q2472587)" could
only be expressed as constraints that single the entity out, and no type+relation does for people (Wikidata
types it as a "name"). The AI wrote "P31 = Q2472587" (matching five ethnic groups) or "a group of humans that
is a group of humans" (thousands), so every occurrence abstained: 0 repairs, 58 of 58 in scope. A named target
is proposed as named; its own Wikidata statements must still carry the label it is named by (a mistyped or
invented id is never proposed) and any type or relation the reading states.
"""

import copy

import pytest
from pydantic import ValidationError
from test_convention_compilation import spec
from test_kg_cache import CURRENCY, FED, USD, FakeWikidata

from app.reference_planner.cases import load_case
from app.reference_planner.compilation import evaluate
from app.reference_planner.interpretation import InterpretationBody
from app.reference_planner.interpretations import convention_text


def _named(entity: dict, **target) -> InterpretationBody:
    body = copy.deepcopy(spec("reddit-el-money")["interpretation"])
    body["target"] = {"description": "the United States dollar", "entity": entity, "instance_of": [], "constraints": [], "clause": "", **target}
    return InterpretationBody.model_validate(body)


def _evaluate(body: InterpretationBody, kg):
    item = spec("reddit-el-money")
    case = load_case(item["case_id"])
    return case, evaluate(case, "c", convention_text(item["convention"]), body, kg, [])


def test_a_named_target_is_proposed_as_named_without_a_search_and_verified_on_its_own_statements():
    kg = FakeWikidata()
    case, result = _evaluate(_named({"id": USD, "label": "United States dollar"}), kg)
    in_scope = [a for a in result.assessments if a.applicability.status == "in_scope"]
    assert in_scope and kg.select_calls == 0
    assert {a.proposal.id for a in in_scope} == {USD}
    for assessment in in_scope:
        identity = [o for o in assessment.obligations if o.kind == "identity"]
        assert [(o.status, o.basis) for o in identity] == [("passed", "convention")]
    changed = {a.occurrence_id for a in in_scope if a.eligibility.status == "eligible"}
    assert changed == {o.id for o in case.occurrences if case.current(o).id != USD} & {a.occurrence_id for a in in_scope}


def test_a_named_entity_whose_wikidata_label_differs_is_never_proposed():
    _, result = _evaluate(_named({"id": USD, "label": "euro"}), FakeWikidata())
    assert all(a.proposal is None for a in result.assessments)
    reasons = {o.detail for a in result.assessments for o in a.obligations if o.kind == "target"}
    assert reasons == {"no target established: the convention names Q4917 as “euro”, but that entity is “United States dollar”; none is chosen"}
    assert [(c["id"], c["ok"]) for c in result.entity_checks] == [(USD, False)]


def test_a_type_the_named_entity_does_not_have_fails_verification():
    _, result = _evaluate(_named({"id": USD, "label": "United States dollar"}, instance_of=[{"id": "Q5", "label": "human"}]), FakeWikidata())
    in_scope = [a for a in result.assessments if a.applicability.status == "in_scope"]
    assert in_scope and all(a.obligations_status == "failed" for a in in_scope)
    assert all(a.eligibility.status != "eligible" for a in in_scope)


def test_a_target_must_name_its_entity_or_constrain_it():
    with pytest.raises(ValidationError, match="names its entity"):
        _named(None)  # type: ignore[arg-type]


def test_the_compiler_checks_a_named_entity_on_wikidata():
    from app.reference_planner.compiler import relation_issues

    class Live(FakeWikidata):
        client = object()  # a live KG (relation checks only run against one)

    assert relation_issues(_named({"id": USD, "label": "United States dollar"}), Live()) == ([], True)
    (wrong,), _ = relation_issues(_named({"id": USD, "label": "euro"}), Live())
    assert wrong["message"] == "Q4917 is “United States dollar” in Wikidata, not “euro”."
    (typed,), _ = relation_issues(_named({"id": USD, "label": "United States dollar"}, instance_of=[{"id": "Q5", "label": "human"}]), Live())
    assert typed["message"] == "United States dollar (Q4917) is not a human in Wikidata." and f"currency ({CURRENCY})" in typed["detail"]
    stated = {"properties": ["P562"], "compare": "entity", "clause": "", "value": {"source": "literal", "entity": {"id": FED, "label": "Federal Reserve System"}}}
    assert relation_issues(_named({"id": USD, "label": "United States dollar"}, constraints=[stated]), Live())[0] == []
    other = copy.deepcopy(stated) | {"properties": ["P17"]}
    (missing,), _ = relation_issues(_named({"id": USD, "label": "United States dollar"}, constraints=[other]), Live())
    assert missing["element"] == "target.constraints[0]" and "has no P17 = Federal Reserve System" in missing["message"]
