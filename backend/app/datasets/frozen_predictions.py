"""Import a source-checked, frozen CEA prediction pass without exposing benchmark labels.

The artifact is an offline observation. Importing it never calls a model or repairs a cell.
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datasets.fixtures import read_rows, stable_id
from app.db.models import (
    Annotation,
    Dataset,
    EntityCache,
    ProvenanceEvent,
    SemanticColumn,
    SemanticTable,
)
from app.real_data.entity_labels import VERIFIED_STORE


def import_frozen_cea_predictions(db: Session, dataset_id: str, artifact_path: Path) -> dict:
    artifact = json.loads(artifact_path.read_text())
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise ValueError(f"Dataset is not ingested: {dataset_id}")
    if str(dataset.metadata_json.get("kg_source", "")).casefold() != "wikidata":
        raise ValueError("Frozen artifact requires the Wikidata dataset")
    cases = artifact.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Frozen artifact has no cases")
    source_tables = {str(case["table"]) for case in cases}
    tables = {
        table.source_table_identifier.rsplit("/", 1)[-1]: table
        for table in db.scalars(
            select(SemanticTable).where(SemanticTable.dataset_id == dataset_id)
        ).all()
        if table.source_table_identifier.rsplit("/", 1)[-1] in source_tables
    }
    if set(tables) != source_tables:
        raise ValueError(f"Source tables missing: {sorted(source_tables - set(tables))}")
    prepared = []
    for case in cases:
        table = tables[str(case["table"])]
        source_index = int(case["csv_row"]) - 1  # benchmark CSV row zero is the authentic header
        columns = db.scalars(
            select(SemanticColumn)
            .where(SemanticColumn.table_id == table.id)
            .order_by(SemanticColumn.position)
        ).all()
        column_index = int(case["column_index"])
        if source_index < 0 or column_index < 0 or column_index >= len(columns):
            raise ValueError("Prediction coordinate is outside the source table")
        column = columns[column_index]
        rows = read_rows(table, source_index, 1)
        if (
            len(rows) != 1
            or column.display_name != case["header"]
            or str(rows[0].get(column.source_name, "")) != case["mention"]
        ):
            raise ValueError(f"Prediction does not match authentic source cell: {case['table']}:{case['csv_row']}:{column_index}")
        prediction = case["prediction"]
        uri = str(prediction["label_uri"])
        if not uri.startswith("http://www.wikidata.org/entity/Q"):
            raise ValueError(f"Unexpected predicted entity URI: {uri}")
        annotation_id = stable_id("ann", table.id, "CEA", source_index, column_index)
        prepared.append((annotation_id, table, column, rows[0], prediction, case))
    imported = 0
    for annotation_id, table, column, row, prediction, case in prepared:
        if db.get(Annotation, annotation_id):
            continue
        db.add(
            Annotation(
                id=annotation_id,
                table_id=table.id,
                target_type="cell",
                row_id=row["__row_id"],
                cell_id=stable_id("cell", table.id, row["__row_id"], column.id),
                column_id=column.id,
                task_type="CEA",
                label_uri=prediction["label_uri"],
                label_text=prediction.get("label_text") or prediction["label_uri"],
                kg_source="Wikidata",
                model_score=float(prediction.get("confidence") or 0),
                uncertainty_category="unverified",
                status="proposed",
                alternatives=prediction.get("alternatives") or [],
                evidence={
                    "frozen_prediction_artifact": str(artifact_path.resolve()),
                    "original_model_label": prediction.get("label_text"),
                    "original_model_rationale": prediction.get("rationale"),
                    "score_kind": "uncalibrated_provider_output",
                    "source_csv_row": case["csv_row"],
                    "authentic_header": case["header"],
                },
                conflicting_evidence=[],
                requires_review=True,
                prompt_version=artifact.get("prompt_version"),
                model_identifier=artifact.get("model"),
            )
        )
        db.add(
            ProvenanceEvent(
                id=stable_id("prov", annotation_id, "frozen-prediction-import"),
                table_id=table.id,
                event_type="frozen_prediction_imported",
                actor="dataset-adapter",
                input_modality="offline",
                before_state=None,
                after_state={"annotation_id": annotation_id, "label_uri": prediction["label_uri"]},
                correction_id=None,
                propagation_id=None,
                strategy_version=None,
                latency_ms=0,
                metadata_json={"artifact": str(artifact_path.resolve()), "model": artifact.get("model"), "prompt_version": artifact.get("prompt_version")},
            )
        )
        imported += 1
    verified_entities = json.loads(VERIFIED_STORE.read_text()) if VERIFIED_STORE.exists() else {}
    cached = 0
    for qid, item in verified_entities.items():
        uri = f"http://www.wikidata.org/entity/{qid}"
        if db.get(EntityCache, (uri, "Wikidata")):
            continue
        db.add(EntityCache(
            uri=uri,
            kg_source="Wikidata",
            label=item["label"],
            payload={"uri": uri, "label": item["label"], "description": item.get("description"), "source": item.get("source")},
        ))
        cached += 1
    db.commit()
    return {"dataset_id": dataset_id, "cases_checked": len(prepared), "annotations_imported": imported, "verified_entities_cached": cached}
