import json
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.annotations.mammotab import (
    PREDICTION_SCHEMA,
    create_corpus_run,
    prepare_corpus_shard,
)
from app.annotations.mammotab_benchmark import (
    build_benchmark_groups,
    calibrate_benchmark,
    ingest_official_benchmark,
    prepare_benchmark_embeddings,
    rank_benchmark_groups,
)
from app.annotations.mammotab_hybrid import (
    approve_paid_execution,
    assert_budget_allows_submission,
    build_group_index,
    calibrate_hybrid,
)
from app.datasets.mammotab import DATASET_ID, _target_id, ingest_mammotab
from app.db.session import SessionLocal


@pytest.fixture(autouse=True)
def tiny_archive_disk_budget(monkeypatch):
    """Mini archives need kilobytes; isolate their tests from the corpus's 5-GiB resource gate."""
    disk_usage = shutil.disk_usage
    monkeypatch.setattr("app.datasets.mammotab.shutil.disk_usage", lambda path: disk_usage(path)._replace(free=6 * 1024**3))


def test_full_corpus_ingestion_rejects_insufficient_disk(client, tmp_path, monkeypatch):
    archive = _mini_archive(tmp_path / "tiny.zip")
    disk_usage = shutil.disk_usage
    monkeypatch.setattr("app.datasets.mammotab.shutil.disk_usage", lambda path: disk_usage(path)._replace(free=1024))
    with SessionLocal() as db, pytest.raises(ValueError, match="At least 5 GiB"):
        ingest_mammotab(db, archive, output_dir=tmp_path / "processed")


def _mini_archive(path: Path) -> Path:
    root = "mammotab_dataset_semtab"
    tables = {
        "TABA0001": {
            "caption": "Capital cities",
            "header": [["city", "country"]],
            "cells": [
                ["city", "country", "", ""],
                ["Paris", "France", "", ""],
                ["Springfield", "United States", "", ""],
            ],
            "cell_types": [["STRING", "STRING"]] * 3,
            "external_context": {"hidden": "large source article"},
            "entity": [[""], ["Q999999999"], ["Q888888888"]],
            "tags": {"header": True},
        },
        "TABA0002": {
            "caption": "Publishers",
            "header": [["name"]],
            "cells": [["name", ""], ["Triumph", ""]],
            "cell_types": [["STRING"], ["STRING"]],
            "external_context": {"hidden": "another source article"},
            "entity": [[""], ["Q777777777"]],
            "tags": {"header": True},
        },
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for table_id, payload in tables.items():
            archive.writestr(f"{root}/json/{table_id}.json", json.dumps(payload))
        archive.writestr(
            f"{root}/target/CEA_mammotab_target.csv",
            "TABA0001,0,0\nTABA0001,1,0\nTABA0002,0,0\n",
        )
        archive.writestr(
            f"{root}/target/CTA_mammotab_target.csv",
            "TABA0001,0\nTABA0002,0\n",
        )
        archive.writestr(
            f"{root}/gt/CEA_mammotab_gt.csv",
            "TABA0001,0,0,http://www.wikidata.org/entity/Q999999999\n"
            "TABA0001,1,0,UNKNOWN\nTABA0002,0,0,NIL\n",
        )
        archive.writestr(
            f"{root}/gt/CTA_mammotab_gt.csv",
            "TABA0001,0,http://www.wikidata.org/entity/Q515\nTABA0002,0,UNKNOWN\n",
        )
    return path


def _mini_official_subset(path: Path) -> Path:
    root = "mammotab_semtab_2025"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            f"{root}/tables/TABA0001.csv",
            "city,country\nParis,France\nSpringfield,United States\n",
        )
        archive.writestr(f"{root}/tables/TABA0002.csv", "name\nTriumph\n")
        archive.writestr(
            f"{root}/target_mammotab_2025.csv",
            "TABA0001,1,0\nTABA0001,2,0\nTABA0002,1,0\n",
        )
    return path


