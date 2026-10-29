from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.datasets.fixtures import normalize, stable_id
from app.db.models import (
    Annotation,
    BenchmarkReference,
    Dataset,
    ProvenanceEvent,
    SemanticColumn,
    SemanticTable,
)


@dataclass(frozen=True)
class TableSet:
    split: str
    table_dir: Path
    cea_ground_truth: Path
    cta_ground_truth: Path
    row_index_base: int
    cea_targets: Path | None
    cea_ground_truth_coordinates: str
    cea_ground_truth_row_offset: int


@dataclass
class ImportedTable:
    table: SemanticTable
    columns: list[SemanticColumn]
    rows_by_source_index: dict[int, dict[str, str]]


def _resolve(manifest_path: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (manifest_path.parent / path).resolve()


def _table_sets(manifest_path: Path, manifest: dict[str, Any]) -> list[TableSet]:
    configured = manifest.get("table_sets")
    if not isinstance(configured, list) or not configured:
        raise ValueError("Benchmark manifests require a non-empty table_sets list")
    result = []
    for item in configured:
        coordinates = str(item.get("cea_ground_truth_coordinates", "row_column"))
        if coordinates not in {"row_column", "column_row"}:
            raise ValueError(f"Unsupported CEA ground-truth coordinate order: {coordinates}")
        result.append(
            TableSet(
                split=str(item["split"]),
                table_dir=_resolve(manifest_path, str(item["tables_path"])),
                cea_ground_truth=_resolve(manifest_path, str(item["cea_ground_truth"])),
                cta_ground_truth=_resolve(manifest_path, str(item["cta_ground_truth"])),
                row_index_base=int(item.get("row_index_base", 0)),
                cea_targets=(
                    _resolve(manifest_path, str(item["cea_targets"]))
                    if item.get("cea_targets")
                    else None
                ),
                cea_ground_truth_coordinates=coordinates,
                cea_ground_truth_row_offset=int(item.get("cea_ground_truth_row_offset", 0)),
            )
        )
    return result


def _deduplicate_headers(headers: list[str]) -> list[tuple[str, str]]:
    seen: dict[str, int] = {}
    result = []
    for position, display_name in enumerate(headers):
        display_name = display_name.strip() or f"Column {position + 1}"
        count = seen.get(display_name, 0) + 1
        seen[display_name] = count
        source_name = display_name if count == 1 else f"{display_name}__{count}"
        result.append((source_name, display_name))
    return result


def _read_csv(
    path: Path, row_index_base: int, table_id: str
) -> tuple[list[tuple[str, str]], list[dict[str, str]], dict[int, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.reader(handle)
        headers = _deduplicate_headers(next(reader, []))
        if not headers:
            raise ValueError(f"Table has no header: {path}")
        records: list[dict[str, str]] = []
        rows_by_source_index: dict[int, dict[str, str]] = {}
        for position, values in enumerate(reader):
            source_index = position + row_index_base
            padded = [*values[: len(headers)], *([""] * max(0, len(headers) - len(values)))]
            row_id = stable_id("row", table_id, source_index)
            record = {
                "__row_id": row_id,
                "__source_row_index": str(source_index),
                **{
                    source_name: padded[column_position]
                    for column_position, (source_name, _) in enumerate(headers)
                },
            }
            records.append(record)
            rows_by_source_index[source_index] = record
    return headers, records, rows_by_source_index


def _profile(values: Iterable[str]) -> dict[str, Any]:
    items = list(values)
    populated = [item for item in items if item.strip()]
    return {
        "null_count": len(items) - len(populated),
        "distinct_count": len(set(populated)),
        "sample_values": populated[:5],
    }


def _display_name(path: Path, split: str) -> str:
    return path.stem if split.casefold() == "benchmark" else f"{path.stem} · {split.title()}"


def _canonical_uris(value: str) -> list[str]:
    matches = re.findall(r"(?:https?://www\.wikidata\.org/entity/)?Q\d+|\bNIL\b", value, re.I)
    uris = []
    for match in matches:
        qid = match.rsplit("/", 1)[-1].upper()
        uri = "NIL" if qid == "NIL" else f"http://www.wikidata.org/entity/{qid}"
        if uri not in uris:
            uris.append(uri)
    return uris


def _reference_mapping(
    imported: ImportedTable,
    task_type: str,
    source_row_index: int | None,
    column_position: int,
    raw_labels: str,
) -> dict[str, Any] | None:
    if column_position < 0 or column_position >= len(imported.columns):
        return None
    uris = _canonical_uris(raw_labels)
    if not uris:
        return None
    column = imported.columns[column_position]
    row = (
        imported.rows_by_source_index.get(source_row_index)
        if source_row_index is not None
        else None
    )
    if source_row_index is not None and row is None:
        return None
    row_id = row["__row_id"] if row else None
    raw_value = row.get(column.source_name, "") if row else column.display_name
    return {
        "id": stable_id(
            "ann",
            imported.table.id,
            task_type,
            source_row_index if source_row_index is not None else "column",
            column_position,
        ),
        "table_id": imported.table.id,
        "target_type": "cell" if task_type == "CEA" else "column",
        "row_id": row_id,
        "cell_id": (
            stable_id("cell", imported.table.id, row_id, column.id) if row_id is not None else None
        ),
        "column_id": column.id,
        "task_type": task_type,
        "accepted_uris": uris,
        "metadata_json": {
            "raw_value": raw_value,
            "normalized_value": normalize(raw_value),
            "source_row_index": source_row_index,
        },
    }


def _ground_truth_rows(
    path: Path,
    task_type: str,
    imported_by_source: dict[str, ImportedTable],
    *,
    cea_targets: set[tuple[str, int, int]] | None = None,
    cea_coordinates: str = "row_column",
    cea_row_offset: int = 0,
) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        for values in csv.reader(handle):
            if len(values) < (4 if task_type == "CEA" else 3):
                continue
            imported = imported_by_source.get(values[0])
            if not imported:
                continue
            if task_type == "CEA":
                if cea_coordinates == "column_row":
                    column_position, benchmark_row = int(values[1]), int(values[2])
                else:
                    benchmark_row, column_position = int(values[1]), int(values[2])
                if cea_targets is not None and (
                    values[0], benchmark_row, column_position
                ) not in cea_targets:
                    continue
                mapping = _reference_mapping(
                    imported,
                    task_type,
                    source_row_index=benchmark_row + cea_row_offset,
                    column_position=column_position,
                    raw_labels=values[3],
                )
            else:
                mapping = _reference_mapping(
                    imported,
                    task_type,
                    source_row_index=None,
                    column_position=int(values[1]),
                    raw_labels=values[2],
                )
            if mapping:
                yield mapping


def _cea_target_positions(path: Path | None) -> set[tuple[str, int, int]] | None:
    if path is None:
        return None
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        return {
            (values[0], int(values[1]), int(values[2]))
            for values in csv.reader(handle)
            if len(values) >= 3
        }


def _insert_in_batches(
    db: Session, mappings: Iterable[dict[str, Any]], batch_size: int = 5000
) -> int:
    count = 0
    batch = []
    for mapping in mappings:
        batch.append(mapping)
        if len(batch) >= batch_size:
            db.execute(insert(BenchmarkReference), batch)
            db.commit()
            count += len(batch)
            batch = []
    if batch:
        db.execute(insert(BenchmarkReference), batch)
        db.commit()
        count += len(batch)
    return count


def migrate_legacy_references(db: Session, dataset_id: str | None = None) -> int:
    """Move previously imported UI-visible references into the private evaluation table."""
    query = select(Annotation).where(Annotation.status == "reference")
    if dataset_id is not None:
        query = query.join(SemanticTable, Annotation.table_id == SemanticTable.id).where(
            SemanticTable.dataset_id == dataset_id
        )
    legacy = db.scalars(query).all()
    migrated = 0
    for annotation in legacy:
        evidence = dict(annotation.evidence or {})
        accepted_uris = list(evidence.get("acceptable_uris", [])) or [annotation.label_uri]
        if not db.get(BenchmarkReference, annotation.id):
            db.add(
                BenchmarkReference(
                    id=annotation.id,
                    table_id=annotation.table_id,
                    target_type=annotation.target_type,
                    row_id=annotation.row_id,
                    cell_id=annotation.cell_id,
                    column_id=annotation.column_id,
                    task_type=annotation.task_type,
                    accepted_uris=accepted_uris,
                    metadata_json={
                        "raw_value": evidence.get("raw_value", ""),
                        "normalized_value": evidence.get("normalized_value", ""),
                        "source_row_index": evidence.get("source_row_index"),
                    },
                )
            )
        db.delete(annotation)
        migrated += 1
    if migrated:
        db.commit()
    return migrated


def ingest_benchmark(
    db: Session,
    manifest_path: Path,
    manifest: dict[str, Any],
    table_limit: int | None = None,
    refresh_references: bool = False,
    table_ids: set[str] | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    output_dir = settings.parquet_data_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    table_sets = _table_sets(manifest_path, manifest)
    for table_set in table_sets:
        for path in (
            table_set.table_dir,
            table_set.cea_ground_truth,
            table_set.cta_ground_truth,
            *((table_set.cea_targets,) if table_set.cea_targets else ()),
        ):
            if not path.exists():
                raise ValueError(f"Benchmark path does not exist: {path}")

    source = str(manifest["adapter"]).casefold()
    version = str(manifest["version"])
    dataset_id = stable_id("ds", source, version)
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        dataset = Dataset(
            id=dataset_id,
            name=str(manifest["name"]),
            version=version,
            source=source,
            manifest_path=str(manifest_path.resolve()),
            raw_parquet_location=str(output_dir.resolve()),
            metadata_json={
                "benchmark": True,
                "kg_source": str(manifest.get("kg_source", "Wikidata")),
                "evaluation_labels": "private",
                "license": str(manifest.get("license", "See source repository")),
            },
        )
        db.add(dataset)
        db.commit()
    legacy_references_migrated = migrate_legacy_references(db, dataset_id)

    candidates = [
        (table_set, path)
        for table_set in table_sets
        for path in sorted(table_set.table_dir.glob("*.csv"))
        if table_ids is None or path.stem in table_ids
    ]
    if table_ids is not None:
        missing = table_ids - {path.stem for _, path in candidates}
        if missing:
            raise ValueError(f"Benchmark tables not found: {', '.join(sorted(missing))}")
    if table_limit is not None:
        candidates = candidates[:table_limit]

    imported_by_set: dict[str, dict[str, ImportedTable]] = {
        table_set.split: {} for table_set in table_sets
    }
    imported_tables = 0
    skipped_tables = 0
    for table_set, path in candidates:
        source_identifier = f"{table_set.split}/{path.stem}"
        existing = db.scalar(
            select(SemanticTable).where(
                SemanticTable.dataset_id == dataset_id,
                SemanticTable.source_table_identifier == source_identifier,
            )
        )
        if existing:
            desired_name = _display_name(path, table_set.split)
            if existing.display_name != desired_name:
                existing.display_name = desired_name
                db.commit()
            skipped_tables += 1
            if refresh_references:
                columns = list(
                    db.scalars(
                        select(SemanticColumn)
                        .where(SemanticColumn.table_id == existing.id)
                        .order_by(SemanticColumn.position)
                    ).all()
                )
                records = pq.read_table(existing.parquet_path).to_pylist()
                imported_by_set[table_set.split][path.stem] = ImportedTable(
                    table=existing,
                    columns=columns,
                    rows_by_source_index={
                        int(record["__source_row_index"]): record for record in records
                    },
                )
            continue
        if refresh_references:
            # A reference repair never imports additional tables or changes stored predictions.
            continue
        table_id = stable_id("tbl", dataset_id, source_identifier)
        headers, records, rows_by_source_index = _read_csv(path, table_set.row_index_base, table_id)
        parquet_path = output_dir / f"{table_id}.parquet"
        pq.write_table(pa.Table.from_pylist(records), parquet_path)
        table = SemanticTable(
            id=table_id,
            dataset_id=dataset_id,
            display_name=_display_name(path, table_set.split),
            source_table_identifier=source_identifier,
            row_count=len(records),
            column_count=len(headers),
            parquet_path=str(parquet_path.resolve()),
            metadata_json={
                "benchmark": True,
                "split": table_set.split,
                "source_csv": str(path),
                "source_row_index_base": table_set.row_index_base,
            },
        )
        db.add(table)
        columns = []
        for position, (source_name, display_name) in enumerate(headers):
            column = SemanticColumn(
                id=stable_id("col", table_id, position),
                table_id=table_id,
                source_name=source_name,
                display_name=display_name,
                position=position,
                primitive_type="string",
                profile=_profile(record[source_name] for record in records),
            )
            db.add(column)
            columns.append(column)
        db.add(
            ProvenanceEvent(
                id=stable_id("prov", table_id, "benchmark-import"),
                table_id=table_id,
                event_type="benchmark_table_imported",
                actor="dataset-adapter",
                input_modality="offline",
                before_state=None,
                after_state={"rows": len(records), "columns": len(headers)},
                correction_id=None,
                propagation_id=None,
                strategy_version=None,
                latency_ms=0,
                metadata_json={"split": table_set.split, "source": source},
            )
        )
        db.commit()
        imported_by_set[table_set.split][path.stem] = ImportedTable(
            table=table,
            columns=columns,
            rows_by_source_index=rows_by_source_index,
        )
        imported_tables += 1

    evaluation_targets = 0
    for table_set in table_sets:
        imported = imported_by_set[table_set.split]
        if not imported:
            continue
        targets = _cea_target_positions(table_set.cea_targets)
        cea_rows = list(
            _ground_truth_rows(
                table_set.cea_ground_truth,
                "CEA",
                imported,
                cea_targets=targets,
                cea_coordinates=table_set.cea_ground_truth_coordinates,
                cea_row_offset=table_set.cea_ground_truth_row_offset,
            )
        )
        cta_rows = list(_ground_truth_rows(table_set.cta_ground_truth, "CTA", imported))
        if refresh_references:
            table_ids = [item.table.id for item in imported.values()]
            db.execute(delete(BenchmarkReference).where(BenchmarkReference.table_id.in_(table_ids)))
            for rows in (cea_rows, cta_rows):
                for start in range(0, len(rows), 5000):
                    db.execute(insert(BenchmarkReference), rows[start : start + 5000])
            db.commit()
            evaluation_targets += len(cea_rows) + len(cta_rows)
        else:
            evaluation_targets += _insert_in_batches(db, cea_rows)
            evaluation_targets += _insert_in_batches(db, cta_rows)

    total_tables = db.scalar(
        select(func.count())
        .select_from(SemanticTable)
        .where(SemanticTable.dataset_id == dataset_id)
    )
    total_evaluation_targets = db.scalar(
        select(func.count())
        .select_from(BenchmarkReference)
        .join(SemanticTable, BenchmarkReference.table_id == SemanticTable.id)
        .where(SemanticTable.dataset_id == dataset_id)
    )
    dataset.metadata_json = {
        **(dataset.metadata_json or {}),
        "ingested_table_count": int(total_tables or 0),
        "evaluation_labels": "private",
    }
    dataset.metadata_json.pop("ground_truth_role", None)
    dataset.metadata_json.pop("reference_annotation_count", None)
    db.commit()
    return {
        "dataset_id": dataset_id,
        "source": source,
        "tables_imported": imported_tables,
        "tables_already_present": skipped_tables,
        "tables_total": int(total_tables or 0),
        "evaluation_targets_imported": evaluation_targets,
        "evaluation_targets_total": int(total_evaluation_targets or 0),
        "legacy_references_hidden": legacy_references_migrated,
    }
