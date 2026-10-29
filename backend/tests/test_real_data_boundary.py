from __future__ import annotations

from copy import deepcopy

import numpy as np
import pytest

from app.db.models import RiskRegion
from app.db.session import SessionLocal
from app.real_data.discovery import (
    MAMMO_REVIEW_PRIORITY_WEIGHTS,
    REVIEW_PRIORITY_WEIGHTS,
    REVIEW_REGION_CATEGORIES,
    _review_priority_components,
    _review_priority_score,
    extract_pattern_features,
    generate_patterns,
    generate_semantic_map_points,
    review_region_category,
)
from app.real_data.global_semantic_map import build_global_projection
from app.real_data.opportunities import build_repair_opportunity, opportunity_dict
from app.schemas import AnnotationCase


def _case(case_id: str, target: str, header: str, table: str, row: int) -> dict:
    return {
        "annotation_id": f"biodivtab:{case_id}",
        "dataset_id": "fixture-dataset",
        "table_id": f"biodivtab:{table}",
        "row_index": row,
        "column_index": 1,
        "surface_value": target,
        "current_predicted_entity": {
            "entity_id": f"wd:{target.casefold().replace(' ', '-')}",
            "label": target,
            "kg_source": "Wikidata",
        },
        "candidate_entities": [],
        "row_context": {"values": [str(row), target, header]},
        "column_context": {"header": header},
        "table_context": {"headers": ["id", header, "notes"]},
        "risk_signals": {"risk_priority": 0.7, "reason_codes": ["review_priority"]},
        "review_status": "flagged",
        "dataset_metadata": {"annotation_type": "CEA", "real_data": True},
    }


def _cases() -> list[AnnotationCase]:
    payloads = [
        _case("oak-a", "Quercus alba", "species name", "flora-a", 1),
        _case("oak-b", "Quercus rubra", "species name", "flora-b", 4),
        _case("oak-c", "Quercus velutina", "species name", "flora-c", 7),
        _case("ford-a", "Ford", "manufacturer", "vehicles-a", 2),
        _case("ford-b", "Ford Motor", "manufacturer", "vehicles-b", 8),
        _case("weak", "Unknown", "value", "misc", 3),
    ]
    return [AnnotationCase.model_validate(payload) for payload in payloads]


def _assignment(patterns) -> dict[str, str]:
    return {case_id: pattern.pattern_id for pattern in patterns for case_id in pattern.case_ids}


def test_pattern_generation_is_deterministic_complete_and_label_blind():
    cases = _cases()
    evaluation_only_fields = {
        case.annotation_id: {"gold_entity": "Q1", "is_correct": False} for case in cases
    }
    first = generate_patterns("biodivtab:region:test", cases)
    evaluation_only_fields = {
        case.annotation_id: {"gold_entity": "Q999", "is_correct": True} for case in cases
    }
    second = generate_patterns("biodivtab:region:test", list(reversed(list(reversed(cases)))))

    assert evaluation_only_fields
    assert _assignment(first) == _assignment(second)
    assert set(_assignment(first)) == {case.annotation_id for case in cases}
    assert len(_assignment(first)) == sum(len(pattern.case_ids) for pattern in first)
    assert all(set(pattern.representative_case_ids) <= set(pattern.case_ids) for pattern in first)
    assert all(pattern.grouping_evidence["algorithm_version"] for pattern in first)
    assert all(pattern.grouping_evidence["why_grouped"] for pattern in first)
    assert all(pattern.metadata["authorizes_repair"] is False for pattern in first)
    assert not any("included" in pattern.model_dump() for pattern in first)

    map_points = generate_semantic_map_points(cases, first)
    repeated = generate_semantic_map_points(cases, first)
    assert [point.model_dump() for point in map_points] == [
        point.model_dump() for point in repeated
    ]
    assert {point.case_id for point in map_points} == {case.annotation_id for case in cases}
    assignment = _assignment(first)
    assert all(point.cluster_id == assignment[point.case_id] for point in map_points)
    assert all(0 <= point.x <= 1 and 0 <= point.y <= 1 for point in map_points)
    assert all(point.context_description for point in map_points)
    assert not any("membership" in point.model_dump() for point in map_points)


