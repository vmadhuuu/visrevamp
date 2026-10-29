from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from scipy import sparse
from sqlalchemy import func, select

from app.boundary_graph.features import ALLOWED_FEATURE_FIELDS, runtime_features
from app.boundary_graph.graph import ExactContextualKnn, GraphConfig
from app.boundary_graph.representation import (
    CHANNELS,
    EmbeddingCache,
    LocalMiniLMEncoder,
    prepare_representation,
)
from app.boundary_graph.runtime_observations import load_runtime_observations
from app.boundary_graph.service import population_features, prepare_population
from app.consequences import mammotab_runtime
from app.core.config import get_settings
from app.datasets.fixtures import BOUNDARY_TEACHING_REGION_ID
from app.db.models import BoundaryProposal, RepairBoundaryVersion
from app.db.session import SessionLocal


def case(identifier="a", *, mention="Triumph", header="manufacturer", values=None):
    return {
        "annotation_id": identifier,
        "dataset_id": "dataset",
        "surface_value": mention,
        "column_index": 0,
        "row_context": {"values": values or [mention, "automobile", "England"]},
        "column_context": {"header": header},
        "table_context": {"headers": [header, "industry", "country"], "caption": "Manufacturers"},
        "dataset_metadata": {"annotation_type": "CEA"},
        "current_predicted_entity": {"entity_id": "Q1", "uri": "Q1", "label": "Current"},
        "candidate_entities": [
            {
                "entity_id": "Q2",
                "types": ["car manufacturer"],
                "label": "Triumph Motor Company",
                "description": "British automobile manufacturer",
                "aliases": ["Triumph"],
                "evidence": {"ranker_score": 0.8},
            }
        ],
    }


class TestEncoder:
    # Fixture encoder tests graph/cache contracts; performance measurements use the real model.
    __test__ = False
    version = "fixture-semantic-v1"

    def __init__(self):
        self.calls = 0

    def encode(self, texts):
        self.calls += 1
        return np.asarray(
            [[1, 0, 0] if "automobile" in text else [0, 1, 0] for text in texts], dtype=np.float32
        )


def features(count=4):
    return tuple(runtime_features(case(f"case-{i:04}")) for i in range(count))


def test_whitelist_reads_no_unknown_metadata_or_gold():
    class WhitelistDict(dict):
        def __init__(self, channel, contents):
            super().__init__(contents)
            self.channel = channel

        def get(self, key, default=None):
            assert key in ALLOWED_FEATURE_FIELDS[self.channel], f"Non-whitelisted access: {key}"
            return super().get(key, default)

    item = case()
    for field in ("row_context", "column_context", "table_context", "dataset_metadata"):
        item[field] = WhitelistDict(
            field,
            {**item[field], "gold_entity": "SECRET", "correct": True, "learned_risk_score": 1},
        )
    item["current_predicted_entity"] = WhitelistDict("entity", item["current_predicted_entity"])
    candidate = item["candidate_entities"][0]
    candidate["evidence"] = WhitelistDict(
        "candidate_evidence", {**candidate["evidence"], "correctness": True}
    )
    item["candidate_entities"] = [WhitelistDict("candidate", candidate)]
    feature = runtime_features(
        WhitelistDict(
            "case",
            {
                **item,
                "gold_nil_status": False,
                "oracle_scope": ["a"],
                "risk_signals": {"gold": "SECRET"},
            },
        )
    )
    assert "SECRET" not in json.dumps(asdict(feature))
    assert not hasattr(feature, "gold_entity")
    assert feature.prediction_state == "linked"
    assert "industry: automobile" in feature.semantic_text
    assert feature.candidates[0].score == 0.8


def test_nested_context_values_are_not_stringified():
    item = case(values=["Triumph", {"gold_entity": "SECRET"}, "England"])
    item["table_context"]["caption"] = {"oracle_decision": "SECRET"}
    assert "SECRET" not in runtime_features(item).semantic_text


@pytest.mark.parametrize(
    ("prediction", "status", "expected"),
    [
        (None, "", "unknown"),
        (None, "NIL", "nil"),
        ({"entity_id": "NIL"}, "", "nil"),
        ({"entity_id": "Q1"}, "NIL", "linked"),
    ],
)
def test_prediction_states_are_explicit(prediction, status, expected):
    item = case()
    item["current_predicted_entity"] = prediction
    item["dataset_metadata"]["prediction_status"] = status
    assert runtime_features(item).prediction_state == expected


