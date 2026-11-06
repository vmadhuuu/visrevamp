"""Compliance semantics, human-decision precedence and safe predicates (Milestone 3).

Separate axes per occurrence (applicability, obligations, evidence, conflicts, semantic adjudication,
eligibility), and the precedence rules of docs/decisions.md 257: a saved human decision is never
overwritten by a compiled proposal, contradictions are never resolved by ordering, and a preview
changes nothing. Fixtures: reviewer-authored interpretations and recorded Wikidata answers.
"""

import json
from hashlib import sha256

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from test_convention_compilation import API, SLICES, by_id, kg, run, spec

from app.db.models import AnnotationCaseRecord, ReferenceDecisionVersion
from app.db.session import SessionLocal
from app.reference_planner.cases import load_case
from app.reference_planner.compilation import OtherConvention
from app.reference_planner.interpretation import (
    FIELD_LIMIT,
    InterpretationBody,
    Predicate,
    holds,
    validate_for_case,
)
from app.reference_planner.schemas import Decision, Label, Scope

DODGERS = Label(kind="entity", id="Q334634", title="Los Angeles Dodgers")
COUNTRY = Label(kind="entity", id="Q21", title="England")
CRICKET_TEAM = Label(kind="entity", id="Q1321565", title="England cricket team")


def decision(did, kind="explicit_label", label=None, scope=None, exclude=(), convention_id=None):
    return Decision(id=did, kind=kind, label=label, scope=scope, exclude_ids=list(exclude), rationale="a reviewer's decision",
                    convention_id=convention_id)


def other(name: str, body: dict | None = None, compiled: bool = True) -> OtherConvention:
    return OtherConvention(id="conv_other", body=InterpretationBody.model_validate(body or spec(name)["interpretation"]),
                           kg=kg(name) if compiled else None)


# ---- 1. Human decision versus compiled proposal --------------------------------------------------

def test_a_broader_human_decision_is_never_overridden_by_a_more_specific_compiled_proposal():
    """Before Milestone 3 an annotation-scope proposal silently outranked a reviewer's document decision."""
    human = decision("dec_human", label=DODGERS, scope=Scope(kind="document", document_ids=["SDQMMGHJ"], surface="Los Angeles"))
    result = run("mammotab-los-angeles", saved=[human])
    cell = by_id(result, "mammotab:SDQMMGHJ:1:6")
    assert cell.eligibility.status == "not_eligible" and cell.planner_status == "retained"
    assert cell.resulting.id == "Q334634" and cell.assessed == "human_decision"
    conflict = next(c for c in cell.conflicts if c.kind == "human_decision")
    assert (conflict.ids, conflict.resolution) == (["dec_human"], "human_decision_prevails")
    assert cell.obligations_status == "failed"  # the human's label does not meet the convention: shown, not overridden
    assert result.precedence["preserved"] and result.summary["proposed_changes"] == 0
    assert not any("SDQMMGHJ" in oid for d in result.drafts for oid in d.scope.occurrence_ids)


def test_a_human_decision_that_already_gives_the_proposed_target_is_no_change():
    season = by_id(run("mammotab-los-angeles"), "mammotab:SDQMMGHJ:1:6").proposal
    human = decision("dec_season", label=season, scope=Scope(kind="annotation", occurrence_ids=["mammotab:SDQMMGHJ:1:6"]))
    cell = by_id(run("mammotab-los-angeles", saved=[human]), "mammotab:SDQMMGHJ:1:6")
    assert cell.eligibility.status == "no_change"
    assert next(c for c in cell.conflicts if c.kind == "human_decision").resolution == "consistent"


def test_contradictory_human_decisions_stay_unresolved_and_are_not_ordered():
    a = decision("dec_a", label=DODGERS, scope=Scope(kind="annotation", occurrence_ids=["mammotab:SDQMMGHJ:13:3"]))
    b = decision("dec_b", kind="confirm_current", scope=Scope(kind="annotation", occurrence_ids=["mammotab:SDQMMGHJ:13:3"]))
    b_label = decision("dec_c", label=Label(kind="entity", id="Q743309", title="Los Angeles Angels"),
                       scope=Scope(kind="annotation", occurrence_ids=["mammotab:SDQMMGHJ:13:3"]))
    for saved in ([a, b_label], [b_label, a], [a, b, b_label]):
        cell = by_id(run("mammotab-los-angeles", saved=saved), "mammotab:SDQMMGHJ:13:3")
        conflict = next(c for c in cell.conflicts if c.kind == "human_conflict")
        assert conflict.resolution == "unresolved" and cell.eligibility.status == "not_eligible"
        assert cell.planner_status == "conflicting"


def test_a_human_decisions_label_is_checked_against_the_convention_without_being_replaced():
    country = decision("dec_country", label=COUNTRY, scope=Scope(kind="document", document_ids=["aida-doc:1054"], surface="England"))
    result = run("england", saved=[country])
    cell = by_id(result, "aida:1054:4")
    assert (cell.planner_status, cell.resulting.id, cell.assessed) == ("changed", "Q21", "human_decision")
    assert cell.obligations_status == "failed" and cell.eligibility.status == "not_eligible"
    assert result.precedence["preserved"]