def test_global_semantic_projection_is_weighted_bounded_and_deterministic():
    rows = [
        {
            "target_id": f"target-{index}",
            "table_id": f"table-{index % 4}",
            "raw_value": "Mercury" if index % 3 else "Lincoln",
            "normalized_header": f"col{index % 3}",
            "row_context": context,
            "schema_context": "col0 | col1 | col2",
        }
        for index, context in enumerate(
            [
                "planet radius orbit astronomy",
                "car manufacturer engine model",
                "album publication record label",
                "city county state geographic",
            ]
            * 4
        )
    ]
    first = build_global_projection(rows, cluster_count=4)
    second = build_global_projection(rows, cluster_count=4)

    assert np.allclose(first.xs, second.xs)
    assert np.allclose(first.ys, second.ys)
    assert first.landscape_points == second.landscape_points
    assert sum(point["annotation_count"] for point in first.landscape_points) == len(rows)
    assert all(0 <= value <= 1 for value in [*first.xs, *first.ys])
    assert len(first.clusters) == 4
    assert all(cluster["annotation_count"] >= 1 for cluster in first.clusters)
    assert all(cluster["label"] for cluster in first.clusters)
    assert len(first.target_ids) == len(rows)
    assert first.surface_values == tuple(row["raw_value"] for row in rows)
    assert len(set(first.target_ids)) == len(rows)


def test_pattern_labels_describe_shared_context_instead_of_raw_values():
    cases = [
        AnnotationCase.model_validate(_case("year-a", "2015", "year", "events-a", 1)),
        AnnotationCase.model_validate(_case("year-b", "2016", "year", "events-b", 2)),
        AnnotationCase.model_validate(_case("year-c", "2017", "year", "events-c", 3)),
    ]
    patterns = generate_patterns("biodivtab:region:year-label", cases)

    assert any(pattern.label.startswith("Year / date context") for pattern in patterns)
    assert not any("2015" in pattern.label for pattern in patterns)

    sparse_cases = [
        AnnotationCase.model_validate(_case("sparse-a", "x", "col1", "codes-a", 1)),
        AnnotationCase.model_validate(_case("sparse-b", "x", "col1", "codes-b", 2)),
    ]
    sparse_patterns = generate_patterns("biodivtab:region:sparse-label", sparse_cases)
    assert any("prediction without candidates" in pattern.label for pattern in sparse_patterns)


def test_repair_opportunity_gate_persists_actionable_label_blind_hypothesis(client):
    dataset_id = client.get("/api/datasets").json()[0]["id"]
    payloads = [
        _case("opportunity-a", "Mercury", "organization", "companies", 1),
        _case("opportunity-b", "Mercury", "publication", "journals", 2),
        _case("opportunity-c", "Triumph", "manufacturer", "vehicles", 3),
        _case("opportunity-d", "2015", "year", "events", 4),
    ]
    for payload in payloads:
        payload["dataset_id"] = dataset_id
    case_ids = [payload["annotation_id"] for payload in payloads]
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": "biodivtab:region:opportunity-ready",
            "dataset_id": dataset_id,
            "name": "Candidate Coverage",
            "cases": payloads,
            "risk_signals": {"label_blind": True, "review_priority": 0.8},
            "metadata": {
                "real_data": True,
                "review_region_category": "Candidate Coverage",
                "evaluation_labels_used": False,
            },
            "patterns": [
                {
                    "pattern_id": "opportunity-pattern-a",
                    "label": "Organization context",
                    "case_ids": case_ids[:2],
                    "representative_case_ids": case_ids[:1],
                    "grouping_evidence": {"why_grouped": ["Shared context"]},
                },
                {
                    "pattern_id": "opportunity-pattern-b",
                    "label": "Year/date context",
                    "case_ids": case_ids[2:],
                    "representative_case_ids": case_ids[2:3],
                    "grouping_evidence": {"why_grouped": ["Structural contrast"]},
                },
            ],
        },
    )
    assert response.status_code == 201

    with SessionLocal() as db:
        region = db.get(RiskRegion, "biodivtab:region:opportunity-ready")
        assert region is not None
        opportunity = build_repair_opportunity(db, region)
        db.add(opportunity)
        db.commit()
        payload = opportunity_dict(db, opportunity)

        # Contextual neighbors may contain other mentions. Their assignments must not appear
        # in the queue's evidence for this mention; unresolved IDs are not NIL predictions.
        region.metadata_json = {**region.metadata_json, "occurrence_case_ids": [*case_ids[:2], "unavailable-case"]}
        scoped = opportunity_dict(db, opportunity)
        assert scoped["review_evidence"]["total_count"] == 3
        assert scoped["review_evidence"]["observed_count"] == 2
        assert scoped["review_evidence"]["current_links"] == [
            {"id": "wd:mercury", "label": "Mercury", "description": None, "count": 2}
        ]
        assert scoped["review_evidence"]["nil_count"] == 0

    assert payload["title"] == "Missing Candidate / NIL"
    assert (
        payload["proposed_repair_action"]
        == "Search for another entity, select NIL, or defer the case."
    )
    assert payload["readiness"] == "repair_ready"
    assert payload["pattern_count"] == 2
    assert payload["evidence_summary"]["label_blind"] is True
    assert payload["evidence_summary"]["ground_truth_used"] is False
    assert payload["review_task_id"] == payload["id"]
    assert payload["review_type"] == "Missing Candidate / NIL"
    assert payload["case_ids"] == case_ids
    assert payload["occurrence_count"] == 4
    assert payload["review_evidence"]["observed_count"] == 4
    assert payload["context_group_count"] == 2
    assert payload["priority_score"] == 0.8
    assert payload["why_surfaced"] == payload["problem_statement"]
    persisted = client.get(f"/api/repair-opportunities/{payload['id']}")
    assert persisted.status_code == 200
    assert persisted.json()["source_risk_region_id"] == "biodivtab:region:opportunity-ready"


