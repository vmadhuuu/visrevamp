from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.annotations.providers import OpenAIAnnotationProvider, SemanticPrediction
from app.core.config import get_settings
from app.datasets.fixtures import stable_id
from app.db.models import (
    Annotation,
    BenchmarkReference,
    Dataset,
    ModelRun,
    ProvenanceEvent,
    SemanticColumn,
    SemanticTable,
)


def _target_payload(
    target: BenchmarkReference,
    column: SemanticColumn,
    row_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    metadata = target.metadata_json or {}
    payload: dict[str, Any] = {
        "target_key": target.id,
        "task_type": target.task_type,
        "column_name": column.display_name,
        "instruction": (
            "Identify the Wikidata entity for this cell."
            if target.task_type == "CEA"
            else "Identify the Wikidata class for this column."
        ),
    }
    if target.row_id:
        row = row_by_id.get(target.row_id, {})
        payload["raw_value"] = row.get(column.source_name, metadata.get("raw_value", ""))
        payload["row_context"] = {
            key: value
            for key, value in row.items()
            if not key.startswith("__") and str(value).strip()
        }
    else:
        payload["sample_values"] = (column.profile or {}).get("sample_values", [])
    return payload


def _valid_wikidata_uri(uri: str) -> bool:
    prefix = "http://www.wikidata.org/entity/Q"
    return uri.startswith(prefix) and uri.removeprefix(prefix).isdigit()


def _prediction_annotation(
    target: BenchmarkReference, prediction: SemanticPrediction, model: str
) -> Annotation | None:
    if not _valid_wikidata_uri(prediction.label_uri):
        return None
    metadata = target.metadata_json or {}
    return Annotation(
        id=target.id,
        table_id=target.table_id,
        target_type=target.target_type,
        row_id=target.row_id,
        cell_id=target.cell_id,
        column_id=target.column_id,
        task_type=target.task_type,
        label_uri=prediction.label_uri,
        label_text=prediction.label_text,
        kg_source="Wikidata",
        model_score=prediction.confidence,
        uncertainty_category=(
            "high"
            if prediction.confidence < 0.5
            else "low"
            if prediction.confidence >= 0.8
            else "medium"
        ),
        status="proposed",
        alternatives=[
            {
                "uri": item.label_uri,
                "text": item.label_text,
                "description": "Model-generated alternative",
                "kg_source": "Wikidata",
                "types": [],
            }
            for item in prediction.alternatives
            if _valid_wikidata_uri(item.label_uri)
        ],
        evidence={
            "source": "openai_responses_api",
            "provider": "openai",
            "model": model,
            "prompt_version": OpenAIAnnotationProvider.prompt_version,
            "model_rationale": prediction.rationale,
            "raw_value": metadata.get("raw_value", ""),
            "normalized_value": metadata.get("normalized_value", ""),
        },
        annotation_version=1,
    )


async def _run_batches(
    provider: OpenAIAnnotationProvider,
    payloads: list[dict[str, Any]],
    batch_size: int,
) -> tuple[list[SemanticPrediction], str]:
    predictions: list[SemanticPrediction] = []
    returned_model = provider.model
    for start in range(0, len(payloads), batch_size):
        result = await provider.annotate_table(payloads[start : start + batch_size])
        predictions.extend(result.annotations)
        returned_model = result.model
    return predictions, returned_model


def annotate_benchmark(
    db: Session,
    dataset_source: str,
    *,
    execute: bool,
    target_limit: int | None,
    table_limit: int,
    batch_size: int,
) -> dict[str, Any]:
    dataset = db.scalar(select(Dataset).where(Dataset.source == dataset_source))
    if not dataset:
        raise ValueError(f"Dataset not found: {dataset_source}")
    if not (dataset.metadata_json or {}).get("benchmark"):
        raise ValueError("OpenAI benchmark annotation requires an imported benchmark dataset")

    tables = db.scalars(
        select(SemanticTable)
        .where(SemanticTable.dataset_id == dataset.id)
        .order_by(SemanticTable.source_table_identifier)
        .limit(table_limit)
    ).all()
    targets: list[BenchmarkReference] = []
    for table in tables:
        query = (
            select(BenchmarkReference)
            .outerjoin(Annotation, Annotation.id == BenchmarkReference.id)
            .where(BenchmarkReference.table_id == table.id, Annotation.id.is_(None))
            .order_by(
                BenchmarkReference.task_type,
                BenchmarkReference.column_id,
                BenchmarkReference.row_id,
            )
        )
        targets.extend(db.scalars(query).all())
        if target_limit is not None and len(targets) >= target_limit:
            targets = targets[:target_limit]
            break

    counts: dict[str, int] = defaultdict(int)
    for target in targets:
        counts[target.task_type] += 1
    summary: dict[str, Any] = {
        "dataset": dataset_source,
        "tables_selected": len(tables),
        "targets_selected": len(targets),
        "targets_by_task": dict(counts),
        "batch_size": batch_size,
        "estimated_requests": (len(targets) + batch_size - 1) // batch_size,
        "execute": execute,
        "ground_truth_sent_to_model": False,
    }
    if not execute:
        summary["status"] = "dry_run"
        summary["next_step"] = "Repeat with --execute after setting OPENAI_API_KEY."
        return summary
    if target_limit is None:
        raise ValueError("--target-limit is required with --execute to cap API usage")
    settings = get_settings()
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set")
    if not targets:
        raise ValueError("No unannotated benchmark targets are available")

    columns = {
        column.id: column
        for table in tables
        for column in db.scalars(
            select(SemanticColumn).where(SemanticColumn.table_id == table.id)
        ).all()
    }
    rows_by_table: dict[str, dict[str, dict[str, Any]]] = {}
    for table in tables:
        rows_by_table[table.id] = {
            str(row["__row_id"]): row for row in pq.read_table(table.parquet_path).to_pylist()
        }
    payloads = [
        _target_payload(target, columns[target.column_id], rows_by_table[target.table_id])
        for target in targets
    ]
    run_id = stable_id("run", dataset.id, datetime.now(UTC).isoformat())
    run = ModelRun(
        id=run_id,
        provider="openai",
        requested_model=settings.openai_model,
        returned_model=None,
        prompt_version=OpenAIAnnotationProvider.prompt_version,
        parameters={
            "batch_size": batch_size,
            "table_limit": table_limit,
            "target_limit": target_limit,
        },
        input_count=len(payloads),
        status="running",
        completed_at=None,
        error=None,
    )
    db.add(run)
    db.commit()
    try:
        provider = OpenAIAnnotationProvider(settings.openai_api_key)
        predictions, returned_model = asyncio.run(_run_batches(provider, payloads, batch_size))
        allowed = {target.id: target for target in targets}
        applied = 0
        applied_ids: set[str] = set()
        for prediction in predictions:
            target = allowed.get(prediction.target_key)
            annotation = (
                _prediction_annotation(target, prediction, returned_model)
                if target and target.id not in applied_ids
                else None
            )
            if annotation:
                db.add(annotation)
                applied_ids.add(target.id)
                applied += 1
        run.returned_model = returned_model
        run.status = "complete"
        run.completed_at = datetime.now(UTC)
        for table_id in {target.table_id for target in targets}:
            db.add(
                ProvenanceEvent(
                    id=stable_id("prov", table_id, run_id),
                    table_id=table_id,
                    event_type="annotations_generated",
                    actor="openai",
                    input_modality="batch",
                    before_state=None,
                    after_state={"model_run_id": run_id},
                    correction_id=None,
                    propagation_id=None,
                    strategy_version=None,
                    latency_ms=None,
                    metadata_json={"provider": "openai", "model": returned_model},
                )
            )
        db.commit()
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)
        run.completed_at = datetime.now(UTC)
        db.commit()
        raise

    summary.update(
        {
            "status": "complete",
            "model_run_id": run_id,
            "returned_model": returned_model,
            "predictions_returned": len(predictions),
            "predictions_applied": applied,
        }
    )
    return summary
