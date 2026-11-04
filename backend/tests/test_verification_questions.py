"""EXPERIMENTAL decision-sensitive verification: questions whose answers change downstream outcomes,
planned counterfactually, read-only, from observable evidence only."""

from sqlalchemy import func, select

from app.db.models import ReferenceDecision, RiskRegion
from app.db.session import SessionLocal
from app.evaluation.reference_gold import load_gold
from app.reference_planner.cases import load_case
from app.reference_planner.experimental.verification import DRAFT_ID, verification_questions
from app.reference_planner.planner import plan
from app.reference_planner.schemas import Decision, DecisionDraft, Scope

UK_LIBERAL = {"kind": "entity", "id": "Q622441", "title": "Liberal Party"}


def corpus_draft(case, label) -> DecisionDraft:
    surface = case.occurrences[0].surface
    return DecisionDraft(kind="explicit_label", label=label, rationale="one party everywhere",
                         scope={"kind": "corpus", "surface": surface, "justification": "a guess to verify"})


def amended(case, draft: DecisionDraft, anchor_id: str, amendment: dict) -> DecisionDraft:
    """The amendment as View 3's form applies it (exceptions added, or the anchored scope choice)."""
    anchor = next(o for o in case.occurrences if o.id == anchor_id)
    if amendment["kind"] == "exceptions":
        return draft.model_copy(update={"exclude_ids": sorted({*draft.exclude_ids, *amendment["add"]})})
    choice = amendment["scope"]
    scope = {"annotation": {"kind": "annotation", "occurrence_ids": [anchor.id]},
             "document": {"kind": "document", "document_ids": [anchor.document_id], "surface": anchor.surface},
             "corpus": {"kind": "corpus", "surface": anchor.surface, "justification": "j"}}.get(choice)
    if choice == "group":
        feature = amendment["grouping_key"].removeprefix("feature:")
        scope = {"kind": "subgroup", "surface": anchor.surface,
                 "conditions": [{"field": "feature", "key": feature, "op": "equals", "value": anchor.features[feature]}]}
    return draft.model_copy(update={"scope": Scope.model_validate(scope)})


def test_each_answer_is_a_counterfactual_plan_of_an_amendment_view_3_can_express():
    case = load_case("mammotab-liberal")
    draft, anchor = corpus_draft(case, UK_LIBERAL), case.occurrences[0].id
    result = verification_questions(case, [], draft, anchor)
    assert result["experimental"] is True and result["questions"]
    base = {o.occurrence_id: o for o in plan(case, [Decision(**draft.model_dump(), id=DRAFT_ID)]).outcomes}
    for question in result["questions"]:
        assert question["divergence"] > 0 and len(question["answers"]) >= 2
        assert [a for a in question["answers"] if a["amendment"] is None][0]["changes"] == []
        for answer in question["answers"]:
            if answer["amendment"] is None:
                continue
            assert answer["amendment"]["kind"] in ("exceptions", "scope")
            again = plan(case, [Decision(**amended(case, draft, anchor, answer["amendment"]).model_dump(), id=DRAFT_ID)])
            differs = sorted(o.occurrence_id for o in again.outcomes
                             if (o.status, o.proposed) != (base[o.occurrence_id].status, base[o.occurrence_id].proposed))
            assert differs == answer["changes"]


def test_a_heterogeneous_population_is_asked_about_the_split_the_evidence_draws_not_about_undoing_everything():
    """'Liberal' links several parties across tables; a blanket target is questioned per layout, where
    the AI's own current links already differ, not by "only this mention?" (which undoes it all)."""
    case = load_case("mammotab-liberal")
    result = verification_questions(case, [], corpus_draft(case, UK_LIBERAL), case.occurrences[0].id)
    top = result["questions"][0]
    assert top["kind"] == "exception" and "only this mention" not in top["prompt"]
    current = {o.occurrence_id: o.current.key() for o in plan(case, []).outcomes}
    shares = [sum(current[i] == key for i in top["affected"]) / len(top["affected"]) for key in set(current.values())]
    assert max(shares) >= 0.8  # the question's mentions currently share one link
    assert any("unlike most of the other changed mentions" in reason for reason in top["reasons"])
    # Distinct questions split distinct mentions; the result is deterministic.
    assert len({frozenset(q["affected"]) for q in result["questions"]}) == len(result["questions"])
    assert verification_questions(case, [], corpus_draft(case, UK_LIBERAL), case.occurrences[0].id) == result
    for q in result["questions"]:
        assert not any(word in " ".join(q["reasons"]) for word in ("error", "wrong", "correct"))


def test_a_draft_that_changes_nothing_is_asked_only_how_far_its_intent_reaches():
    case = load_case("mammotab-liberal")
    first = case.occurrences[0]
    keep = DecisionDraft(kind="explicit_label", label=case.current(first).model_dump(), rationale="as it is",
                         scope={"kind": "annotation", "occurrence_ids": [first.id]})
    questions = verification_questions(case, [], keep, first.id)["questions"]
    assert {q["kind"] for q in questions} <= {"scope"}  # nothing changes, so there is no exception to ask about
    for q in questions:  # widening it would change mentions the AI currently links elsewhere
        assert all(case.current(next(o for o in case.occurrences if o.id == i)).key() != case.current(first).key()
                   for i in q["affected"])


def test_the_endpoint_is_read_only_and_never_returns_gold(client):
    def count(model) -> int:
        with SessionLocal() as db:
            return db.scalar(select(func.count()).select_from(model))

    case = load_case("mammotab-liberal")
    before = (count(ReferenceDecision), count(RiskRegion))
    body = {"draft": corpus_draft(case, UK_LIBERAL).model_dump(exclude_none=True), "anchor_id": case.occurrences[0].id}
    response = client.post(f"/api/reference-plans/experimental/cases/{case.id}/verification-questions", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["questions"] and (count(ReferenceDecision), count(RiskRegion)) == before
    for source in load_gold(case.id)["sources"]:
        assert source not in response.text
    bad = client.post(f"/api/reference-plans/experimental/cases/{case.id}/verification-questions", json={**body, "anchor_id": "nope"})
    assert bad.status_code == 422