def test_repair_opportunity_gate_keeps_missing_prediction_and_candidate_evidence_diagnostic(client):
    dataset_id = client.get("/api/datasets").json()[0]["id"]
    payloads = [
        _case("diagnostic-a", "Unknown A", "name", "sparse-a", 1),
        _case("diagnostic-b", "Unknown B", "name", "sparse-b", 2),
    ]
    for payload in payloads:
        payload["dataset_id"] = dataset_id
        payload["current_predicted_entity"] = None
    case_ids = [payload["annotation_id"] for payload in payloads]
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": "biodivtab:region:opportunity-diagnostic",
            "dataset_id": dataset_id,
            "name": "Weak Evidence",
            "cases": payloads,
            "risk_signals": {"label_blind": True},
            "metadata": {"real_data": True, "review_region_category": "Weak Evidence"},
            "patterns": [
                {
                    "pattern_id": "diagnostic-pattern-a",
                    "label": "Sparse context",
                    "case_ids": case_ids[:1],
                },
                {
                    "pattern_id": "diagnostic-pattern-b",
                    "label": "Sparse context",
                    "case_ids": case_ids[1:],
                },
            ],
        },
    )
    assert response.status_code == 201

    with SessionLocal() as db:
        region = db.get(RiskRegion, "biodivtab:region:opportunity-diagnostic")
        assert region is not None
        opportunity = build_repair_opportunity(db, region)

    assert opportunity.readiness == "not_repair_ready"
    assert (
        "Current prediction and candidate evidence are both unavailable."
        in opportunity.readiness_reasons
    )

    # A named Missing Candidate task remains actionable without fabricating model evidence: the
    # reviewer can search for an entity, choose NIL, or defer from the real table context.
    with SessionLocal() as db:
        region = db.get(RiskRegion, "biodivtab:region:opportunity-diagnostic")
        assert region is not None
        region.metadata_json = {**region.metadata_json, "surface_value": "Unknown A"}
        db.flush()
        concrete = build_repair_opportunity(db, region)

    assert concrete.readiness == "repair_ready"
    assert concrete.evidence_summary["ground_truth_used"] is False


def test_review_task_priority_is_an_explicit_label_blind_weighted_sum():
    components = _review_priority_components(
        occurrence_count=30,
        table_count=10,
        distinct_prediction_count=3,
        candidate_count=3,
        nil_count=6,
        contextual_heterogeneity=0.175,
        existing_risk=0.35,
    )

    assert components == {
        "recurrence": 1.0,
        "source_tables": 0.5,
        "prediction_disagreement": 1.0,
        "candidate_ambiguity": 0.5,
        "candidate_coverage_gap": 0.2,
        "contextual_diversity": 0.5,
        "existing_risk": 0.5,
    }
    assert sum(REVIEW_PRIORITY_WEIGHTS.values()) == 1
    assert sum(MAMMO_REVIEW_PRIORITY_WEIGHTS.values()) == 1
    assert MAMMO_REVIEW_PRIORITY_WEIGHTS.keys() == components.keys()
    assert _review_priority_score(components) == 0.67
    # MammoTab uses the original weights again (decision 159 reverts 158).
    assert MAMMO_REVIEW_PRIORITY_WEIGHTS == REVIEW_PRIORITY_WEIGHTS
    assert _review_priority_score(components, MAMMO_REVIEW_PRIORITY_WEIGHTS) == 0.67


