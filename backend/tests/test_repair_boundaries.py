from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import func, select

from app.datasets.fixtures import (
    BOUNDARY_TEACHING_BOUNDARY_ID,
    BOUNDARY_TEACHING_REGION_ID,
)
from app.db.models import Dataset, KGCandidateCache, PropagationRun
from app.db.session import SessionLocal


def _register_dataset(dataset_id: str, name: str) -> None:
    with SessionLocal() as db:
        db.add(
            Dataset(
                id=dataset_id,
                name=name,
                version="frozen-fixture-v1",
                source=dataset_id,
                manifest_path=None,
                raw_parquet_location=None,
                metadata_json={"fixture_scope": "boundary-contract-only"},
            )
        )
        db.commit()


def _case(
    annotation_id: str,
    dataset_id: str,
    *,
    surface: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    value = surface or annotation_id
    return {
        "annotation_id": annotation_id,
        "dataset_id": dataset_id,
        "table_id": f"{dataset_id}-table-1",
        "row_index": 2,
        "column_index": 1,
        "surface_value": value,
        "current_predicted_entity": {
            "entity_id": "Q1",
            "uri": "http://www.wikidata.org/entity/Q1",
            "label": "Universe",
        },
        "candidate_entities": [
            {
                "entity_id": "Q1",
                "uri": "http://www.wikidata.org/entity/Q1",
                "label": "Universe",
                "aliases": ["the universe"],
                "description": "totality of space and time",
                "types": ["Q36906466"],
                "evidence": {"retrieval_rank": 1, "retrieval_source": "frozen-fixture"},
            }
        ],
        "row_context": {"values": ["context", value]},
        "column_context": {"header": "entity"},
        "table_context": {"headers": ["context", "entity"]},
        "risk_signals": {"quarantine_reason": "ambiguous_surface"},
        "related_case_ids": [],
        "region_ids": [],
        "review_status": "flagged",
        "dataset_metadata": metadata or {},
    }


def _create_region(client, dataset_id: str, case_ids: list[str]) -> dict[str, Any]:
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": f"region-{dataset_id}",
            "dataset_id": dataset_id,
            "name": "Suspicious CEA region",
            "description": "Label-blind fixture region",
            "cases": [_case(case_id, dataset_id) for case_id in case_ids],
            "risk_signals": {"selector": "frozen-test-selector"},
            "metadata": {"partition": "fixture"},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("operation", ["revision", "transition"])
def test_interleaved_boundary_writer_returns_conflict_and_preserves_winner(client, monkeypatch, operation):
    from app.api import routes
    from app.db.models import RepairBoundary
    from app.repair_boundaries.service import revise_boundary
    from app.schemas import RepairBoundaryRevision

    name = "revise_boundary" if operation == "revision" else "transition_boundary"
    original = getattr(routes, name)

    def interleave(db, boundary, *args, **kwargs):
        # The request has already loaded v1. Commit a second session's valid v2 now.
        with SessionLocal() as other:
            winner = other.get(RepairBoundary, boundary.id)
            revise_boundary(other, winner, RepairBoundaryRevision(
                expected_version=1, natural_language_intent="Concurrent reviewer's saved intent",
                actor="winning-audit-client",
            ))
        return original(db, boundary, *args, **kwargs)

    monkeypatch.setattr(routes, name, interleave)
    path = f"/api/repair-boundaries/{BOUNDARY_TEACHING_BOUNDARY_ID}"
    if operation == "revision":
        response = client.patch(path, json={
            "expected_version": 1, "natural_language_intent": "Stale reviewer's intent",
            "actor": "stale-audit-client",
        })
    else:
        response = client.post(f"{path}/transitions", json={
            "expected_version": 1, "target_status": "previewed", "actor": "stale-audit-client",
        })
    assert response.status_code == 409
    assert "stale" in response.json()["detail"].lower()
    current = client.get(path).json()
    assert current["boundary_version"] == 2
    assert current["natural_language_intent"] == "Concurrent reviewer's saved intent"
    assert current["status"] == "draft"
    versions = client.get(f"{path}/versions").json()
    assert [v["boundary_version"] for v in versions] == [1, 2]
    provenance = client.get(f"{path}/provenance").json()
    assert any(p["actor"] == "winning-audit-client" for p in provenance)
    assert not any(p["actor"] == "stale-audit-client" for p in provenance)


def test_synthetic_ingestion_seeds_a_mixed_decision_boundary_workspace(client) -> None:
    region = client.get(f"/api/risk-regions/{BOUNDARY_TEACHING_REGION_ID}")
    assert region.status_code == 200, region.text
    region_payload = region.json()
    assert len(region_payload["case_ids"]) == 24
    assert len(region_payload["patterns"]) == 4
    grouped = [case_id for pattern in region_payload["patterns"] for case_id in pattern["case_ids"]]
    assert set(grouped) == set(region_payload["case_ids"])
    assert len(grouped) == len(set(grouped))
    boundary = client.get(f"/api/repair-boundaries/{BOUNDARY_TEACHING_BOUNDARY_ID}")
    assert boundary.status_code == 200, boundary.text
    payload = boundary.json()
    assert len(payload["membership"]["included"]) == 7
    assert len(payload["membership"]["excluded"]) == 6
    assert len(payload["membership"]["deferred"]) == 11
    assert payload["positive_example_ids"]
    assert payload["counterexample_ids"]

    state_by_id = {
        case_id: state
        for state in ("included", "excluded", "deferred")
        for case_id in payload["membership"][state]
    }
    assert any(
        len({state_by_id[case_id] for case_id in pattern["case_ids"]}) > 1
        for pattern in region_payload["patterns"]
    )
    included_patterns = {
        pattern["pattern_id"]
        for pattern in region_payload["patterns"]
        if set(pattern["case_ids"]) & set(payload["membership"]["included"])
    }
    assert len(included_patterns) > 1


def test_create_boundary_separates_teaching_authorization_and_undecided(client) -> None:
    dataset_id = "boundary-dataset"
    _register_dataset(dataset_id, "Boundary contract fixture")
    case_ids = ["positive", "counter", "include", "exclude", "defer", "ambiguous"]
    region = _create_region(client, dataset_id, case_ids)
    assert region["case_ids"] == case_ids
    assert all(region["id"] in case["region_ids"] for case in region["cases"])

    response = client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "boundary-membership",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Repair organizations, except publications.",
            "positive_example_ids": ["positive"],
            "counterexample_ids": ["counter"],
            "explicitly_included_ids": ["include"],
            "explicitly_excluded_ids": ["exclude"],
            "deferred_ids": ["defer"],
            "contextual_conditions": [
                {"field": "column.header", "operator": "eq", "value": "entity"}
            ],
            "actor": "reviewer-1",
        },
    )
    assert response.status_code == 201, response.text
    boundary = response.json()
    assert boundary["status"] == "draft"
    assert boundary["boundary_version"] == 1
    assert boundary["membership"] == {
        "included": ["include"],
        "excluded": ["exclude"],
        "ambiguous": [],
        "deferred": ["defer"],
        "undecided": ["ambiguous", "counter", "positive"],
    }
    assert boundary["natural_language_intent"] == "Repair organizations, except publications."
    assert boundary["provenance_events"][0]["metadata"]["natural_language_intent_execution"] == (
        "stored_only"
    )
    assert client.get("/api/repair-boundaries/boundary-membership").json() == boundary


