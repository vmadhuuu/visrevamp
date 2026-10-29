from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.db.models import RepairBoundary, RepairOpportunity, RiskRegion
from app.db.session import SessionLocal
from app.real_data import discovery, exploration
from app.schemas import AnnotationCase


@pytest.fixture()
def pool(client, monkeypatch):
    """Synthetic tasks exercise discovery semantics, never benchmark performance."""
    dataset_id = client.get("/api/datasets").json()[0]["id"]
    monkeypatch.setitem(discovery.DATASET_IDS, "mammotab25", dataset_id)
    # Two of the eight synthetic tasks must stay outside the curated shortlist.
    monkeypatch.setattr(discovery, "MAMMO_REVIEW_TASKS_PER_TYPE", 6)
    monkeypatch.setattr(
        discovery,
        "dataset_summaries",
        lambda db: [
            {"provenance": {"dataset_snapshot": "exploration-test"}} for _ in discovery.REAL_KEYS
        ],
    )
    specs = [
        {
            "group_id": f"mention:test-{index}",
            "raw_mention": f"Test mention {index}",
            "member_target_ids": [f"target-{index}-{cell}" for cell in range(5)],
            "member_table_ids": ["table-a", "table-b"],
            "source_group_ids": [],
            "review_situation": "Ambiguous Entity",
            "priority_score": 1 - index / 10,
            "priority_components": {"recurrence": 0.5},
            "why_surfaced": "Two cached alternatives.",
            "review_evidence": {
                "total_count": 5,
                "candidate_limit": discovery.MAMMO_QUEUE_CANDIDATE_LIMIT,
                "observed_count": 5,
                "current_links": [{"id": "Q1", "label": "One", "count": 5}],
                "candidates": [{"id": "Q1", "label": "One"}, {"id": "Q2", "label": "Two"}],
                "nil_count": 0,
                "missing_prediction_count": 0,
                "no_candidate_count": 0,
            },
        }
        for index in range(8)
    ]
    monkeypatch.setattr(exploration, "_mammo_specs", lambda db, curated=False: specs)

    def definition(db, spec):
        cases = [
            AnnotationCase(
                annotation_id=target,
                dataset_id=dataset_id,
                table_id="table-a" if cell < 3 else "table-b",
                row_index=cell,
                column_index=0,
                surface_value=spec["raw_mention"],
                current_predicted_entity={"entity_id": "Q1", "label": "One"},
                candidate_entities=[
                    {"entity_id": "Q1", "label": "One"},
                    {"entity_id": "Q2", "label": "Two"},
                ],
                row_context={
                    "values": [
                        spec["raw_mention"],
                        "planet orbit" if cell < 3 else "vehicle engine",
                    ]
                },
                table_context={"headers": ["name", "context"]},
                dataset_metadata={"annotation_type": "CEA"},
            )
            for cell, target in enumerate(spec["member_target_ids"])
        ]
        return (
            spec["group_id"],
            spec["review_situation"],
            "Test discovery",
            cases,
            spec["priority_score"],
            {
                "secondary_categories": [],
                "surface_value": spec["raw_mention"],
                "review_situation": spec["review_situation"],
                "why_surfaced": spec["why_surfaced"],
                "priority_components": spec["priority_components"],
            },
        )

    monkeypatch.setattr(exploration, "_mammo_definition", definition)
    monkeypatch.setattr(
        discovery,
        "_region_definitions",
        lambda db, key: [
            definition(db, spec) for spec in discovery._select_mammo_review_specs(specs)
        ],
    )
    return specs