class CandidateSearch:
    def search(self, query, context, limit=None):
        assert context == {}
        return [
            {
                "uri": "http://www.wikidata.org/entity/Q90",
                "label": query,
                "description": "retrieved candidate",
                "aliases": [],
                "types": ["city"],
                "kg_source": "wikidata",
                "retrieval_score": 1.0,
                "retrieval_method": "test",
            }
        ]


def test_full_corpus_ingestion_stores_ground_truth_separately_and_pages(client, tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        result = ingest_mammotab(db, archive, output_dir=output, chunk_tables=1)

    assert result["table_count"] == 2
    assert result["cea_target_count"] == 3
    assert result["cea_reference_count"] == 3
    assert pq.read_table(output / "ground_truth" / "CEA").num_rows == 3
    assert pq.read_table(output / "targets" / "CEA").schema.names == [
        "target_id",
        "table_id",
        "row_index",
        "column_index",
        "task_type",
    ]

    overview = client.get(f"/api/datasets/{DATASET_ID}/corpus/overview")
    assert overview.status_code == 200
    assert overview.json()["table_count"] == 2
    page = client.get(f"/api/datasets/{DATASET_ID}/corpus/tables?limit=1")
    assert page.status_code == 200
    assert page.json()["total"] == 2
    table_id = page.json()["items"][0]["table_id"]
    rows = client.get(f"/api/datasets/{DATASET_ID}/corpus/tables/{table_id}/rows")
    assert rows.status_code == 200
    assert "Q999999999" not in rows.text
    assert "official_label" not in rows.text
    projection = client.get(
        f"/api/datasets/{DATASET_ID}/corpus/tables/{table_id}/projection?max_rows=10"
    )
    assert projection.status_code == 200
    assert projection.json()["feature_source"] == "local-tfidf+categorical+numeric-row-context-v1"
    assert projection.json()["source_row_count"] == rows.json()["total"]
    assert {point["row_id"] for point in projection.json()["points"]} == {
        row["row_id"] for row in rows.json()["items"]
    }


def test_grouped_batch_payload_never_contains_official_labels(client, tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        ingest_mammotab(db, archive, output_dir=output, chunk_tables=2)
        run = create_corpus_run(db, model="gpt-5.6-sol", force_new_run=True)
        result = prepare_corpus_shard(
            db,
            run.id,
            candidate_search=CandidateSearch(),
            max_requests=1,
            max_bytes=2_000_000,
        )
        input_path = Path(result["prepared_shard"]["input_path"])
        payload = input_path.read_text(encoding="utf-8")
        assert result["prepared_shard"]["target_count"] == 2
        assert "Q999999999" not in payload
        assert "Q888888888" not in payload
        assert "official_label" not in payload
        assert "accepted_uris" not in payload
        assert "Q90" in payload


def test_hybrid_grouping_calibration_and_budget_guard(tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        ingest_mammotab(db, archive, output_dir=output, chunk_tables=2)
        run = create_corpus_run(db, model="gpt-5.6-sol", force_new_run=True)
        grouping = build_group_index(db, run.id)
        assert grouping["target_count"] == 3
        assert grouping["reference_annotations_used"] is False

        report = calibrate_hybrid(
            db,
            run.id,
            sample_groups=3,
            candidate_search=CandidateSearch(),
        )
        assert report["paid_calls_submitted"] is False
        assert report["reference_annotations_used"] is False
        assert report["projection"]["expected_corpus_prediction_percent"] == 100
        prediction_path = Path(run.prediction_path) / "predictions" / "part-calibration.parquet"
        assert prediction_path.exists()
        assert "Q999999999" not in str(pq.read_table(prediction_path).to_pylist())

        with pytest.raises(ValueError, match="has not been approved"):
            assert_budget_allows_submission(run, projected_incremental_cost=0.01)
        approved = approve_paid_execution(
            db,
            run.id,
            approved_limit_usd=1.0,
            approval_note="unit-test approval",
        )
        assert approved["configuration"]["paid_execution_approved"] is True
        assert_budget_allows_submission(run, projected_incremental_cost=0.01)


def test_official_subset_uses_header_offset_and_keeps_references_isolated(tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    subset = _mini_official_subset(tmp_path / "mammotab-subset.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        ingest_mammotab(db, archive, output_dir=output, chunk_tables=2)
        indexed = ingest_official_benchmark(db, archive_path=subset)
        groups = build_benchmark_groups(db)

    assert indexed["table_file_count"] == 2
    assert indexed["target_count"] == 3
    assert indexed["ground_truth_count"] == 3
    assert indexed["ground_truth_visible_to_model"] is False
    benchmark_root = output / "benchmark" / "semtab-2025-round-1"
    targets = pq.read_table(benchmark_root / "targets.parquet").to_pylist()
    assert targets[0]["challenge_row_index"] == targets[0]["row_index"] + 1
    assert targets[0]["raw_value"] == "Paris"
    assert "official_label" not in pq.read_schema(benchmark_root / "targets.parquet").names
    assert "accepted_uris" not in pq.read_schema(benchmark_root / "groups.parquet").names
    assert groups["ground_truth_used"] is False


def test_benchmark_calibration_uses_configured_luna_and_requires_budget_approval(tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    subset = _mini_official_subset(tmp_path / "mammotab-subset.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        ingest_mammotab(db, archive, output_dir=output, chunk_tables=2)
        ingest_official_benchmark(db, archive_path=subset)
        run = create_corpus_run(db, model="gpt-5.6-luna", force_new_run=True)
        build_group_index(db, run.id)
        report = calibrate_benchmark(
            db,
            run.id,
            sample_groups=3,
            candidate_search=CandidateSearch(),
        )

        assert report["model"] == "gpt-5.6-luna"
        assert report["paid_calls_submitted"] is False
        assert report["actual_api_cost"] == 0
        assert report["ground_truth_used_for_grouping_candidates_or_prompts"] is False
        assert report["projection"]["hard_cap"] == 100
        with pytest.raises(ValueError, match="has not been approved"):
            assert_budget_allows_submission(run, projected_incremental_cost=0.01)
        approved = approve_paid_execution(
            db,
            run.id,
            approved_limit_usd=1.0,
            approval_note="unit-test approval",
        )
        assert approved["configuration"]["paid_execution_approved"] is True


def test_curated_embedding_batch_is_real_scoped_and_contains_no_references(tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    subset = _mini_official_subset(tmp_path / "mammotab-subset.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        ingest_mammotab(db, archive, output_dir=output, chunk_tables=2)
        ingest_official_benchmark(db, archive_path=subset)
        run = create_corpus_run(db, model="gpt-5.6-luna", force_new_run=True)
        build_group_index(db, run.id)
        calibrate_benchmark(db, run.id, sample_groups=3, candidate_search=CandidateSearch())
        approve_paid_execution(
            db,
            run.id,
            approved_limit_usd=1.0,
            approval_note="unit-test curated approval",
            execution_scope="official_benchmark",
        )
        ranking = rank_benchmark_groups(db, run.id, candidate_search=CandidateSearch())
        prepared = prepare_benchmark_embeddings(db, run.id)

    assert ranking["complete"] is True
    assert prepared["projection"]["scope"] == "official_benchmark"
    assert prepared["projection"]["embedding_input_count"] > 0
    payload = Path(prepared["batches"][0]["input_path"]).read_text(encoding="utf-8")
    assert '"url":"/v1/embeddings"' in payload
    assert '"model":"text-embedding-3-small"' in payload
    assert "Q999999999" not in payload
    assert "accepted_uris" not in payload
    assert "official_label" not in payload


def test_corpus_group_correction_previews_boundary_and_requires_confirmation(client, tmp_path):
    archive = _mini_archive(tmp_path / "mammotab.zip")
    output = tmp_path / "processed"
    with SessionLocal() as db:
        ingest_mammotab(db, archive, output_dir=output, chunk_tables=2)
        run = create_corpus_run(db, model="gpt-5.6-luna", force_new_run=True)
        prediction_dir = Path(run.prediction_path) / "predictions"
        prediction_dir.mkdir(parents=True, exist_ok=True)
        group_id = "test-shared-group"
        targets = [
            (_target_id("CEA", "TABA0001", 0, 0), "TABA0001", "Paris", True),
            (_target_id("CEA", "TABA0002", 0, 0), "TABA0002", "Triumph", False),
        ]
        records = []
        for target_id, table_id, raw_value, representative in targets:
            records.append(
                {
                    "target_id": target_id,
                    "table_id": table_id,
                    "row_index": 0,
                    "column_index": 0,
                    "raw_value": raw_value,
                    "status": "predicted",
                    "predicted_entity_uri": "http://www.wikidata.org/entity/Q90",
                    "predicted_entity_label": "Paris",
                    "kg_source": "wikidata",
                    "model_confidence": 0.6,
                    "uncertainty": "medium",
                    "explanation": "Persisted test prediction",
                    "evidence": "[]",
                    "conflicting_evidence": "[]",
                    "alternatives": "[]",
                    "requires_review": True,
                    "model_identifier": "gpt-5.6-luna",
                    "prompt_version": "test",
                    "prompt_hash": "test",
                    "predicted_at": datetime.now(UTC),
                    "input_tokens": 1,
                    "cached_input_tokens": 0,
                    "output_tokens": 1,
                    "cost": 0.001,
                    "response_id": "resp-test",
                    "shard_id": "shard-test",
                    "error": None,
                    "annotation_source": "luna",
                    "candidate_list": "[]",
                    "group_id": group_id,
                    "group_size": 2,
                    "representative_target_id": targets[0][0],
                    "is_representative": representative,
                    "propagation_status": (
                        "representative" if representative else "propagated_exact_context"
                    ),
                    "propagation_confidence": 0.6,
                    "expected_blast_radius": 2,
                    "verification_status": "unreviewed",
                    "decision_cache_key": "cached-test-decision",
                    "embedding_model": "text-embedding-3-small",
                    "embedding_tokens": 1,
                    "embedding_cost": 0.0,
                }
            )
        pq.write_table(
            pa.Table.from_pylist(records, schema=PREDICTION_SCHEMA),
            prediction_dir / "part-test.parquet",
        )

    preview = client.post(
        "/api/corpus-corrections/preview",
        json={
            "dataset_id": DATASET_ID,
            "table_id": "TABA0001",
            "target_id": targets[0][0],
            "row_index": 0,
            "column_index": 0,
            "prediction_version": 1,
            "previous_label": {
                "uri": "http://www.wikidata.org/entity/Q90",
                "text": "Paris",
            },
            "proposed_label": {
                "uri": "http://www.wikidata.org/entity/Q123",
                "text": "Corrected entity",
            },
            "group_id": group_id,
            "propagate": True,
        },
    )
    assert preview.status_code == 200
    assert preview.json()["impact"] | {"sample_targets": []} == {
        "scope": "annotation_group",
        "group_id": group_id,
        "targets": 2,
        "tables": 2,
        "propagated": 1,
        "sample_targets": [],
    }
    preview_id = preview.json()["id"]
    rejected = client.post(
        f"/api/corpus-corrections/{preview_id}/apply",
        json={"prediction_version": 1, "confirm_propagation": False},
    )
    assert rejected.status_code == 409
    applied = client.post(
        f"/api/corpus-corrections/{preview_id}/apply",
        json={"prediction_version": 1, "confirm_propagation": True},
    )
    assert applied.status_code == 200
    propagated = client.get(
        f"/api/datasets/{DATASET_ID}/corpus/tables/TABA0002/predictions"
    ).json()[0]
    assert propagated["effective_entity_uri"] == "http://www.wikidata.org/entity/Q123"
    assert propagated["review_status"] == "human_corrected"

    undone = client.post(f"/api/corpus-corrections/{preview_id}/undo")
    assert undone.status_code == 200
    restored = client.get(f"/api/datasets/{DATASET_ID}/corpus/tables/TABA0002/predictions").json()[
        0
    ]
    assert restored["effective_entity_uri"] == "http://www.wikidata.org/entity/Q90"
    assert restored["review_status"] == "unreviewed"