def test_concrete_cea_correction_is_validated_versioned_and_never_executed(client) -> None:
    dataset_id = "concrete-correction-dataset"
    _register_dataset(dataset_id, "Concrete correction fixture")
    region = _create_region(client, dataset_id, ["target", "related"])
    with SessionLocal() as db:
        runs_before = db.scalar(select(func.count()).select_from(PropagationRun))

    correction = {
        "target_case_id": "target",
        "task_type": "CEA",
        "surface_value": "target",
        "decision": "replace",
        "current_entity": {
            "entity_id": "Q1",
            "uri": "http://www.wikidata.org/entity/Q1",
            "label": "Universe",
        },
        "proposed_entity": {
            "entity_id": "Q2",
            "uri": "http://www.wikidata.org/entity/Q2",
            "label": "Earth",
        },
        "selection_source": "candidate",
    }
    created = client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "concrete-correction-boundary",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Replace Universe with Earth for ‘target’.",
            "proposed_correction": correction,
            "explicitly_included_ids": ["target"],
            "deferred_ids": ["related"],
            "actor": "reviewer",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["proposed_correction"] == correction

    revised = client.patch(
        "/api/repair-boundaries/concrete-correction-boundary",
        json={
            "expected_version": 1,
            "positive_example_ids": ["target"],
            "explicitly_included_ids": [],
            "actor": "reviewer",
        },
    )
    assert revised.status_code == 200, revised.text
    assert revised.json()["boundary_version"] == 2
    versions = client.get("/api/repair-boundaries/concrete-correction-boundary/versions").json()
    assert [version["boundary_version"] for version in versions] == [1, 2]
    assert all(version["proposed_correction"] == correction for version in versions)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(PropagationRun)) == runs_before

    invalid = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Invalid keep.",
            "proposed_correction": {
                **correction,
                "decision": "keep",
            },
        },
    )
    assert invalid.status_code == 409