def test_all_channels_and_inspectable_runtime_candidate_evidence(tmp_path):
    graph, _ = prepare_population(features(), encoder=TestEncoder(), cache_directory=tmp_path)
    representation = graph.representation
    assert set(representation.channels) == set(CHANNELS)
    assert all(sparse.isspmatrix_csr(matrix) for matrix in representation.channels.values())
    assert "entity:Q2" in representation.feature_names["candidate"]
    assert "type:car manufacturer" in representation.feature_names["candidate"]
    assert "state:linked" in representation.feature_names["prediction"]
    assert set(graph.edge_evidence(0, 1)) == set(CHANNELS)


def test_cached_representation_and_graph_survive_process_objects(tmp_path):
    encoder = TestEncoder()
    first, _ = prepare_population(features(), encoder=encoder, cache_directory=tmp_path)
    assert encoder.calls == 1
    second_encoder = TestEncoder()
    second, _ = prepare_population(
        tuple(reversed(features())), encoder=second_encoder, cache_directory=tmp_path
    )
    assert second.cache_hit and second.representation.cache_hit
    assert second_encoder.calls == 0
    assert first.key == second.key
    np.testing.assert_array_equal(first.adjacency.toarray(), second.adjacency.toarray())


def test_teaching_authorization_gold_and_risk_do_not_change_cache_keys(tmp_path):
    encoder = TestEncoder()
    first, _ = prepare_population(
        (runtime_features(case()),), encoder=encoder, cache_directory=tmp_path
    )
    changed = case()
    changed.update(
        positive_example_ids=["a"],
        explicitly_included_ids=["a"],
        gold_entity="Q-GOLD",
        oracle_scope=["a"],
        correctness=True,
        risk_signals={"learned_risk_score": 0.9},
    )
    changed["table_context"]["gold_nil"] = True
    second, _ = prepare_population(
        (runtime_features(changed),), encoder=encoder, cache_directory=tmp_path
    )
    assert first.key == second.key and second.cache_hit


@pytest.mark.parametrize("channel", ["row", "schema", "candidate", "prediction", "model", "config"])
def test_runtime_changes_invalidate_appropriate_cache(tmp_path, channel):
    encoder = TestEncoder()
    original = features()
    first, _ = prepare_population(original, encoder=encoder, cache_directory=tmp_path)
    changed = list(original)
    config = GraphConfig()
    if channel == "row":
        changed[0] = replace(changed[0], surrounding_pairs=(("industry", "motorcycle"),))
    elif channel == "schema":
        changed[0] = replace(changed[0], column_name="brand")
    elif channel == "candidate":
        changed[0] = replace(changed[0], candidates=())
    elif channel == "prediction":
        changed[0] = replace(changed[0], prediction_id="Q3")
    elif channel == "model":
        encoder.version = "fixture-semantic-v2"
    else:
        config = GraphConfig(k=2)
    second, _ = prepare_population(
        tuple(changed), encoder=encoder, cache_directory=tmp_path, config=config
    )
    assert second.key != first.key
    assert (second.representation.key == first.representation.key) == (channel == "config")
    if channel in {"candidate", "prediction", "config"}:
        assert encoder.calls == 1  # Reuse unchanged semantic text, even when other channels change.


def test_context_free_identical_mentions_predictions_and_candidates_are_isolated(tmp_path):
    items = []
    for identifier in ["a", "b"]:
        item = case(identifier)
        item.update(row_context={}, column_context={}, table_context={})
        items.append(runtime_features(item))
    graph, _ = prepare_population(tuple(items), encoder=TestEncoder(), cache_directory=tmp_path)
    assert graph.adjacency.nnz == 0


def test_positional_schema_and_table_identifiers_cannot_supply_context(tmp_path):
    items = []
    for identifier in ["a", "b"]:
        item = case(identifier)
        item.update(
            row_context={"values": ["Triumph"]},
            column_context={"header": "col0"},
            table_context={"headers": ["col0"], "display_name": "table-123456"},
        )
        items.append(runtime_features(item))
    graph, _ = prepare_population(tuple(items), encoder=TestEncoder(), cache_directory=tmp_path)
    assert graph.adjacency.nnz == 0
    assert graph.representation.feature_names["schema"] == ["column_count:1", "task:CEA"]


def test_schema_structure_alone_cannot_bridge_semantically_different_rows(tmp_path):
    first = runtime_features(case("a", header="col0"))
    first = replace(first, headers=("col0", "col1"))
    second = replace(first, case_id="b", surrounding_pairs=(("col1", "newspaper"),))
    graph, _ = prepare_population((first, second), encoder=TestEncoder(), cache_directory=tmp_path)
    assert graph.adjacency.nnz == 0


