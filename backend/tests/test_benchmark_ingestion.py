import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.annotations.jobs import _target_payload, annotate_benchmark
from app.datasets.benchmarks import ingest_benchmark, migrate_legacy_references
from app.datasets.frozen_predictions import import_frozen_cea_predictions
from app.db.models import (
    Annotation,
    BenchmarkReference,
    Dataset,
    SemanticColumn,
    SemanticTable,
)
from app.db.session import SessionLocal


def test_benchmark_ingestion_preserves_reference_role(client, tmp_path: Path):
    tables = tmp_path / "tables"
    ground_truth = tmp_path / "gt"
    tables.mkdir()
    ground_truth.mkdir()
    (tables / "example.csv").write_text(
        "name,country\nParis,France\nSpringfield,United States\n",
        encoding="utf-8",
    )
    (ground_truth / "cea.csv").write_text(
        "example,0,0,http://www.wikidata.org/entity/Q90\n",
        encoding="utf-8",
    )
    (ground_truth / "cta.csv").write_text(
        "example,0,http://www.wikidata.org/entity/Q515\n",
        encoding="utf-8",
    )
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text("adapter: biodivtab\n", encoding="utf-8")
    manifest = {
        "adapter": "biodivtab",
        "name": "Mini benchmark",
        "version": "test-v1",
        "table_sets": [
            {
                "split": "benchmark",
                "tables_path": str(tables),
                "cea_ground_truth": str(ground_truth / "cea.csv"),
                "cta_ground_truth": str(ground_truth / "cta.csv"),
                "row_index_base": 0,
            }
        ],
    }

    with SessionLocal() as db:
        result = ingest_benchmark(db, manifest_path, manifest)
        dataset = db.scalar(select(Dataset).where(Dataset.id == result["dataset_id"]))
        table = db.scalar(select(SemanticTable).where(SemanticTable.dataset_id == dataset.id))
        references = db.scalars(
            select(BenchmarkReference).where(BenchmarkReference.table_id == table.id)
        ).all()
        annotations = db.scalars(select(Annotation).where(Annotation.table_id == table.id)).all()

        assert result["evaluation_targets_imported"] == 2
        assert table.display_name == "example"
        assert {reference.task_type for reference in references} == {"CEA", "CTA"}
        assert annotations == []
        cea = next(reference for reference in references if reference.task_type == "CEA")
        assert cea.metadata_json["raw_value"] == "Paris"
        assert cea.accepted_uris == ["http://www.wikidata.org/entity/Q90"]
        assert client.get(f"/api/tables/{table.id}/annotations").json() == []
        column = db.get(SemanticColumn, cea.column_id)
        prompt_target = _target_payload(
            cea,
            column,
            {cea.row_id: {"__row_id": cea.row_id, "name": "Paris", "country": "France"}},
        )
        assert "Q90" not in repr(prompt_target)
        assert "accepted_uris" not in repr(prompt_target)

        db.add(
            Annotation(
                id=cea.id,
                table_id=cea.table_id,
                target_type=cea.target_type,
                row_id=cea.row_id,
                cell_id=cea.cell_id,
                column_id=cea.column_id,
                task_type=cea.task_type,
                label_uri=cea.accepted_uris[0],
                label_text="must stay hidden",
                status="reference",
                alternatives=[],
                evidence={"acceptable_uris": cea.accepted_uris},
            )
        )
        db.commit()
        assert client.get(f"/api/tables/{table.id}/annotations").json() == []
        assert client.get(f"/api/annotations/{cea.id}").status_code == 404
        assert migrate_legacy_references(db) == 1
        assert db.get(Annotation, cea.id) is None

        dry_run = annotate_benchmark(
            db,
            "biodivtab",
            execute=False,
            target_limit=2,
            table_limit=1,
            batch_size=1,
        )
        assert dry_run["status"] == "dry_run"
        assert dry_run["ground_truth_sent_to_model"] is False