def test_explicit_entity_search_reuses_stored_candidate_evidence(client) -> None:
    with SessionLocal() as db:
        db.add(
            KGCandidateCache(
                cache_key="search-fixture-mercury",
                normalized_query="mercury fixture search",
                context_hash="fixture",
                provider="fixture",
                candidates=[
                    {
                        "uri": "http://www.wikidata.org/entity/Q308",
                        "label": "<b>Mercury</b>",
                        "description": "planet in the Solar System",
                        "kg_source": "Wikidata",
                    }
                ],
                status="complete",
                error=None,
            )
        )
        db.commit()

    response = client.get("/api/entities/search", params={"q": "Mercury Fixture Search"})
    assert response.status_code == 200, response.text
    assert response.json()[0] == {
        "uri": "http://www.wikidata.org/entity/Q308",
        "text": "Mercury",
        "label": "Mercury",
        "description": "planet in the Solar System",
        "kg_source": "Wikidata",
        "types": [],
    }


def test_provisional_patterns_are_canonical_non_authorizing_partitions(client) -> None:
    dataset_id = "pattern-contract-dataset"
    _register_dataset(dataset_id, "Pattern contract fixture")
    cases = [_case(case_id, dataset_id) for case_id in ["a", "b", "c"]]
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": "pattern-contract-region",
            "dataset_id": dataset_id,
            "name": "Provisional patterns",
            "cases": cases,
            "patterns": [
                {
                    "pattern_id": "pattern-one",
                    "label": "Shared structure",
                    "case_ids": ["a", "b"],
                    "representative_case_ids": ["a"],
                    "grouping_evidence": {"signal": "stored context"},
                    "metadata": {"provisional": True},
                },
                {
                    "pattern_id": "pattern-two",
                    "label": "Sparse evidence",
                    "case_ids": ["c"],
                    "representative_case_ids": ["c"],
                },
            ],
            "semantic_map_points": [
                {
                    "case_id": case_id,
                    "x": 0.2 + index * 0.2,
                    "y": 0.3 + index * 0.1,
                    "surface_value": case_id,
                    "table_id": f"{dataset_id}-table-1",
                    "cluster_id": "pattern-one" if case_id in {"a", "b"} else "pattern-two",
                    "cluster_label": "Shared structure"
                    if case_id in {"a", "b"}
                    else "Sparse context",
                    "cluster_center_x": 0.3 if case_id in {"a", "b"} else 0.6,
                    "cluster_center_y": 0.35 if case_id in {"a", "b"} else 0.5,
                    "context_description": "Stored fixture context",
                    "common_context_terms": ["context"],
                    "is_representative": case_id in {"a", "c"},
                    "risk_priority": 0.5,
                }
                for index, case_id in enumerate(["a", "b", "c"])
            ],
        },
    )
    assert response.status_code == 201, response.text
    assert [pattern["pattern_id"] for pattern in response.json()["patterns"]] == [
        "pattern-one",
        "pattern-two",
    ]
    assert "membership" not in response.json()["patterns"][0]
    assert len(response.json()["semantic_map_points"]) == 3
    assert "boundary_state" not in response.json()["semantic_map_points"][0]

    mismatched_map = client.post(
        "/api/risk-regions",
        json={
            "region_id": "invalid-map-region",
            "dataset_id": dataset_id,
            "name": "Invalid map",
            "cases": [_case("map-a", dataset_id), _case("map-b", dataset_id)],
            "patterns": [
                {
                    "pattern_id": "map-pattern-a",
                    "label": "A",
                    "case_ids": ["map-a"],
                },
                {
                    "pattern_id": "map-pattern-b",
                    "label": "B",
                    "case_ids": ["map-b"],
                },
            ],
            "semantic_map_points": [
                {
                    "case_id": "map-a",
                    "x": 0.2,
                    "y": 0.2,
                    "surface_value": "map-a",
                    "table_id": f"{dataset_id}-table-1",
                    "cluster_id": "map-pattern-b",
                    "cluster_label": "B",
                    "cluster_center_x": 0.2,
                    "cluster_center_y": 0.2,
                    "context_description": "Mismatch",
                },
                {
                    "case_id": "map-b",
                    "x": 0.8,
                    "y": 0.8,
                    "surface_value": "map-b",
                    "table_id": f"{dataset_id}-table-1",
                    "cluster_id": "map-pattern-b",
                    "cluster_label": "B",
                    "cluster_center_x": 0.8,
                    "cluster_center_y": 0.8,
                    "context_description": "B",
                },
            ],
        },
    )
    assert mismatched_map.status_code == 409
    assert "must match its provisional pattern" in mismatched_map.json()["detail"]

    invalid = client.post(
        "/api/risk-regions",
        json={
            "region_id": "invalid-pattern-region",
            "dataset_id": dataset_id,
            "name": "Invalid partition",
            "cases": [_case("d", dataset_id), _case("e", dataset_id)],
            "patterns": [
                {
                    "pattern_id": "incomplete",
                    "label": "Incomplete",
                    "case_ids": ["d"],
                    "representative_case_ids": ["d"],
                }
            ],
        },
    )
    assert invalid.status_code == 409
    assert "partition every case" in invalid.json()["detail"]