# ---- 2. Approved exception versus convention -------------------------------------------------------

def test_an_approved_exception_to_a_decision_implementing_the_convention_is_respected():
    implementing = decision("dec_impl", label=CRICKET_TEAM, scope=Scope(kind="document", document_ids=["aida-doc:1054"], surface="England"),
                            exclude=["aida:1054:4"], convention_id="conv_test")
    result = run("england", saved=[implementing])
    excepted = by_id(result, "aida:1054:4")
    exception = next(c for c in excepted.conflicts if c.kind == "approved_exception")
    assert "implements this convention" in exception.detail and exception.resolution == "human_decision_prevails"
    assert excepted.eligibility.status == "not_eligible" and excepted.planner_status == "retained"
    assert result.precedence["preserved"]


# ---- 3. Overlapping and conflicting conventions ------------------------------------------------------

def test_an_overlapping_convention_with_the_same_target_is_consistent():
    cell = by_id(run("england", others=[other("england")]), "aida:1078:4")
    overlap = next(c for c in cell.conflicts if c.kind == "convention_overlap")
    assert overlap.resolution == "consistent" and cell.eligibility.status == "eligible"


def test_an_overlapping_convention_with_another_target_is_an_unresolved_conflict():
    body = spec("england")["interpretation"]
    body["target"]["constraints"][1]["value"]["map"][1]["entity"] = {"id": "Q5849", "label": "rugby union"}  # SOCCER → rugby union
    result = run("england", others=[other("england", body)])
    cell = by_id(result, "aida:1078:4")
    overlap = next(c for c in cell.conflicts if c.kind == "convention_overlap")
    assert overlap.resolution == "unresolved" and "resolves to Q378628" in overlap.detail
    assert cell.eligibility.status == "not_eligible" and result.summary["proposed_changes"] == 0


def test_an_overlapping_convention_that_was_never_compiled_is_unresolved_not_assumed_compatible():
    cell = by_id(run("england", others=[other("england", compiled=False)]), "aida:1078:4")
    assert next(c for c in cell.conflicts if c.kind == "convention_overlap").resolution == "unresolved"
    assert cell.eligibility.status == "not_eligible"


# ---- 4. Out-of-scope and indeterminate applicability ------------------------------------------------

def test_a_field_the_occurrence_lacks_makes_applicability_indeterminate_not_out_of_scope():
    body = spec("mammotab-los-angeles")["interpretation"]
    body["applies_when"] = body["applies_when"][:1]  # only "the row's Year is a year"
    result = run("mammotab-los-angeles", body=body)
    concert = by_id(result, "mammotab:2YJWEWJG:30:1")  # a tour table with no Year column
    assert concert.applicability.status == "indeterminate" and concert.eligibility.status == "not_eligible"
    assert "applicability cannot be established" in concert.eligibility.reasons
    assert result.summary["applicability"]["indeterminate"] > 0 and result.precedence["preserved"]


# ---- 5. Missing or contradictory evidence ------------------------------------------------------------

def test_missing_kg_statements_make_obligations_indeterminate_and_the_proposal_ineligible():
    replay = kg("mammotab-los-angeles")
    season = by_id(run("mammotab-los-angeles"), "mammotab:SDQMMGHJ:1:6").proposal.id
    replay.entities = {k: v for k, v in replay.entities.items() if k != season}
    item = spec("mammotab-los-angeles")
    from app.reference_planner.compilation import evaluate
    from app.reference_planner.interpretations import convention_text

    result = evaluate(load_case(item["case_id"]), "conv_test", convention_text(item["convention"]),
                      InterpretationBody.model_validate(item["interpretation"]), replay, [])
    cell = by_id(result, "mammotab:SDQMMGHJ:1:6")
    assert cell.obligations_status == "indeterminate" and cell.evidence.status == "insufficient"
    assert cell.eligibility.status == "not_eligible"


def test_passed_obligations_with_a_semantically_wrong_target_are_never_called_correct():
    """AIDA England: "the European championship in England" passes every encoded obligation for the
    national football team, yet the country is meant. CleanCoNLL (reviewer-visible) contradicts it, so
    it needs review; nothing claims semantic correctness."""
    cell = by_id(run("england"), "aida:1113:12")
    assert cell.obligations_status == "passed"
    assert cell.semantic.status == "not_performed" and "does not establish that the link is correct" in cell.semantic.note
    assert cell.evidence.status == "contradictory"
    assert any(i.kind == "human_reference" and i.stance == "contradicts" and "cleanconll" in i.source for i in cell.evidence.items)
    assert cell.eligibility.status == "needs_review" and cell.planner_status == "retained"
    assert "correct" not in json.dumps(cell.model_dump(exclude={"semantic"})).lower()


# ---- 6. Invalid or unsafe predicates ----------------------------------------------------------------