def test_frozen_prediction_import_checks_authentic_cell_and_preserves_model_label(
    client, tmp_path: Path
):
    tables = tmp_path / "tables"
    tables.mkdir()
    (tables / "example.csv").write_text("phylum,class\nActinobacteria,Actinobacteria\n")
    (tmp_path / "cea.csv").write_text(
        "example,0,0,http://www.wikidata.org/entity/Q130914\n"
    )
    (tmp_path / "cta.csv").write_text(
        "example,0,http://www.wikidata.org/entity/Q130914\n"
    )
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text("adapter: biodivtab\n")
    manifest = {
        "adapter": "biodivtab",
        "name": "Frozen prediction fixture",
        "version": "test-v1",
        "kg_source": "Wikidata",
        "table_sets": [{
            "split": "benchmark",
            "tables_path": str(tables),
            "cea_ground_truth": str(tmp_path / "cea.csv"),
            "cta_ground_truth": str(tmp_path / "cta.csv"),
        }],
    }
    artifact = tmp_path / "predictions.json"
    case = {
        "table": "example",
        "csv_row": 1,
        "column_index": 0,
        "header": "phylum",
        "mention": "Actinobacteria",
        "prediction": {
            "label_uri": "http://www.wikidata.org/entity/Q25326",
            "label_text": "Actinobacteria",
            "rationale": "Frozen model output",
        },
    }
    with SessionLocal() as db:
        dataset_id = ingest_benchmark(db, manifest_path, manifest)["dataset_id"]
        artifact.write_text(json.dumps({"model": "frozen-test", "cases": [{**case, "header": "invented"}]}))
        with pytest.raises(ValueError, match="authentic source cell"):
            import_frozen_cea_predictions(db, dataset_id, artifact)
        table_id = db.scalar(select(SemanticTable.id).where(SemanticTable.dataset_id == dataset_id))
        assert db.scalars(select(Annotation).where(Annotation.table_id == table_id)).all() == []
        artifact.write_text(json.dumps({"model": "frozen-test", "cases": [case]}))
        assert import_frozen_cea_predictions(db, dataset_id, artifact)["annotations_imported"] == 1
        assert import_frozen_cea_predictions(db, dataset_id, artifact)["annotations_imported"] == 0
        annotation = db.scalar(select(Annotation).where(Annotation.table_id == table_id))
        assert annotation.evidence["original_model_label"] == "Actinobacteria"
        assert annotation.evidence["authentic_header"] == "phylum"


def test_biodivtab_coordinate_translation_refreshes_only_private_references(
    client, tmp_path: Path
):
    tables = tmp_path / "tables"
    ground_truth = tmp_path / "gt"
    tables.mkdir()
    ground_truth.mkdir()
    (tables / "example.csv").write_text(
        "name,rank\nActinobacteria,phylum\nActinobacteria,class\n", encoding="utf-8"
    )
    (ground_truth / "targets.csv").write_text(
        "example,0,0\nexample,1,0\nexample,2,0\n", encoding="utf-8"
    )
    # BioDivTab ground truth stores column before row; the row-zero target is a CSV header cell.
    (ground_truth / "cea.csv").write_text(
        "example,0,0,http://www.wikidata.org/entity/Q7432\n"
        "example,0,1,http://www.wikidata.org/entity/Q130914\n"
        'example,0,2,"NIL,http://www.wikidata.org/entity/Q26262282"\n'
        "example,1,1,http://www.wikidata.org/entity/Q999\n",
        encoding="utf-8",
    )
    (ground_truth / "cta.csv").write_text(
        "example,0,http://www.wikidata.org/entity/Q7432\n", encoding="utf-8"
    )
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text("adapter: biodivtab\n", encoding="utf-8")
    base_set = {
        "split": "benchmark",
        "tables_path": str(tables),
        "cea_ground_truth": str(ground_truth / "cea.csv"),
        "cta_ground_truth": str(ground_truth / "cta.csv"),
        "row_index_base": 0,
    }
    manifest = {
        "adapter": "biodivtab",
        "name": "Coordinate fixture",
        "version": "coordinate-v1",
        "table_sets": [base_set],
    }
    with SessionLocal() as db:
        result = ingest_benchmark(db, manifest_path, manifest)
        table = db.scalar(
            select(SemanticTable).where(SemanticTable.dataset_id == result["dataset_id"])
        )
        assert table is not None
        before = db.scalars(
            select(BenchmarkReference).where(BenchmarkReference.table_id == table.id)
        ).all()
        assert before

        corrected = {
            **manifest,
            "table_sets": [
                {
                    **base_set,
                    "cea_targets": str(ground_truth / "targets.csv"),
                    "cea_ground_truth_coordinates": "column_row",
                    "cea_ground_truth_row_offset": -1,
                }
            ],
        }
        refreshed = ingest_benchmark(
            db, manifest_path, corrected, refresh_references=True
        )
        references = db.scalars(
            select(BenchmarkReference).where(BenchmarkReference.table_id == table.id)
        ).all()
        cea = sorted(
            (reference for reference in references if reference.task_type == "CEA"),
            key=lambda reference: reference.metadata_json["source_row_index"],
        )
        assert refreshed["tables_already_present"] == 1
        assert len(cea) == 2
        assert [reference.metadata_json["raw_value"] for reference in cea] == [
            "Actinobacteria",
            "Actinobacteria",
        ]
        assert [reference.accepted_uris for reference in cea] == [
            ["http://www.wikidata.org/entity/Q130914"],
            ["NIL", "http://www.wikidata.org/entity/Q26262282"],
        ]
        assert len(references) == 3  # Header CEA is outside stored data rows; CTA remains.
        assert db.scalars(select(Annotation).where(Annotation.table_id == table.id)).all() == []