def test_contradictory_and_out_of_region_assignments_are_rejected(client) -> None:
    dataset_id = "conflict-dataset"
    _register_dataset(dataset_id, "Conflict fixture")
    region = _create_region(client, dataset_id, ["case-1", "case-2"])
    contradictory = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Rerun annotation for the selected scope.",
            "explicitly_included_ids": ["case-1"],
            "explicitly_excluded_ids": ["case-1"],
        },
    )
    assert contradictory.status_code == 409
    assert "Contradictory" in contradictory.json()["detail"]
    unknown = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Rerun annotation for the selected scope.",
            "explicitly_included_ids": ["not-in-region"],
        },
    )
    assert unknown.status_code == 409
    assert "outside" in unknown.json()["detail"]


def test_revision_creates_immutable_version_and_preserves_provenance(client) -> None:
    dataset_id = "version-dataset"
    _register_dataset(dataset_id, "Version fixture")
    region = _create_region(client, dataset_id, ["one", "two", "three"])
    created = client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "boundary-versioned",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Initial human explanation",
            "positive_example_ids": ["one"],
            "actor": "alice",
        },
    ).json()
    revised_response = client.patch(
        "/api/repair-boundaries/boundary-versioned",
        json={
            "expected_version": 1,
            "natural_language_intent": "Revised human explanation",
            "counterexample_ids": ["two"],
            "deferred_ids": ["three"],
            "actor": "bob",
            "reason": "Added reviewed examples",
        },
    )
    assert revised_response.status_code == 200, revised_response.text
    revised = revised_response.json()
    assert revised["boundary_version"] == 2
    assert revised["membership"] == {
        "included": [],
        "excluded": [],
        "ambiguous": [],
        "deferred": ["three"],
        "undecided": ["one", "two"],
    }
    history = client.get("/api/repair-boundaries/boundary-versioned/versions").json()
    assert [item["boundary_version"] for item in history] == [1, 2]
    assert history[0]["natural_language_intent"] == created["natural_language_intent"]
    assert history[0]["membership"]["ambiguous"] == []
    assert history[0]["membership"]["deferred"] == []
    assert history[0]["membership"]["undecided"] == ["one", "three", "two"]
    provenance = client.get("/api/repair-boundaries/boundary-versioned/provenance").json()
    assert [event["event_type"] for event in provenance] == ["created", "revised"]
    assert provenance[0]["actor"] == "alice"
    assert provenance[1]["actor"] == "bob"
    assert provenance[1]["before_state"]["natural_language_intent"] == ("Initial human explanation")

    unchanged = client.patch(
        "/api/repair-boundaries/boundary-versioned",
        json={
            "expected_version": 2,
            "natural_language_intent": revised["natural_language_intent"],
            "positive_example_ids": revised["positive_example_ids"],
            "counterexample_ids": revised["counterexample_ids"],
            "explicitly_included_ids": revised["explicitly_included_ids"],
            "explicitly_excluded_ids": revised["explicitly_excluded_ids"],
            "deferred_ids": revised["deferred_ids"],
            "contextual_conditions": revised["contextual_conditions"],
        },
    )
    assert unchanged.status_code == 409
    assert unchanged.json()["detail"] == "No boundary changes to save"
    assert len(client.get("/api/repair-boundaries/boundary-versioned/versions").json()) == 2


