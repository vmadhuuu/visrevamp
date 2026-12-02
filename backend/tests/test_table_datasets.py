"""A real table population (MAmmoTab cells, GRASP links under review) in the common annotation
case model: real headers and context, no gold, and the same governed planner as text."""

import re

import pytest

from app.evaluation.reference_gold import load_gold
from app.reference_planner.cases import load_case, load_datasets
from app.reference_planner.planner import plan
from app.reference_planner.region_bridge import annotation_cases
from app.reference_planner.schemas import Decision

TABLES = [d for d in load_datasets() if d["modality"] == "table"]
CASES = [case_id for d in TABLES for case_id in d["cases"]]
GENERIC = re.compile(r"^\s*col(?:umn)?\s*\d+\s*$", re.IGNORECASE)


def decision(did, kind, scope, **extra) -> Decision:
    return Decision(id=did, kind=kind, scope=scope, rationale="test", **extra)


def test_a_table_dataset_is_integrated_with_its_gold_withheld():
    assert TABLES and CASES
    for dataset in TABLES:
        assert dataset["evaluation_withheld"] and dataset["annotator_panel"] is None
        assert [v["kind"] for v in dataset["annotation_versions"]] == ["prediction"]


@pytest.mark.parametrize("case_id", CASES)
def test_table_cells_keep_their_real_tables(case_id):
    case = load_case(case_id)
    assert case.medium == "table" and case.references == {}
    gold = load_gold(case_id)
    assert set(gold["labels"]) <= {o.id for o in case.occurrences}
    for o in case.occurrences:
        cell = o.cell
        assert cell.rows[cell.target_row_offset][cell.column_index] == o.surface
        header = cell.headers[cell.column_index]
        assert not any(GENERIC.fullmatch(h) for h in cell.headers)  # never an anonymised "colN"
        if header:  # a shown header is the source's own, checked
            assert cell.provenance["header_check"] == "verified source headers"
        else:  # a predeclared population keeps cells whose header the source does not verify: missing stays missing (empty)
            assert "predeclared" in case.provenance["selection"]
        assert o.features["column_header"] == header and o.document_id == cell.table_id
        assert o.predictions[0].source == case.working_reference and not o.references


@pytest.mark.parametrize("case_id", CASES)
def test_table_cases_open_as_their_real_tables(case_id):
    case = load_case(case_id)
    for o, item in zip(case.occurrences, annotation_cases(case), strict=True):
        assert item.table_context["headers"] == o.cell.headers and item.column_index == o.cell.column_index
        assert item.table_context["source_header_provenance"]["verified"] is bool(o.cell.headers[o.cell.column_index])  # the renderer's mark is truthful
        assert item.row_context["values"][item.column_index] == o.surface
        assert item.dataset_metadata["medium"] == "table"
        assert item.dataset_metadata["working_annotation_source"] == f"prediction:{case.working_reference}"


def heterogeneous_case():
    """The table case whose current links differ most across column headers (label-blind choice)."""
    def spread(case_id):
        case = load_case(case_id)
        return len({(o.features["column_header"], case.current(o).key()) for o in case.occurrences})
    return load_case(max(CASES, key=spread))


def test_multiple_plausible_targets_are_settled_by_scoped_human_decisions_per_column_header():
    """Heterogeneous population: one target per column header, each an explicit scoped decision.
    Nothing is generalised: a header no decision names keeps its links."""
    case = heterogeneous_case()
    surface = case.occurrences[0].surface
    by_header: dict[str, list] = {}
    for o in case.occurrences:
        by_header.setdefault(o.features["column_header"], []).append(o)
    headers = sorted(by_header, key=lambda h: (-len(by_header[h]), h))[:2]
    # Each header's cells get the candidate the evidence ranks first among those not current there.
    targets = {}
    for header in headers:
        o = by_header[header][0]
        targets[header] = next(c["label"] for c in o.predictions[0].candidates if c["label"]["id"] != case.current(o).id)
    decisions = [decision(f"h{i}", "explicit_label", {"kind": "subgroup", "surface": surface, "conditions": [
        {"field": "feature", "key": "column_header", "op": "equals", "value": header}]}, label=targets[header])
        for i, header in enumerate(headers)]
    p = plan(case, decisions)
    for o, outcome in zip(case.occurrences, p.outcomes, strict=True):
        header = o.features["column_header"]
        if header in targets:
            assert outcome.status in ("changed", "retained") and outcome.proposed.id == targets[header]["id"]
        else:
            assert outcome.status == "retained" and outcome.decided_by == []
    assert sum(p.counts.values()) == len(case.occurrences)