@pytest.mark.parametrize("field", ["normalized_mention", "dataset_id", "annotation_type"])
def test_graph_rejects_mixed_populations(tmp_path, field):
    original = features(2)
    with pytest.raises(ValueError, match="one mention"):
        prepare_population(
            (original[0], replace(original[1], **{field: "different"})),
            encoder=TestEncoder(),
            cache_directory=tmp_path,
        )


def test_lexical_variant_is_not_silently_added(tmp_path):
    with pytest.raises(ValueError):
        prepare_population(
            (runtime_features(case("a")), runtime_features(case("b", mention="Triumf"))),
            encoder=TestEncoder(),
            cache_directory=tmp_path,
        )


def test_sparse_graph_bounds_symmetry_and_deterministic_ties(tmp_path):
    config = GraphConfig(k=3, seed=42, block_size=7)
    original = features(80)
    representation = prepare_representation(
        original, tmp_path / "r", EmbeddingCache(tmp_path / "e", TestEncoder())
    )
    first = ExactContextualKnn().build(representation, config)
    second = ExactContextualKnn().build(representation, config)
    assert first.nnz <= 2 * len(original) * config.k
    assert not first.diagonal().any()
    assert (first != first.T).nnz == 0
    assert (first != second).nnz == 0
    assert list(first[79].indices) == [0, 1, 2]
    assert np.isfinite(first.data).all()


@pytest.mark.parametrize("count", [0, 1])
def test_empty_and_singleton_populations(tmp_path, count):
    graph, _ = prepare_population(features(count), encoder=TestEncoder(), cache_directory=tmp_path)
    assert graph.adjacency.shape == (count, count) and graph.adjacency.nnz == 0


def test_explicit_tfidf_baseline_never_calls_neural_encoder(tmp_path):
    encoder = TestEncoder()
    graph, _ = prepare_population(
        features(), encoder=encoder, cache_directory=tmp_path, semantic_mode="tfidf"
    )
    assert encoder.calls == 0
    assert graph.representation.encoder_version.startswith("tfidf")


def test_tfidf_baseline_runs_without_a_local_neural_model(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "boundary_encoder_dir", tmp_path / "missing-model")
    graph, _ = prepare_population(
        features(), cache_directory=tmp_path / "cache", semantic_mode="tfidf"
    )
    assert graph.representation.encoder_version.startswith("tfidf")


def test_complete_mention_index_ignores_gold_artifacts_and_invalidates_source_changes(
    tmp_path, monkeypatch
):
    from app.real_data import discovery

    monkeypatch.setattr(discovery, "ROOT", tmp_path)
    path = tmp_path / "backend/data/mammotab25/benchmark/semtab-2025-round-1/targets.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(
        pa.Table.from_pylist(
            [
                {"target_id": "a", "raw_value": " TRIumph "},
                {"target_id": "b", "raw_value": "Triumph"},
                {"target_id": "variant", "raw_value": "Triumf"},
            ]
        ),
        path,
    )
    assert discovery._mammo_mention_target_ids("triumph") == ("a", "b")
    pq.write_table(
        pa.Table.from_pylist(
            [
                {"target_id": "a", "raw_value": "Triumph"},
                {"target_id": "b", "raw_value": "Triumph"},
                {"target_id": "new-c", "raw_value": "Triumph"},
            ]
        ),
        path,
    )
    assert discovery._mammo_mention_target_ids("triumph") == ("a", "b", "new-c")


def test_population_preparation_covers_mentions_outside_review_region(client):
    from app.db.models import AnnotationCaseRecord

    region = client.get(f"/api/risk-regions/{BOUNDARY_TEACHING_REGION_ID}").json()
    seed_id = region["case_ids"][0]
    with SessionLocal() as db:
        seed = db.get(AnnotationCaseRecord, seed_id)
        db.add(
            AnnotationCaseRecord(
                id="additional-occurrence",
                dataset_id=seed.dataset_id,
                table_identifier="additional-table",
                row_index=0,
                column_index=0,
                surface_value=seed.surface_value,
                current_prediction={"entity_id": "Q-new"},
                candidate_entities=[],
                row_context={"values": [seed.surface_value, "automobile"]},
                column_context={"header": "manufacturer"},
                table_context={},
                risk_signals={},
                related_case_ids=[],
                region_ids=[],
                review_status="unreviewed",
                dataset_metadata={
                    "annotation_type": seed.dataset_metadata.get("annotation_type", "CEA")
                },
            )
        )
        db.commit()
        population = population_features(db, region["id"], seed_id)
    assert "additional-occurrence" in {feature.case_id for feature in population}
    assert "additional-occurrence" not in region["case_ids"]