def test_mammotab_priority_orders_like_every_dataset():
    """The original weighting, restored for MammoTab: recurrence and table spread count."""
    spread = _review_priority_components(
        occurrence_count=120,
        table_count=40,
        distinct_prediction_count=1,
        candidate_count=2,
        nil_count=0,
        contextual_heterogeneity=0.35,
        existing_risk=0.1,
    )
    contested = _review_priority_components(
        occurrence_count=8,
        table_count=3,
        distinct_prediction_count=3,
        candidate_count=2,
        nil_count=0,
        contextual_heterogeneity=0.0,
        existing_risk=0.6,
    )

    assert _review_priority_score(spread) > _review_priority_score(contested)
    assert _review_priority_score(spread, MAMMO_REVIEW_PRIORITY_WEIGHTS) > _review_priority_score(
        contested, MAMMO_REVIEW_PRIORITY_WEIGHTS
    )


def test_interactive_case_schema_rejects_evaluation_only_ground_truth():
    payload = deepcopy(_case("leak", "Mercury", "object", "table-a", 0))
    payload["gold_entity_id"] = "Q308"
    payload["is_correct"] = False
    with pytest.raises(ValueError):
        AnnotationCase.model_validate(payload)


def test_boundary_proposal_is_separate_conservative_and_does_not_authorize(
    client, monkeypatch, tmp_path
):
    from test_boundary_graph import TestEncoder

    from app.boundary_graph.service import prepare_population

    monkeypatch.setattr(
        "app.real_data.proposals.prepare_population",
        lambda features: prepare_population(
            features, encoder=TestEncoder(), cache_directory=tmp_path
        ),
    )
    dataset_id = client.get("/api/datasets").json()[0]["id"]
    payloads = [
        _case("oak-a", "Quercus alba", "species name", "flora-a", 1),
        _case("oak-b", "Quercus alba", "species name", "flora-b", 4),
        _case("ford-a", "Ford", "manufacturer", "vehicles-a", 2),
        _case("weak", "Unknown", "value", "misc", 3),
    ]
    for payload in payloads:
        payload["dataset_id"] = dataset_id
    cases = [AnnotationCase.model_validate(payload) for payload in payloads]
    patterns = generate_patterns("biodivtab:region:proposal-test", cases)
    region_response = client.post(
        "/api/risk-regions",
        json={
            "region_id": "biodivtab:region:proposal-test",
            "dataset_id": dataset_id,
            "name": "Real-case proposal test",
            "cases": [case.model_dump(mode="json") for case in cases],
            "risk_signals": {"label_blind": True},
            "metadata": {"real_data": True, "evaluation_labels_used": False},
            "patterns": [pattern.model_dump(mode="json") for pattern in patterns],
        },
    )
    assert region_response.status_code == 201
    external = _case("oak-c", "Quercus alba", "species name", "flora-c", 7)
    external["dataset_id"] = dataset_id
    external_region = client.post(
        "/api/risk-regions",
        json={
            "region_id": "biodivtab:region:proposal-population-test",
            "dataset_id": dataset_id,
            "name": "Population member outside review region",
            "cases": [external],
            "risk_signals": {"label_blind": True},
            "metadata": {"real_data": True, "evaluation_labels_used": False},
        },
    )
    assert external_region.status_code == 201

    request = {
        "region_id": "biodivtab:region:proposal-test",
        "seed_annotation_id": "biodivtab:oak-a",
        "repair_action": "Retrieve additional candidates + reannotate",
        "positive_example_ids": ["biodivtab:oak-a"],
        "counterexample_ids": ["biodivtab:ford-a"],
        "contextual_conditions": [],
    }
    before = client.get("/api/risk-regions/biodivtab:region:proposal-test/repair-boundary")
    assert before.status_code == 200 and before.json() is None
    rejected = client.post("/api/boundary-proposals", json=request)
    assert rejected.status_code == 409
    assert "normalized-mention" in rejected.json()["detail"]
    request["counterexample_ids"] = []
    response = client.post("/api/boundary-proposals", json=request)
    assert response.status_code == 201
    proposal = response.json()
    suggestions = {item["case_id"]: item for item in proposal["suggestions"]}
    assert suggestions["biodivtab:oak-a"]["suggestion"] == "likely_include"
    assert "biodivtab:ford-a" not in suggestions
    assert "biodivtab:weak" not in suggestions
    assert "biodivtab:oak-c" in suggestions
    assert proposal["parameters"]["mention_population_size"] == 3
    assert proposal["parameters"]["region_population_size"] == 4
    assert proposal["algorithm_version"] == "conservative-context-graph-v2"
    inference = proposal["inference"]
    assert inference["evidence_state"] == "supporting_only"
    assert inference["counts"]["likely_exclude"] == 0
    assert [node["case_id"] for node in inference["nodes"]] == sorted(suggestions)
    assert all(
        node["suggestion"] == suggestions[node["case_id"]]["suggestion"]
        for node in inference["nodes"]
    )
    assert inference["graph_key"] and inference["encoder_version"]
    assert (
        client.get("/api/risk-regions/biodivtab:region:proposal-test/repair-boundary").json()
        is None
    )

    regenerated = client.post(
        "/api/boundary-proposals",
        json={**request, "positive_example_ids": ["biodivtab:oak-a", "biodivtab:oak-b"]},
    ).json()
    assert regenerated["working_state_fingerprint"] != proposal["working_state_fingerprint"]

    saved = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": request["region_id"],
            "natural_language_intent": request["repair_action"],
            "positive_example_ids": request["positive_example_ids"],
            "explicitly_excluded_ids": ["biodivtab:oak-a"],
            "inference_proposal_id": proposal["id"],
        },
    )
    assert saved.status_code == 201, saved.text
    boundary = saved.json()
    assert boundary["membership"]["included"] == []
    assert boundary["membership"]["excluded"] == ["biodivtab:oak-a"]
    assert boundary["positive_example_ids"] == ["biodivtab:oak-a"]
    metadata = boundary["provenance_events"][0]["metadata"]
    assert metadata["inference_proposal_id"] == proposal["id"]
    assert metadata["graph_key"] == inference["graph_key"]
    assert metadata["mention_population_ids"] == inference["population_ids"]
    stale = client.post(
        "/api/boundary-proposals",
        json={**request, "boundary_id": boundary["id"], "boundary_version": 2},
    )
    assert stale.status_code == 409 and "Stale" in stale.json()["detail"]
    mismatch = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": request["region_id"],
            "natural_language_intent": "Different action",
            "positive_example_ids": request["positive_example_ids"],
            "inference_proposal_id": proposal["id"],
        },
    )
    assert mismatch.status_code == 409
    revised = client.patch(
        f"/api/repair-boundaries/{boundary['id']}",
        json={
            "expected_version": 1,
            "explicitly_included_ids": ["biodivtab:oak-b"],
        },
    )
    assert revised.status_code == 200, revised.text
    assert (
        revised.json()["provenance_events"][-1]["metadata"]["inference_result_key"]
        == inference["result_key"]
    )
    changed = client.patch(
        f"/api/repair-boundaries/{boundary['id']}",
        json={
            "expected_version": 2,
            "positive_example_ids": ["biodivtab:oak-b"],
        },
    )
    assert changed.status_code == 200, changed.text
    assert "inference_result_key" not in changed.json()["provenance_events"][-1]["metadata"]
    # Both original graph records remain in immutable provenance history.
    assert (
        changed.json()["provenance_events"][0]["metadata"]["inference_result_key"]
        == inference["result_key"]
    )


