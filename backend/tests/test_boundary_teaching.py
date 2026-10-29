from copy import deepcopy
from dataclasses import asdict, replace

import pytest
from sqlalchemy import event, select
from test_boundary_graph import TestEncoder, case
from test_boundary_inference import graph_with_edges

from app.boundary_graph.refinement import infer_governed_boundary
from app.boundary_graph.service import prepare_population
from app.boundary_graph.teaching import QueryConfig, preview_teaching, rank_queries
from app.db.models import Base
from app.db.session import engine
from app.schemas import AnnotationCase, BoundaryProposalRequest, TeachNextRequest


def fixture(tmp_path, positive=(), negative=(), edges=None, count=6):
    edges = edges if edges is not None else [(0, 2, 0.8), (1, 2, 0.8), (2, 3, 0.8), (2, 4, 0.8)]
    graph = graph_with_edges(tmp_path, count, edges)
    cases = [
        AnnotationCase.model_validate(
            {**case(f"case-{i:04}"), "table_id": f"table-{i}", "row_index": i}
        )
        for i in range(count)
    ]
    request = BoundaryProposalRequest(
        region_id="test",
        seed_annotation_id=cases[0].annotation_id,
        repair_action="Replace with Q2",
        positive_example_ids=list(positive),
        counterexample_ids=list(negative),
    )
    inference = infer_governed_boundary(graph, request, cases)
    return graph, cases, request, inference


def test_query_components_exact_formula_and_representative_selection(tmp_path):
    graph, cases, _, inference = fixture(tmp_path)
    before = inference.model_dump()
    result = rank_queries(graph, inference, cases)
    chosen = result.recommendation
    assert chosen.case_id == "case-0002"
    assert chosen.components.uncertainty == 1
    assert chosen.components.conflict == 0
    assert chosen.components.influence == 1
    assert chosen.components.representativeness == 1
    assert chosen.components.diversity == 1
    assert chosen.score == pytest.approx(1)
    assert chosen.components.unresolved_neighbors == 4
    assert "Representative of 4 unresolved neighbors" in chosen.reason
    assert result.excluded_counts["low_impact"] == 1  # isolated case-0005
    assert inference.model_dump() == before


def test_query_excludes_teachers_and_prefers_undecided_over_authorized(tmp_path):
    graph, cases, _, inference = fixture(tmp_path)
    result = rank_queries(graph, inference, cases, authorized_ids={"case-0002"})
    assert result.recommendation.case_id != "case-0002"
    assert result.excluded_counts["authorized"] == 1
    all_authorized = rank_queries(
        graph, inference, cases, authorized_ids={case.annotation_id for case in cases}
    )
    assert all_authorized.authorized_fallback
    assert all_authorized.recommendation.case_id == "case-0002"
    graph, cases, _, inference = fixture(tmp_path / "taught", positive=["case-0000"])
    taught = rank_queries(graph, inference, cases)
    assert taught.excluded_counts["teaching"] == 1
    assert all(item.case_id != "case-0000" for item in taught.rankings)


def test_query_filters_context_conditions_and_actionability(tmp_path):
    graph, cases, _, inference = fixture(tmp_path)
    cases[2] = cases[2].model_copy(update={"row_context": {"values": []}})
    result = rank_queries(graph, inference, cases, actionable_ids={"case-0002", "case-0003"})
    assert result.recommendation.case_id == "case-0003"
    assert result.excluded_counts["context"] == 1
    node = inference.nodes[3].model_copy(update={"eligible": False})
    inference = inference.model_copy(
        update={"nodes": [*inference.nodes[:3], node, *inference.nodes[4:]]}
    )
    result = rank_queries(graph, inference, cases, actionable_ids={"case-0002", "case-0003"})
    assert result.recommendation is None
    assert result.excluded_counts["ineligible"] == 1