def test_valid_and_invalid_state_transitions_create_versions(client) -> None:
    dataset_id = "transition-dataset"
    _register_dataset(dataset_id, "Transition fixture")
    region = _create_region(client, dataset_id, ["case"])
    client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "boundary-state",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Rerun annotation for the reviewed scope.",
        },
    )
    invalid = client.post(
        "/api/repair-boundaries/boundary-state/transitions",
        json={"expected_version": 1, "target_status": "approved", "actor": "reviewer"},
    )
    assert invalid.status_code == 409
    assert "draft -> approved" in invalid.json()["detail"]
    previewed = client.post(
        "/api/repair-boundaries/boundary-state/transitions",
        json={"expected_version": 1, "target_status": "previewed", "actor": "reviewer"},
    )
    assert previewed.status_code == 201
    assert previewed.json()["boundary_version"] == 2
    assert previewed.json()["status"] == "previewed"
    approved = client.post(
        "/api/repair-boundaries/boundary-state/transitions",
        json={
            "expected_version": 2,
            "target_status": "approved",
            "actor": "owner",
            "reason": "Reviewed",
        },
    )
    assert approved.status_code == 201
    assert approved.json()["boundary_version"] == 3
    assert approved.json()["status"] == "approved"
    stale = client.post(
        "/api/repair-boundaries/boundary-state/transitions",
        json={"expected_version": 2, "target_status": "restricted", "actor": "stale-editor"},
    )
    assert stale.status_code == 409
    assert "Stale boundary version" in stale.json()["detail"]
    history = client.get("/api/repair-boundaries/boundary-state/versions").json()
    assert [item["status"] for item in history] == ["draft", "previewed", "approved"]


@pytest.mark.parametrize(
    ("dataset_id", "dataset_name", "surface", "metadata"),
    [
        ("mammotab25", "MAmmoTab", "Ourimbah United", {"challenge": "MAmmoTab"}),
        ("biodivtab", "BioDivTab", "Quercus robur", {"domain": "biodiversity"}),
        ("tough_tables", "Tough Tables", "Mercury", {"difficulty": "ambiguity"}),
    ],
)
def test_same_runtime_contract_is_dataset_independent(
    client,
    dataset_id: str,
    dataset_name: str,
    surface: str,
    metadata: dict[str, Any],
) -> None:
    _register_dataset(dataset_id, dataset_name)
    case_id = f"{dataset_id}-case"
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": f"{dataset_id}-region",
            "dataset_id": dataset_id,
            "name": f"{dataset_name} suspicious case",
            "cases": [_case(case_id, dataset_id, surface=surface, metadata=metadata)],
        },
    )
    assert response.status_code == 201, response.text
    boundary = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": response.json()["id"],
            "natural_language_intent": "Rerun annotation with expanded evidence.",
            "positive_example_ids": [case_id],
        },
    )
    assert boundary.status_code == 201, boundary.text
    assert boundary.json()["membership"]["included"] == []
    assert boundary.json()["membership"]["undecided"] == [case_id]
    assert boundary.json()["membership"]["ambiguous"] == []


def test_boundary_requires_a_specific_proposed_repair_action(client) -> None:
    dataset_id = "action-required-dataset"
    _register_dataset(dataset_id, "Action-required fixture")
    region = _create_region(client, dataset_id, ["case"])
    response = client.post(
        "/api/repair-boundaries",
        json={"source_risk_region_id": region["id"], "deferred_ids": ["case"]},
    )
    assert response.status_code == 422
    assert "natural_language_intent" in response.text


def test_runtime_contract_rejects_gold_and_correctness_fields(client) -> None:
    dataset_id = "label-blind-dataset"
    _register_dataset(dataset_id, "Label-blind fixture")
    top_level = _case("case-gold", dataset_id)
    top_level["official_label"] = "Q42"
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": "gold-region",
            "dataset_id": dataset_id,
            "name": "Invalid region",
            "cases": [top_level],
        },
    )
    assert response.status_code == 422
    assert "Evaluation-only field" in response.text

    nested = _case("case-correctness", dataset_id)
    nested["risk_signals"]["original_correctness"] = True
    response = client.post(
        "/api/risk-regions",
        json={
            "region_id": "correctness-region",
            "dataset_id": dataset_id,
            "name": "Invalid region",
            "cases": [nested],
        },
    )
    assert response.status_code == 422
    assert "Evaluation-only field" in response.text