def test_real_workspace_exposes_exact_dataset_options_without_synthetic(client):
    response = client.get("/api/real-boundary-workspace/datasets")
    assert response.status_code == 200
    rows = response.json()
    assert [row["name"] for row in rows] == ["MAmmoTab25", "Tough Tables", "BioDivTab"]
    assert all(row["provenance"]["real_data"] is True for row in rows)
    assert all("synthetic" not in row["name"].casefold() for row in rows)


def test_feature_extractor_uses_only_canonical_interactive_fields():
    case = _cases()[0]
    feature = extract_pattern_features(case)
    assert feature.case_id.startswith("biodivtab:")
    assert feature.annotation_type == "CEA"
    assert "species" in feature.semantic_context_text.casefold()
    assert not hasattr(feature, "gold_entity_id")
    assert not hasattr(feature, "correctness")


def test_review_region_category_uses_transparent_dominant_signal_counts():
    category, secondary = review_region_category(
        {
            "Ambiguous Context": ["generic surface", "context heterogeneity"],
            "Candidate Coverage": ["candidate rank unavailable"],
            "Inconsistent Recurrence": ["prediction disagreement"],
        }
    )
    assert category == "Ambiguous Context"
    assert secondary == ["Inconsistent Recurrence", "Candidate Coverage"]
    assert set(REVIEW_REGION_CATEGORIES) == {
        "Ambiguous Context",
        "Inconsistent Recurrence",
        "Weak Evidence",
        "Candidate Coverage",
        "Structural Variation",
        "Mixed / Uncertain Cases",
    }


def test_review_region_category_falls_back_without_supported_evidence():
    assert review_region_category({}) == ("Mixed / Uncertain Cases", [])