def test_conflict_diversity_and_ties_are_inspectable_not_probabilities(tmp_path):
    graph, cases, _, inference = fixture(tmp_path, positive=["case-0000"], negative=["case-0004"])
    result = rank_queries(graph, inference, cases)
    middle = next(item for item in result.rankings if item.case_id == "case-0002")
    assert middle.components.conflict > 0.25
    assert "Conflicting supporting and counterexample evidence" in middle.explanations
    assert middle.components.diversity == pytest.approx(
        1 - max(inference.nodes[2].positive_connection, inference.nodes[2].negative_connection)
    )
    expected = middle.components.state_discount * (
        0.35 * middle.components.uncertainty
        + 0.35 * middle.components.influence
        + 0.20 * middle.components.representativeness
        + 0.10 * middle.components.diversity
    )
    assert middle.score == pytest.approx(expected)
    graph, cases, _, inference = fixture(tmp_path / "ties")
    tied = rank_queries(graph, inference, cases).rankings
    assert [item.case_id for item in tied[1:]] == [
        "case-0000",
        "case-0001",
        "case-0003",
        "case-0004",
    ]


def test_structurally_important_resolved_case_can_be_selected(tmp_path):
    graph, cases, _, inference = fixture(tmp_path)
    node = inference.nodes[2].model_copy(update={"suggestion": "likely_include"})
    inference = inference.model_copy(
        update={"nodes": [*inference.nodes[:2], node, *inference.nodes[3:]]}
    )
    result = rank_queries(graph, inference, cases)
    assert result.recommendation.case_id == "case-0002"
    assert result.recommendation.components.state_discount == 0.9


def test_no_high_impact_case_is_neutral_and_config_can_be_ablated(tmp_path):
    graph, cases, _, inference = fixture(tmp_path, edges=[])
    result = rank_queries(graph, inference, cases)
    assert result.recommendation is None
    assert "proceed to authorization" in result.message
    assert not result.authorized_fallback
    with pytest.raises(ValueError):
        QueryConfig(uncertainty_weight=1)
    config = QueryConfig(
        uncertainty_weight=1, influence_weight=0, representativeness_weight=0, diversity_weight=0
    )
    assert asdict(config)["uncertainty_weight"] == 1


def test_preview_matches_two_full_frozen_pipeline_runs_and_changes_nothing(tmp_path):
    graph, cases, request, inference = fixture(tmp_path, positive=["case-0000"])
    before = deepcopy(inference.model_dump())
    before_cases = [item.model_dump() for item in cases]
    adjacency = graph.adjacency.copy()
    preview = preview_teaching(graph, inference, cases, "case-0002")
    for key, field in (
        ("supporting", "positive_example_ids"),
        ("counterexample", "counterexample_ids"),
    ):
        hypothetical = request.model_copy(
            deep=True, update={field: sorted([*getattr(request, field), "case-0002"])}
        )
        expected = infer_governed_boundary(graph, hypothetical, cases)
        alternative = getattr(preview, key)
        assert alternative.result_key == expected.result_key
        assert alternative.counts == expected.counts
        changed = [
            after.case_id
            for before_node, after in zip(inference.nodes, expected.nodes, strict=True)
            if before_node.suggestion != after.suggestion
        ]
        assert alternative.changed_case_ids == changed
        assert (
            alternative.proposals_changed
            == len(changed)
            == sum(alternative.transition_counts.values())
        )
        assert (
            alternative.counts["unresolved"]
            == alternative.remaining_unresolved + alternative.transition_counts["unresolved"]
        )
    assert inference.model_dump() == before
    assert [item.model_dump() for item in cases] == before_cases
    assert (graph.adjacency != adjacency).nnz == 0
    assert request.positive_example_ids == ["case-0000"]


def test_preview_rejects_used_cases_mismatched_graph_and_other_models(tmp_path):
    graph, cases, _, inference = fixture(tmp_path, positive=["case-0000"])
    for identifier in ("case-0000", "unknown"):
        with pytest.raises(ValueError, match="eligible, unused"):
            preview_teaching(graph, inference, cases, identifier)
    with pytest.raises(ValueError, match="exact shared"):
        rank_queries(replace(graph, key="other"), inference, cases)
    with pytest.raises(ValueError, match="frozen live inference"):
        preview_teaching(
            graph, inference.model_copy(update={"model_version": "other"}), cases, "case-0002"
        )
    with pytest.raises(ValueError, match="forbidden"):
        TeachNextRequest.model_validate({"proposal_id": "p", "gold_label": "secret"})