def test_boundary_interaction_events_are_dataset_independent_and_scoped(client) -> None:
    dataset_id = "interaction-dataset"
    _register_dataset(dataset_id, "Interaction fixture")
    region = _create_region(client, dataset_id, ["case-1", "case-2"])
    boundary = client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "interaction-boundary",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Rerun linking with expanded candidate retrieval.",
            "deferred_ids": region["case_ids"],
        },
    ).json()
    recorded = client.post(
        "/api/boundary-interaction-events",
        json={
            "event_type": "case_membership_changed",
            "region_id": region["id"],
            "boundary_id": boundary["id"],
            "boundary_version": boundary["boundary_version"],
            "case_id": "case-1",
            "previous_state": {"membership": "deferred"},
            "new_state": {"membership": "included"},
            "actor": "participant-17",
            "timestamp": "2026-08-20T17:15:00Z",
            "metadata": {"source": "case_control"},
        },
    )
    assert recorded.status_code == 201, recorded.text
    event = recorded.json()
    assert event["case_id"] == "case-1"
    assert event["previous_state"] == {"membership": "deferred"}
    assert event["new_state"] == {"membership": "included"}
    assert event["received_at"]

    events = client.get(f"/api/boundary-interaction-events?region_id={region['id']}").json()
    assert [item["id"] for item in events] == [event["id"]]
    outside = client.post(
        "/api/boundary-interaction-events",
        json={
            "event_type": "case_inspected",
            "region_id": region["id"],
            "case_id": "outside-case",
            "timestamp": "2026-08-20T17:16:00Z",
        },
    )
    assert outside.status_code == 409


def test_boundary_contract_does_not_change_existing_health_behavior(client) -> None:
    before = client.get("/api/health").json()
    _register_dataset("compatibility-dataset", "Compatibility fixture")
    _create_region(client, "compatibility-dataset", ["compatibility-case"])
    after = client.get("/api/health").json()
    assert after == before


def test_saving_boundary_versions_does_not_execute_a_repair(client) -> None:
    dataset_id = "no-execution-dataset"
    _register_dataset(dataset_id, "No-execution fixture")
    region = _create_region(client, dataset_id, ["one", "two"])
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(PropagationRun))
    created = client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "no-execution-boundary",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Rerun annotation with expanded candidate retrieval.",
            "explicitly_included_ids": ["one"],
            "deferred_ids": ["two"],
        },
    )
    assert created.status_code == 201
    revised = client.patch(
        "/api/repair-boundaries/no-execution-boundary",
        json={
            "expected_version": 1,
            "explicitly_included_ids": [],
            "explicitly_excluded_ids": ["one"],
        },
    )
    assert revised.status_code == 200
    with SessionLocal() as db:
        after = db.scalar(select(func.count()).select_from(PropagationRun))
    assert after == before
    assert revised.json()["status"] == "draft"


