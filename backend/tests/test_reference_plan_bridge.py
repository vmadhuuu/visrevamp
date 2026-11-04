"""The reference-planner region bridge: OSCE and Wall Street opened as ordinary review regions.

The bridge writes only the review population; it never writes a repair boundary or a reference
decision, and its cases are never sent to the Enquiry Lens provider.
"""

import pytest
from sqlalchemy import func, select

import app.evidence_questions as evidence_questions
from app.db.models import AnnotationCaseRecord, ReferenceDecision, RepairBoundary, RiskRegion
from app.db.session import SessionLocal
from app.reference_planner.cases import load_case
from app.reference_planner.region_bridge import BridgeDriftError, annotation_cases, region_id


def _count(model) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


def test_occurrences_become_cases_with_the_working_annotation_and_sourced_candidates():
    case = load_case("wall-street")
    cases = {c.annotation_id: c for c in annotation_cases(case)}
    assert len(cases) == 10 and {c.dataset_id for c in cases.values()} == {"reference-planner-aida-dev"}
    first = cases["reference-plan:aida:1008:0"]
    # current_predicted_entity carries the working annotation (the AIDA reference), and says so.
    assert first.current_predicted_entity.entity_id == case.occurrences[0].references["aida"].id == "Q13677"
    assert first.dataset_metadata["working_annotation_source"] == "reference:aida"
    sources = {c.entity_id: c.evidence["sources"] for c in first.candidate_entities}
    assert sources == {"Q11690": ["cleanconll", "refined"], "Q13677": ["aida", "prior_linker"]}
    assert first.candidate_entities[0].evidence["source_kinds"] == {"cleanconll": "reference", "refined": "prediction"}
    # One table per document, rows in reading order, neighbours only from the same document.
    doc_1008 = sorted((c for c in cases.values() if c.table_id == "reference-plan:aida-doc:1008"), key=lambda c: c.row_index)
    assert [c.row_index for c in doc_1008] == list(range(len(doc_1008)))
    assert [int(c.annotation_id.rsplit(":", 1)[1]) for c in doc_1008] == sorted(
        int(c.annotation_id.rsplit(":", 1)[1]) for c in doc_1008)
    middle = doc_1008[2]
    rows = middle.row_context["neighboring_rows"]
    assert rows[middle.row_context["target_row_offset"]] == middle.row_context["values"]
    assert middle.row_context["values"][1] == "Wall Street"


def test_a_nil_working_annotation_is_shown_as_no_link_not_as_a_prediction():
    cases = annotation_cases(load_case("osce"))
    nil = next(c for c in cases if c.annotation_id == "reference-plan:aida:1034:6")
    assert nil.current_predicted_entity is None
    assert "refined" in nil.risk_signals["disputing_sources"] and nil.review_status == "flagged"


def test_region_endpoint_is_idempotent_and_writes_only_the_review_population(client):
    before = {m: _count(m) for m in (RiskRegion, AnnotationCaseRecord, RepairBoundary, ReferenceDecision)}
    first = client.post("/api/reference-plans/cases/osce/region")
    assert first.status_code == 200, first.text
    again = client.post("/api/reference-plans/cases/osce/region")
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"] == region_id("osce")
    body = first.json()
    assert body["metadata"]["reference_plan_case"] == "osce" and len(body["cases"]) == 11
    assert body["metadata"]["primary_case_id"] in body["case_ids"]
    added = {m: _count(m) - n for m, n in before.items()}
    assert added == {RiskRegion: 1, AnnotationCaseRecord: 11, RepairBoundary: 0, ReferenceDecision: 0}
    assert client.post("/api/reference-plans/cases/unknown/region").status_code == 404


def test_a_region_built_from_other_fixture_content_is_not_reused_silently(client):
    client.post("/api/reference-plans/cases/osce/region")
    with SessionLocal() as db:
        region = db.get(RiskRegion, region_id("osce"))
        region.metadata_json = {**region.metadata_json, "case_digest": "stale"}
        db.commit()
    assert client.post("/api/reference-plans/cases/osce/region").status_code == 409