def test_exploration_listing_is_lightweight_stable_and_unassessed(client, pool):
    path = "/api/real-boundary-workspace/datasets/mammotab25/explore"
    response = client.get(path)
    assert response.status_code == 200
    payload = response.json()
    assert payload["scope"] == "eligible_mentions"
    assert len(payload["tasks"]) == 8
    assert all(task["readiness"] == "not_assessed" for task in payload["tasks"])
    assert payload == client.get(path).json()
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(RiskRegion)
                .where(RiskRegion.id.like("mammotab25:region:%"))
            )
            == 0
        )
        assert db.scalar(select(func.count()).select_from(RepairOpportunity)) == 0
        assert (
            db.scalar(
                select(func.count())
                .select_from(RepairBoundary)
                .where(RepairBoundary.source_risk_region_id.like("mammotab25:region:%"))
            )
            == 0
        )
    assert client.post(path + "/wrong-snapshot-region/open").status_code == 404
    assert client.get("/api/real-boundary-workspace/datasets/unknown/explore").status_code == 404


def test_context_preview_uses_only_observed_headers_and_predictions():
    cases = [
        SimpleNamespace(table_context={"headers": ["taxon", "phylum"]}, column_index=1,
                        current_prediction={"entity_id": "Q1"}),
        SimpleNamespace(table_context={"headers": ["taxon", "phylum"]}, column_index=1,
                        current_prediction={"entity_id": "Q2"}),
        SimpleNamespace(table_context={"headers": ["col0", "col1"]}, column_index=1,
                        current_prediction=None),
    ]
    assert exploration._context_preview(cases) == [
        {"label": "phylum", "count": 2, "link_count": 2},
        {"label": "Header unavailable", "count": 1, "link_count": 1},
    ]


def test_open_materializes_one_full_task_without_growing_curated_or_authorizing(client, pool):
    path = "/api/real-boundary-workspace/datasets/mammotab25"
    listed = client.get(path + "/explore").json()["tasks"]
    extra = listed[-1]
    opened = client.post(path + f"/explore/{extra['source_risk_region_id']}/open")
    assert opened.status_code == 200
    task = opened.json()
    assert task["review_task_id"] == extra["review_task_id"]
    assert task["case_ids"] == pool[-1]["member_target_ids"]
    assert task["occurrence_count"] == 5
    assert task["review_evidence"] == extra["review_evidence"]
    assert task["metadata"]["authorizes_repair"] is False
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(RiskRegion)
                .where(RiskRegion.id.like("mammotab25:region:%"))
            )
            == 1
        )
        assert (
            db.get(RiskRegion, task["source_risk_region_id"]).metadata_json["explore_only"] is True
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(RepairBoundary)
                .where(RepairBoundary.source_risk_region_id.like("mammotab25:region:%"))
            )
            == 0
        )
    repeated = client.post(path + f"/explore/{extra['source_risk_region_id']}/open")
    assert {
        key: value
        for key, value in repeated.json().items()
        if key not in {"created_at", "updated_at"}
    } == {key: value for key, value in task.items() if key not in {"created_at", "updated_at"}}
    curated = client.get(path + "/opportunities")
    assert curated.status_code == 200
    assert len(curated.json()) == 6
    assert extra["source_risk_region_id"] not in {
        task["source_risk_region_id"] for task in curated.json()
    }
    with SessionLocal() as db:
        assert len(discovery.ensure_real_regions(db, "mammotab25", include_explored=True)) == 7
        assert (
            db.scalar(
                select(func.count())
                .select_from(RepairBoundary)
                .where(RepairBoundary.source_risk_region_id.like("mammotab25:region:%"))
            )
            == 0
        )
    assert len(client.get(path + "/explore").json()["tasks"]) == 8


def test_opening_a_curated_bookmark_first_keeps_complete_shortlist(client, pool):
    path = "/api/real-boundary-workspace/datasets/mammotab25"
    first = client.get(path + "/explore").json()["tasks"][0]
    opened = client.post(path + f"/explore/{first['source_risk_region_id']}/open")
    assert opened.status_code == 200
    curated = client.get(path + "/opportunities").json()
    assert len(curated) == 6
    assert first["source_risk_region_id"] in {task["source_risk_region_id"] for task in curated}