def test_table_conflicts_exceptions_and_abstention_behave_as_for_text():
    case = heterogeneous_case()
    first = case.occurrences[0]
    surface, table = first.surface, first.document_id
    other = next(c["label"] for c in first.predictions[0].candidates if c["label"]["id"] != case.current(first).id)
    scope = {"kind": "document", "document_ids": [table], "surface": surface}
    conflict = plan(case, [decision("a", "explicit_label", scope, label=other),
                           decision("b", "explicit_label", scope, label={"kind": "nil"})])
    assert {o.status for o in conflict.outcomes if o.occurrence_id == first.id} == {"conflicting"}
    excepted = plan(case, [decision("a", "explicit_label", scope, label=other, exclude_ids=[first.id])])
    kept = next(o for o in excepted.outcomes if o.occurrence_id == first.id)
    assert kept.status == "blocked" and kept.blocked[0].by == "exclusion"
    deferred = plan(case, [decision("a", "defer", scope)])
    assert next(o for o in deferred.outcomes if o.occurrence_id == first.id).status == "unresolved"


def test_table_preview_is_read_only_and_never_returns_gold(client):
    from sqlalchemy import func, select

    from app.db.models import Annotation, AnnotationCaseRecord, ReferenceDecision
    from app.db.session import SessionLocal

    client.post(f"/api/reference-plans/cases/{heterogeneous_case().id}/region")

    def state():
        with SessionLocal() as db:
            rows = db.scalars(select(AnnotationCaseRecord).order_by(AnnotationCaseRecord.id)).all()
            return ([db.scalar(select(func.count()).select_from(m)) for m in (Annotation, ReferenceDecision)],
                    [(r.id, r.current_prediction, r.candidate_entities) for r in rows])

    before = state()
    case = heterogeneous_case()
    first = case.occurrences[0]
    draft = {"kind": "explicit_label", "rationale": "this table means the other entity",
             "label": next(c["label"] for c in first.predictions[0].candidates if c["label"]["id"] != case.current(first).id),
             "scope": {"kind": "document", "document_ids": [first.document_id], "surface": first.surface}}
    response = client.post(f"/api/reference-plans/cases/{case.id}/preview", json={"draft_decisions": [draft]})
    assert response.status_code == 200 and response.json()["committed"] is False
    assert "mammotab-cea" not in response.text and "accepted_uris" not in response.text
    assert client.get(f"/api/reference-plans/cases/{case.id}/decisions").json() == []
    asked = client.post(f"/api/reference-plans/experimental/cases/{case.id}/verification-questions",
                        json={"draft": draft, "anchor_id": first.id})
    assert asked.status_code == 200 and "mammotab-cea" not in asked.text
    assert state() == before  # no annotation, annotation case or decision changed by preview or verification
    region = client.post(f"/api/reference-plans/cases/{case.id}/region")
    assert region.status_code == 200
    body = region.json()
    assert body["cases"][0]["table_context"]["headers"] == case.occurrences[0].cell.headers


def test_biodivtab_opens_through_views_1_to_4_with_its_gold_withheld(client):
    """BioDivTab: listed, loaded from its benchmark tables, under a baseline annotation run, open in
    the shared table context, and planned; its CEA gold is never in the case or in any response."""
    from pathlib import Path

    from app.reference_planner.cases import FIXTURES

    dataset = next(d for d in TABLES if d["id"] == "biodivtab-r3")
    assert dataset["evaluation_withheld"] == ["BioDivTab CEA ground truth"]
    case = load_case("biodivtab-actinobacteria")
    assert {o.features["table_source"] for o in case.occurrences} == {"original", "augmented"}  # authentic table included, labelled
    text = Path(FIXTURES / "biodivtab-actinobacteria.json").read_text()
    assert "biodivtab-cea" not in text and "accepted_uris" not in text
    assert set(load_gold(case.id)["labels"]) == {o.id for o in case.occurrences}  # the gold exists, elsewhere
    responses = [client.get("/api/reference-plans/datasets"),
                 client.get(f"/api/reference-plans/cases/{case.id}"),
                 client.post(f"/api/reference-plans/cases/{case.id}/region"),
                 client.post(f"/api/reference-plans/cases/{case.id}/preview", json={"draft_decisions": []})]
    for response in responses:
        assert response.status_code == 200, response.text
        assert "biodivtab-cea" not in response.text and "accepted_uris" not in response.text