def test_repair_impact_follows_the_regions_dataset_not_the_selected_dataset_key(client):
    region = client.post("/api/reference-plans/cases/wall-street/region").json()
    seed = next(c for c in region["cases"] if c["annotation_id"] == region["metadata"]["primary_case_id"])
    target = seed["candidate_entities"][0]
    correction = {"target_case_id": seed["annotation_id"], "task_type": "CEA", "surface_value": seed["surface_value"],
                  "decision": "replace", "current_entity": seed["current_predicted_entity"],
                  "proposed_entity": {k: target[k] for k in ("entity_id", "uri", "label", "kg_source")},
                  "selection_source": "candidate"}
    # The page's default dataset key is mammotab25; this used to 404 for any non-MAmmoTab region.
    for key in ("mammotab25", "toughtables", "unknown"):
        response = client.post("/api/consequence-projections", json={
            "dataset_key": key, "region_id": region["id"], "seed_annotation_id": seed["annotation_id"],
            "proposed_correction": correction})
        assert response.status_code == 200, (key, response.text)
        assert response.json()["would_change"]["value"] == 1


def test_bridged_cases_never_reach_the_enquiry_lens_provider(client, monkeypatch):
    class Enabled:
        enable_evidence_detective = True
        openai_api_key = "configured"

    def forbidden(*args, **kwargs):
        raise AssertionError("provider called for a reference-planner case")

    monkeypatch.setattr(evidence_questions, "get_settings", lambda: Enabled())
    monkeypatch.setattr(evidence_questions, "_draft_with_ai", forbidden)
    response = client.post("/api/evidence-questions", json={
        "annotation_id": "reference-plan:aida:1008:0", "table_id": "reference-plan:aida-doc:1008", "row_index": 0,
        "column_index": 1, "surface_value": "Wall Street", "headers": ["Before", "Mention", "After"],
        "values": ["a", "Wall Street", "c"], "candidates": [{"id": "Q11690", "label": "Wall Street"},
                                                            {"id": "Q13677", "label": "New York Stock Exchange"}]})
    assert response.status_code == 200 and response.json()["mode"] == "unavailable"
    assert response.json()["unavailable_reason"] == "policy"  # intentional: the UI shows a quiet note, not Retry


def test_an_ai_run_as_the_working_annotation_is_labelled_as_a_prediction():
    """A case with one AI source and no reference (Washington): the label under repair is ReFinED's."""
    case = load_case("washington")
    assert list(case.references) == ["refined"]
    first = annotation_cases(case)[0]
    assert first.dataset_metadata["working_annotation_source"] == "prediction:refined"
    assert first.dataset_metadata["working_annotation_label"] == "Working (AI: ReFinED)"
    assert all(kind == "prediction" for c in first.candidate_entities for kind in c.evidence["source_kinds"].values())


def test_a_drifted_region_is_refreshed_in_place_only_explicitly_and_never_under_a_saved_boundary(client):
    from app.reference_planner.region_bridge import refresh_region

    client.post("/api/reference-plans/cases/osce/region")
    with SessionLocal() as db:
        region = db.get(RiskRegion, region_id("osce"))
        region.metadata_json = {**region.metadata_json, "case_digest": "stale"}
        first = db.get(AnnotationCaseRecord, region.case_ids[0])
        first.candidate_entities = [{"entity_id": "leaked"}]
        db.commit()
    assert client.post("/api/reference-plans/cases/osce/region").status_code == 409  # never silently
    with SessionLocal() as db:
        before = {m: _count(m) for m in (RiskRegion, AnnotationCaseRecord, RepairBoundary, ReferenceDecision)}
        region = refresh_region(db, load_case("osce"))
        assert region.metadata_json["previous_case_digests"] == ["stale"]
        assert db.get(AnnotationCaseRecord, region.case_ids[0]).candidate_entities != [{"entity_id": "leaked"}]
        assert {m: _count(m) for m in before} == before  # rewritten in place: nothing added or removed
    assert client.post("/api/reference-plans/cases/osce/region").status_code == 200
    with SessionLocal() as db:
        region = db.get(RiskRegion, region_id("osce"))
        region.metadata_json = {**region.metadata_json, "case_digest": "stale"}
        db.add(RepairBoundary(id="b1", source_risk_region_id=region.id))
        db.commit()
        with pytest.raises(BridgeDriftError, match="saved repair boundaries"):
            refresh_region(db, load_case("osce"))