def test_teaching_and_authorization_are_independent_across_revisions(client) -> None:
    dataset_id = "independent-boundary"
    _register_dataset(dataset_id, "Independent state fixture")
    region = _create_region(client, dataset_id, ["support", "counter", "include", "defer", "open"])
    created = client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "independent",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Repair the authorized contextual scope",
            "positive_example_ids": ["support"],
            "counterexample_ids": ["counter"],
            "explicitly_excluded_ids": ["support"],
            "explicitly_included_ids": ["include"],
            "deferred_ids": ["defer"],
        },
    )
    assert created.status_code == 201, created.text
    snapshot = created.json()
    assert snapshot["state_semantics_version"] == 2
    assert snapshot["membership"]["included"] == ["include"]
    assert snapshot["membership"]["excluded"] == ["support"]
    assert snapshot["membership"]["deferred"] == ["defer"]
    assert snapshot["membership"]["undecided"] == ["counter", "open"]
    revised = client.patch(
        "/api/repair-boundaries/independent",
        json={"expected_version": 1, "positive_example_ids": [], "counterexample_ids": []},
    )
    assert revised.status_code == 200, revised.text
    assert revised.json()["membership"] == snapshot["membership"]
    reset = client.patch(
        "/api/repair-boundaries/independent",
        json={"expected_version": 2, "deferred_ids": []},
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["explicitly_deferred_ids"] == []
    assert "defer" in reset.json()["membership"]["undecided"]
    alias_defer = client.patch(
        "/api/repair-boundaries/independent",
        json={"expected_version": 3, "explicitly_deferred_ids": ["open"]},
    )
    assert alias_defer.status_code == 200, alias_defer.text
    assert alias_defer.json()["membership"]["deferred"] == ["open"]
    alias_reset = client.patch(
        "/api/repair-boundaries/independent",
        json={"expected_version": 4, "explicitly_deferred_ids": []},
    )
    assert alias_reset.status_code == 200, alias_reset.text
    assert alias_reset.json()["membership"]["deferred"] == []
    history = client.get("/api/repair-boundaries/independent/versions").json()
    assert history[0] == snapshot


def test_legacy_revision_preserves_recorded_authorization_and_original_history(client) -> None:
    from app.db.models import RepairBoundaryVersion

    dataset_id = "legacy-boundary"
    _register_dataset(dataset_id, "Historical state fixture")
    region = _create_region(client, dataset_id, ["support", "counter", "defer", "open"])
    client.post(
        "/api/repair-boundaries",
        json={
            "boundary_id": "legacy",
            "source_risk_region_id": region["id"],
            "natural_language_intent": "Historical coupled boundary",
            "positive_example_ids": ["support"],
            "counterexample_ids": ["counter"],
        },
    )
    # Construct a snapshot of the old persisted contract; migration only labels it v1.
    with SessionLocal() as db:
        version = db.get(RepairBoundaryVersion, "legacy:v1")
        version.state_semantics_version = 1
        version.membership = {
            "included": ["support"],
            "excluded": ["counter"],
            "deferred": ["defer", "open"],
            "ambiguous": [],
        }
        version.deferred_ids = ["defer", "open"]
        version.explicitly_deferred_ids = ["defer"]
        db.commit()
    original = client.get("/api/repair-boundaries/legacy/versions/1").json()
    old_events = client.get("/api/repair-boundaries/legacy/provenance").json()
    revised = client.patch(
        "/api/repair-boundaries/legacy",
        json={"expected_version": 1, "positive_example_ids": [], "counterexample_ids": []},
    )
    assert revised.status_code == 200, revised.text
    assert revised.json()["state_semantics_version"] == 2
    assert revised.json()["membership"] == {
        "included": ["support"],
        "excluded": ["counter"],
        "deferred": ["defer"],
        "undecided": ["open"],
        "ambiguous": [],
    }
    assert client.get("/api/repair-boundaries/legacy/versions/1").json() == original
    assert client.get("/api/repair-boundaries/legacy/provenance").json()[:1] == old_events
    stale = client.patch(
        "/api/repair-boundaries/legacy",
        json={"expected_version": 1, "explicitly_included_ids": []},
    )
    assert stale.status_code == 409


@pytest.mark.parametrize(
    "field", ["gold_nil", "gold_nil_status", "oracle_scope", "oracle_decision"]
)
def test_runtime_contract_rejects_additional_oracle_fields(client, field) -> None:
    response = client.post(
        "/api/repair-boundaries",
        json={
            "source_risk_region_id": "unused",
            "natural_language_intent": "Stored scope",
            "contextual_conditions": [{field: "forbidden"}],
        },
    )
    assert response.status_code == 422
    assert "Evaluation-only field" in response.text


def test_semantics_migration_labels_old_snapshots_without_rewriting_content() -> None:
    import importlib.util
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, text

    path = Path(__file__).parents[1] / "migrations/versions/0012_boundary_state_semantics.py"
    spec = importlib.util.spec_from_file_location("boundary_semantics_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    migration_engine = create_engine("sqlite://")
    with migration_engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE repair_boundary_versions (id TEXT PRIMARY KEY, membership TEXT)")
        )
        connection.execute(
            text("INSERT INTO repair_boundary_versions VALUES (:id, :membership)"),
            {"id": "historical:v1", "membership": '{"included":["seed"],"deferred":["other"]}'},
        )
        before = connection.execute(
            text("SELECT membership FROM repair_boundary_versions")
        ).scalar_one()
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        after = connection.execute(
            text("SELECT membership, state_semantics_version FROM repair_boundary_versions")
        ).one()
        assert after == (before, 1)
    migration_engine.dispose()
