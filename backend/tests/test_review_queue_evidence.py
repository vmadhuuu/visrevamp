from app.db.models import AnnotationCaseRecord
from app.real_data.opportunities import _review_evidence


def test_queue_evidence_counts_assignments_and_deduplicates_candidate_identities():
    first = AnnotationCaseRecord(
        id="case-a",
        current_prediction={"uri": "http://www.wikidata.org/entity/Q1", "label": "First entity"},
        candidate_entities=[
            {"entity_id": "Q1", "label": "First entity"},
            {"uri": "https://www.wikidata.org/entity/Q1", "label": "Duplicate spelling"},
            {"entity_id": "Q2", "label": "Alternative", "description": "Another interpretation"},
            {"entity_id": "NIL"},
        ],
    )
    second = AnnotationCaseRecord(
        id="case-b", current_prediction={"entity_id": "Q1"}, candidate_entities=[]
    )
    third = AnnotationCaseRecord(
        id="case-c", current_prediction={"entity_id": "Q2"}, candidate_entities=[]
    )
    result = _review_evidence([first, second, third, first], total_count=3)
    assert result["observed_count"] == 3
    assert result["current_links"] == [
        {"id": "Q1", "label": "First entity", "description": None, "count": 2},
        {"id": "Q2", "label": "Alternative", "description": "Another interpretation", "count": 1},
    ]
    assert [item["id"] for item in result["candidates"]] == ["Q2", "Q1"]
    assert result["no_candidate_count"] == 2
    assert result["nil_count"] == result["missing_prediction_count"] == 0
    assert result["candidate_limit"] is None
    capped = _review_evidence([first, second, third], total_count=3, candidate_limit=8)
    assert capped["candidate_limit"] == 8
    assert len(capped["candidates"]) == 2  # Cap metadata does not invent eight candidates.


def test_queue_evidence_keeps_nil_missing_predictions_and_unavailable_cases_distinct():
    cases = [
        AnnotationCaseRecord(
            id="nil",
            current_prediction={"entity_id": "NIL"},
            candidate_entities=[{"entity_id": "Q1"}],
        ),
        AnnotationCaseRecord(id="absent", current_prediction=None, candidate_entities=[]),
        AnnotationCaseRecord(
            id="empty", current_prediction={}, candidate_entities=[{"label": "No identity"}]
        ),
    ]
    result = _review_evidence(cases, total_count=4)
    assert result["total_count"] == 4
    assert result["observed_count"] == 3
    assert result["nil_count"] == 1
    assert result["missing_prediction_count"] == 2
    assert result["no_candidate_count"] == 2
    assert result["current_links"] == []
    assert len(result["candidates"]) == 1