def test_corrupt_graph_cache_is_rebuilt(tmp_path):
    encoder = TestEncoder()
    first, _ = prepare_population(features(), encoder=encoder, cache_directory=tmp_path)
    path = tmp_path / "graphs" / first.key / "adjacency.npz"
    path.write_bytes(b"corrupt")
    second, _ = prepare_population(features(), encoder=encoder, cache_directory=tmp_path)
    assert not second.cache_hit and second.representation.cache_hit
    assert (first.adjacency != second.adjacency).nnz == 0


def test_runtime_loader_uses_only_runtime_artifacts_and_explicit_columns(monkeypatch):
    paths = []

    def read(path, *, columns):
        paths.append((str(path), columns))
        assert "/evaluation/" not in str(path) and "/analysis/" not in str(path)
        assert not {
            "accepted_uris",
            "label_state",
            "correct",
            "luna_correct",
            "learned_risk_score",
            "final_correctness",
        } & set(columns)
        defaults = {
            "target_id": ["a"],
            "table_id": ["table"],
            "row_index": [0],
            "column_index": [0],
            "raw_value": ["Triumph"],
            "normalized_value": ["triumph"],
            "normalized_header": ["manufacturer"],
            "row_context": ["car"],
            "schema_context": ["industry"],
            "predicted_entity_uri": ["Q1"],
            "status": ["linked"],
            "candidate_list": ["[]"],
            "group_id": ["group"],
            "safe_to_propagate": [False],
            "context_homogeneity": [0.8],
        }
        return pd.DataFrame({column: defaults[column] for column in columns})

    monkeypatch.setattr(pd, "read_parquet", read)
    dataset = load_runtime_observations(Path("/runtime"))
    assert len(paths) == 4
    assert not hasattr(dataset, "gold_for_oracle") and not hasattr(dataset, "_gold")
    assert not hasattr(dataset, "learned_ceiling_for_plotting")


def test_consequence_runtime_has_no_gold_or_oracle_arrays():
    dataset, _ = mammotab_runtime()
    assert not hasattr(dataset, "_gold") and not hasattr(dataset, "gold_for_oracle")
    assert not {"correct", "accepted_uris", "learned_risk_score", "label_state"} & set(
        dataset.observations.columns
    )


def test_preparation_endpoint_is_read_only_and_inspectable(client, monkeypatch, tmp_path):
    import app.api.routes as routes

    monkeypatch.setattr(
        routes,
        "prepare_population",
        lambda features: prepare_population(
            features, encoder=TestEncoder(), cache_directory=tmp_path
        ),
    )
    region = client.get(f"/api/risk-regions/{BOUNDARY_TEACHING_REGION_ID}").json()
    seed = region["case_ids"][0]
    with SessionLocal() as db:
        versions = db.scalar(select(func.count()).select_from(RepairBoundaryVersion))
        proposals = db.scalar(select(func.count()).select_from(BoundaryProposal))
        population = population_features(db, region["id"], seed)
    response = client.get(
        f"/api/risk-regions/{region['id']}/context-graph",
        params={"seed_annotation_id": seed, "case_annotation_id": seed},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["population_size"] == len(population)
    assert payload["configuration"]["k"] == 15
    assert "semantic_text" in payload["selected_case"]
    assert not {"membership", "suggestion", "boundary_support"} & set(payload)
    with SessionLocal() as db:
        assert versions == db.scalar(select(func.count()).select_from(RepairBoundaryVersion))
        assert proposals == db.scalar(select(func.count()).select_from(BoundaryProposal))
    assert (
        client.get(
            f"/api/risk-regions/{region['id']}/context-graph",
            params={"seed_annotation_id": "outside"},
        ).status_code
        == 409
    )


@pytest.mark.skipif(
    not (get_settings().boundary_encoder_dir / "manifest.json").exists(),
    reason="Local model is explicitly provisioned, never downloaded by tests",
)
def test_actual_offline_semantic_encoder_encodes_meaning():
    encoder = LocalMiniLMEncoder(get_settings().boundary_encoder_dir)
    vectors = encoder.encode(
        [
            "A British automobile manufacturer builds cars.",
            "An English car company produces motor vehicles.",
            "A newspaper publishes daily political news.",
        ]
    )
    assert vectors.shape == (3, 384)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2]
    np.testing.assert_allclose(
        encoder.encode(["A British automobile manufacturer builds cars."])[0], vectors[0], atol=1e-5
    )