@pytest.mark.parametrize("predicate, message", [
    ({"field": "context", "op": "matches", "values": ["(a+)+$"]}, "Input should be"),  # no regular expressions at all
    ({"field": "context", "op": "contains", "values": ["x" * 121]}, "printable characters"),
    ({"field": "context", "op": "contains", "values": ["a\\x00b"]}, "printable characters"),
    ({"field": "context", "op": "is_year", "values": ["1999"]}, "takes no operands"),
    ({"field": "context", "op": "has_word", "values": ["--"]}, "at least one word"),
    ({"field": "row", "op": "exists"}, "need a key"),
])
def test_unsafe_or_malformed_predicates_are_rejected(predicate, message):
    with pytest.raises(ValidationError, match=message):
        Predicate.model_validate({**predicate, "values": [v.replace("\\x00", "\x00") for v in predicate.get("values", [])]})


def test_predicates_reading_fields_the_case_cannot_have_are_rejected():
    england = InterpretationBody.model_validate(spec("england")["interpretation"])
    assert validate_for_case(england, load_case("england")) == []
    body = spec("england")["interpretation"]
    body["applies_when"].append({"field": "row", "key": "Year", "op": "is_year", "values": [], "clause": ""})
    body["applies_when"].append({"field": "feature", "key": "column_header", "op": "in", "values": ["x"], "clause": ""})
    errors = validate_for_case(InterpretationBody.model_validate(body), load_case("england"))
    assert any("only for table cells" in e for e in errors) and any("no feature “column_header”" in e for e in errors)
    table = spec("mammotab-los-angeles")["interpretation"]
    table["applies_when"][0]["key"] = "Season"
    assert any("no column header “Season”" in e for e in validate_for_case(InterpretationBody.model_validate(table), load_case("mammotab-los-angeles")))


def test_matching_reads_a_bounded_prefix_of_a_field_and_is_word_aligned():
    occurrence = load_case("england").occurrences[0].model_copy(update={"context": {"left": "a " * 500_000, "right": "1996-08-31 x"}})
    assert holds(Predicate(field="before", op="has_word", values=["needle"]), occurrence) is False  # bounded, not scanned to the end
    assert holds(Predicate(field="after", op="starts_with_date"), occurrence) is True
    within = occurrence.model_copy(update={"context": {"left": "it happened within", "right": ""}})
    assert holds(Predicate(field="before", op="ends_with", values=["in"]), within) is False  # "within" is not the word "in"
    assert FIELD_LIMIT <= 4000


def test_the_api_rejects_an_unsupported_interpretation_before_storing_it(client):
    item = spec("england")
    created = client.post(f"{API}/cases/england/conventions", json=item["convention"]).json()
    client.post(f"{API}/conventions/{created['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    regex = json.loads(json.dumps(item["interpretation"]))
    regex["outside_scope"][0] = {"field": "after", "op": "matches", "values": ["^\\\\d+"], "clause": ""}
    assert client.post(f"{API}/conventions/{created['id']}/interpretations", json=regex).status_code == 422
    row = json.loads(json.dumps(item["interpretation"]))
    row["applies_when"][0] = {"field": "row", "key": "Year", "op": "is_year", "values": [], "clause": ""}
    response = client.post(f"{API}/conventions/{created['id']}/interpretations", json=row)
    assert response.status_code == 422 and "only for table cells" in response.json()["detail"]
    assert client.get(f"{API}/conventions/{created['id']}/interpretations").json() == []


# ---- 7. Non-mutating previews, text and table --------------------------------------------------------

def _state():
    with SessionLocal() as db:
        records = db.scalars(select(AnnotationCaseRecord).order_by(AnnotationCaseRecord.id)).all()
        annotations = sha256(json.dumps([(r.id, r.current_prediction) for r in records], sort_keys=True, default=str).encode()).hexdigest()
        return annotations, len(records), len(db.scalars(select(ReferenceDecisionVersion)).all())


@pytest.mark.parametrize("name", SLICES)
def test_compile_and_preview_never_change_an_annotation_or_a_decision(client, monkeypatch, name):
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg(name))
    case_id = spec(name)["case_id"]
    client.post(f"{API}/cases/{case_id}/region")  # the workspace population exists, as in the app
    fixture = load_case(case_id).model_dump_json()
    created = client.post(f"{API}/cases/{case_id}/conventions", json=spec(name)["convention"]).json()
    client.post(f"{API}/conventions/{created['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    interpretation = client.post(f"{API}/conventions/{created['id']}/interpretations", json=spec(name)["interpretation"]).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
    before = _state()
    assert before[1] >= len(load_case(case_id).occurrences)  # the population's annotation records are in the hash
    compiled = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).json()
    assert compiled["precedence"]["preserved"] and compiled["plan"]["committed"] is False
    client.get(f"{API}/interpretations/{interpretation['id']}/compilation")
    client.get(f"{API}/compilations/{compiled['id']}")
    assert _state() == before
    assert load_case(case_id).model_dump_json() == fixture