@pytest.fixture
def api_proposal(client, monkeypatch, tmp_path):
    def prepared(features):
        return prepare_population(features, encoder=TestEncoder(), cache_directory=tmp_path)

    monkeypatch.setattr("app.real_data.proposals.prepare_population", prepared)
    monkeypatch.setattr("app.real_data.teaching.prepare_population", prepared)
    dataset = client.get("/api/datasets").json()[0]["id"]
    payloads = [
        {**case(f"query-{i}"), "dataset_id": dataset, "table_id": f"table-{i}", "row_index": i}
        for i in range(5)
    ]
    region = client.post(
        "/api/risk-regions",
        json={
            "region_id": "query-region",
            "dataset_id": dataset,
            "name": "Query test",
            "cases": payloads,
        },
    ).json()
    ids = region["case_ids"]
    correction = {
        "target_case_id": ids[0],
        "surface_value": "Triumph",
        "task_type": "CEA",
        "current_entity": {"uri": "Q1"},
        "proposed_entity": {"uri": "Q2"},
        "decision": "replace",
        "selection_source": "candidate",
    }
    body = {
        "source_risk_region_id": region["id"],
        "natural_language_intent": "Replace with Q2",
        "proposed_correction": correction,
        "positive_example_ids": [ids[0]],
        "counterexample_ids": [ids[4]],
        "explicitly_included_ids": [ids[1]],
        "deferred_ids": [ids[2]],
        "actor": "test",
    }
    response = client.post("/api/repair-boundaries", json=body)
    assert response.status_code == 201, response.text
    boundary = response.json()
    request = {
        "region_id": region["id"],
        "seed_annotation_id": ids[0],
        "boundary_id": boundary["id"],
        "boundary_version": 1,
        "repair_action": "Replace with Q2",
        "proposed_correction": correction,
        "positive_example_ids": [ids[0]],
        "counterexample_ids": [ids[4]],
        "contextual_conditions": [],
    }
    response = client.post("/api/boundary-proposals", json=request)
    assert response.status_code == 201, response.text
    return boundary, response.json(), ids


def snapshot():
    with engine.connect() as connection:
        return {
            table.name: sorted(repr(tuple(row)) for row in connection.execute(select(table)))
            for table in Base.metadata.sorted_tables
        }


def test_teach_next_and_both_previews_are_read_only_across_all_persistent_tables(
    client, api_proposal
):
    boundary, proposal, ids = api_proposal
    before = snapshot()
    writes = []

    def record(_connection, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
            writes.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        response = client.post(
            "/api/boundary-teaching/next",
            json={
                "proposal_id": proposal["id"],
                "explicitly_included_ids": [ids[1]],
                "deferred_ids": [ids[2]],
            },
        )
        assert response.status_code == 200, response.text
        query = response.json()
        assert query["recommendation"]["case_id"] == ids[3]
        for _ in range(2):
            preview = client.post(
                "/api/boundary-teaching/preview",
                json={"proposal_id": proposal["id"], "case_id": ids[3]},
            )
            assert preview.status_code == 200, preview.text
            assert preview.json()["base_result_key"] == proposal["inference"]["result_key"]
        assert not writes
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert (
        snapshot() == before
    )  # teaching, authorization, versions, history, provenance, proposals, repairs
    assert client.get(f"/api/repair-boundaries/{boundary['id']}").json()["boundary_version"] == 1


def test_teaching_queries_reject_stale_versions_and_invalid_authorization(client, api_proposal):
    boundary, proposal, ids = api_proposal
    response = client.post(
        "/api/boundary-teaching/next",
        json={"proposal_id": proposal["id"], "explicitly_included_ids": ["outside"]},
    )
    assert response.status_code == 409
    response = client.post(
        "/api/boundary-teaching/preview", json={"proposal_id": proposal["id"], "case_id": ids[0]}
    )
    assert response.status_code == 409
    response = client.patch(
        f"/api/repair-boundaries/{boundary['id']}",
        json={"expected_version": 1, "natural_language_intent": "Updated intent", "actor": "test"},
    )
    assert response.status_code == 200, response.text
    before = snapshot()
    for path, body in (("next", {}), ("preview", {"case_id": ids[3]})):
        response = client.post(
            f"/api/boundary-teaching/{path}", json={"proposal_id": proposal["id"], **body}
        )
        assert response.status_code == 409 and "Stale" in response.text
    assert snapshot() == before
