from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Dataset

DATASET_ID = "mammotab25-full"
DATASET_SOURCE = "mammotab25"
DATASET_VERSION = "2025-full"
ARCHIVE_ROOT = "mammotab_dataset_semtab"
JSON_PREFIX = f"{ARCHIVE_ROOT}/json/"
TABLE_PREFIX = f"{ARCHIVE_ROOT}/tables/"
MEMBERS = {
    "cea_targets": f"{ARCHIVE_ROOT}/target/CEA_mammotab_target.csv",
    "cta_targets": f"{ARCHIVE_ROOT}/target/CTA_mammotab_target.csv",
    "cea_ground_truth": f"{ARCHIVE_ROOT}/gt/CEA_mammotab_gt.csv",
    "cta_ground_truth": f"{ARCHIVE_ROOT}/gt/CTA_mammotab_gt.csv",
}

TARGET_SCHEMA = pa.schema(
    [
        ("target_id", pa.string()),
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("task_type", pa.string()),
    ]
)
GROUND_TRUTH_SCHEMA = pa.schema(
    [
        ("target_id", pa.string()),
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("task_type", pa.string()),
        ("official_label", pa.string()),
        ("accepted_uris", pa.list_(pa.string())),
        ("label_state", pa.string()),
    ]
)
TABLE_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("display_name", pa.string()),
        ("caption", pa.string()),
        ("row_count", pa.int64()),
        ("column_count", pa.int32()),
        ("missing_cell_count", pa.int64()),
        ("nonempty_cell_count", pa.int64()),
        ("challenge_tags", pa.list_(pa.string())),
        ("challenge_metadata", pa.string()),
    ]
)
COLUMN_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("column_id", pa.string()),
        ("column_index", pa.int32()),
        ("source_name", pa.string()),
        ("display_name", pa.string()),
        ("primitive_type", pa.string()),
    ]
)
ROW_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("row_id", pa.string()),
        ("row_index", pa.int64()),
        ("values", pa.list_(pa.string())),
    ]
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _part_rows(directory: Path) -> int:
    return sum(
        pq.ParquetFile(path).metadata.num_rows for path in sorted(directory.glob("part-*.parquet"))
    )


def _write_records(path: Path, schema: pa.Schema, records: list[dict[str, Any]]) -> None:
    if not records or path.exists():
        return
    temporary = path.with_suffix(".parquet.tmp")
    table = pa.Table.from_pylist(records, schema=schema)
    pq.write_table(table, temporary, compression="zstd", compression_level=7)
    os.replace(temporary, path)


def _canonical_uris(label: str) -> list[str]:
    if label in {"", "NIL", "UNKNOWN"}:
        return []
    values = re.split(r"[\s|]+", label.strip())
    return sorted({item for item in values if item.startswith(("http://", "https://"))})


def _target_id(task_type: str, table_id: str, row_index: int, column_index: int) -> str:
    raw = f"{task_type}:{table_id}:{row_index}:{column_index}".encode()
    return f"m25-{hashlib.sha1(raw).hexdigest()[:24]}"  # noqa: S324 - stable identity only


def _stream_csv_member(
    archive: zipfile.ZipFile,
    member: str,
    output_dir: Path,
    schema: pa.Schema,
    transform: Callable[[list[str]], dict[str, Any]],
    *,
    batch_rows: int = 100_000,
) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    success = output_dir / "_SUCCESS"
    existing = _part_rows(output_dir)
    if success.exists():
        return existing

    part_index = len(list(output_dir.glob("part-*.parquet")))
    records: list[dict[str, Any]] = []
    seen = 0
    with archive.open(member) as binary:
        reader = csv.reader(io.TextIOWrapper(binary, encoding="utf-8-sig", newline=""))
        for row in reader:
            if not row:
                continue
            if seen < existing:
                seen += 1
                continue
            records.append(transform(row))
            seen += 1
            if len(records) >= batch_rows:
                _write_records(output_dir / f"part-{part_index:06d}.parquet", schema, records)
                part_index += 1
                records = []
    if records:
        _write_records(output_dir / f"part-{part_index:06d}.parquet", schema, records)
    success.touch()
    return seen


def _target_transform(task_type: str) -> Callable[[list[str]], dict[str, Any]]:
    def transform(row: list[str]) -> dict[str, Any]:
        table_id = row[0].strip()
        if task_type == "CEA":
            row_index, column_index = int(row[1]), int(row[2])
        else:
            row_index, column_index = -1, int(row[1])
        return {
            "target_id": _target_id(task_type, table_id, row_index, column_index),
            "table_id": table_id,
            "row_index": row_index,
            "column_index": column_index,
            "task_type": task_type,
        }

    return transform


def _ground_truth_transform(task_type: str) -> Callable[[list[str]], dict[str, Any]]:
    def transform(row: list[str]) -> dict[str, Any]:
        table_id = row[0].strip()
        if task_type == "CEA":
            row_index, column_index, label = int(row[1]), int(row[2]), row[3].strip()
        else:
            row_index, column_index, label = -1, int(row[1]), row[2].strip()
        state = label if label in {"NIL", "UNKNOWN"} else "labeled"
        return {
            "target_id": _target_id(task_type, table_id, row_index, column_index),
            "table_id": table_id,
            "row_index": row_index,
            "column_index": column_index,
            "task_type": task_type,
            "official_label": label,
            "accepted_uris": _canonical_uris(label),
            "label_state": state,
        }

    return transform


def _read_json_prefix(archive: zipfile.ZipFile, member: str) -> dict[str, Any]:
    marker = b'"external_context"'
    payload = bytearray()
    with archive.open(member) as stream:
        while True:
            chunk = stream.read(1 << 20)
            if not chunk:
                break
            payload.extend(chunk)
            marker_at = payload.find(marker)
            if marker_at >= 0:
                prefix = bytes(payload[:marker_at]).rstrip()
                if prefix.endswith(b","):
                    prefix = prefix[:-1]
                return json.loads(prefix + b"\n}")
            if len(payload) > 128 * 1024 * 1024:
                raise ValueError(f"JSON prefix exceeds 128 MiB: {member}")
    return json.loads(payload)


def _primitive_type(values: Iterable[str]) -> str:
    counts: Counter[str] = Counter()
    for value in values:
        clean = value.strip().replace(",", "")
        if not clean:
            continue
        try:
            float(clean)
            counts["number"] += 1
        except ValueError:
            counts["string"] += 1
    if counts["number"] and counts["number"] >= counts["string"] * 2:
        return "number"
    return "string"


def _normalize_table(
    archive: zipfile.ZipFile,
    member: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    table_id = Path(member).stem
    try:
        source = _read_json_prefix(archive, member)
        header_rows = source.get("header") or []
        headers = [str(value or "") for value in (header_rows[-1] if header_rows else [])]
        cells = source.get("cells") or []
        data_rows = cells[len(header_rows) :] if header_rows else cells
        caption = str(source.get("caption") or "").strip()
        if caption.casefold() == "none":
            caption = ""
    except (json.JSONDecodeError, KeyError, ValueError):
        csv_member = f"{TABLE_PREFIX}{table_id}.csv"
        with archive.open(csv_member) as binary:
            csv_rows = list(csv.reader(io.TextIOWrapper(binary, encoding="utf-8-sig", newline="")))
        headers = [str(value or "") for value in (csv_rows[0] if csv_rows else [])]
        data_rows = csv_rows[1:]
        caption = ""

    column_count = len(headers)
    if not column_count:
        column_count = max((len(row) for row in data_rows), default=0)
        headers = [f"col{index}" for index in range(column_count)]
    headers = [header.strip() or f"col{index}" for index, header in enumerate(headers)]
    normalized_rows = [
        [str(value or "") for value in list(row[:column_count])]
        + [""] * max(0, column_count - len(row))
        for row in data_rows
    ]
    normalized_rows = [row[:column_count] for row in normalized_rows]

    all_values = [value for row in normalized_rows for value in row]
    nonempty = [value for value in all_values if value.strip()]
    missing = len(all_values) - len(nonempty)
    distinct = len(set(nonempty))
    duplicate_ratio = 1 - distinct / len(nonempty) if nonempty else 0.0
    missing_ratio = missing / len(all_values) if all_values else 0.0
    tags: list[str] = []
    meaningful_header = any(not re.fullmatch(r"col\d+", header, re.I) for header in headers)
    tags.append("header" if meaningful_header else "no_header")
    if caption:
        tags.append("caption")
    if column_count > 1:
        tags.append("multi_column")
    if column_count >= 10:
        tags.append("wide")
    if len(normalized_rows) >= 100:
        tags.append("long")
    if len(normalized_rows) >= 1_000:
        tags.append("very_long")
    if missing_ratio >= 0.2:
        tags.append("sparse")
    if duplicate_ratio >= 0.2:
        tags.append("repeated_values")
    primitive_types = [
        _primitive_type(row[index] for row in normalized_rows) for index in range(column_count)
    ]
    if len(set(primitive_types)) > 1:
        tags.append("mixed_types")

    display_stub = " · ".join(headers[:3])
    display_name = caption or display_stub or f"MammoTab {table_id}"
    table = {
        "table_id": table_id,
        "display_name": display_name[:240],
        "caption": caption,
        "row_count": len(normalized_rows),
        "column_count": column_count,
        "missing_cell_count": missing,
        "nonempty_cell_count": len(nonempty),
        "challenge_tags": sorted(set(tags)),
        "challenge_metadata": json.dumps(
            {
                "missing_ratio": round(missing_ratio, 6),
                "duplicate_ratio": round(duplicate_ratio, 6),
                "header_present": meaningful_header,
                "caption_present": bool(caption),
            },
            separators=(",", ":"),
        ),
    }
    columns = [
        {
            "table_id": table_id,
            "column_id": f"{table_id}:c{index}",
            "column_index": index,
            "source_name": f"col{index}",
            "display_name": headers[index],
            "primitive_type": primitive_types[index],
        }
        for index in range(column_count)
    ]
    rows = [
        {
            "table_id": table_id,
            "row_id": f"{table_id}:r{index}",
            "row_index": index,
            "values": values,
        }
        for index, values in enumerate(normalized_rows)
    ]
    return table, columns, rows


def _ingest_raw_tables(
    archive: zipfile.ZipFile,
    root: Path,
    *,
    chunk_tables: int,
    progress: Callable[[dict[str, Any]], None] | None,
) -> dict[str, int]:
    table_dir, column_dir, row_dir = root / "tables", root / "columns", root / "rows"
    for directory in (table_dir, column_dir, row_dir):
        directory.mkdir(parents=True, exist_ok=True)
    entries = sorted(
        info.filename
        for info in archive.infolist()
        if info.filename.startswith(JSON_PREFIX) and info.filename.endswith(".json")
    )
    total_tables = len(entries)
    checkpoint_path = root / "ingestion-checkpoint.json"
    checkpoint = (
        json.loads(checkpoint_path.read_text(encoding="utf-8")) if checkpoint_path.exists() else {}
    )
    completed = int(checkpoint.get("tables_completed", 0))
    row_count = int(checkpoint.get("rows_completed", 0))

    for start in range(completed, total_tables, chunk_tables):
        end = min(start + chunk_tables, total_tables)
        suffix = f"{start:07d}-{end:07d}.parquet"
        table_path = table_dir / f"part-{suffix}"
        column_path = column_dir / f"part-{suffix}"
        row_path = row_dir / f"part-{suffix}"
        tables: list[dict[str, Any]] = []
        columns: list[dict[str, Any]] = []
        rows: list[dict[str, Any]] = []
        for member in entries[start:end]:
            table, table_columns, table_rows = _normalize_table(archive, member)
            tables.append(table)
            columns.extend(table_columns)
            rows.extend(table_rows)
        _write_records(table_path, TABLE_SCHEMA, tables)
        _write_records(column_path, COLUMN_SCHEMA, columns)
        _write_records(row_path, ROW_SCHEMA, rows)
        row_count += len(rows)
        completed = end
        checkpoint = {
            "phase": "raw_tables",
            "tables_completed": completed,
            "tables_total": total_tables,
            "rows_completed": row_count,
            "updated_at": _now_iso(),
        }
        _atomic_json(checkpoint_path, checkpoint)
        if progress:
            progress(checkpoint)
    for directory in (table_dir, column_dir, row_dir):
        (directory / "_SUCCESS").touch()
    return {"table_count": total_tables, "row_count": row_count}


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def build_duckdb_index(root: Path) -> Path:
    database_path = root / "mammotab.duckdb"
    connection = duckdb.connect(str(database_path))
    paths = {
        "tables": _sql_path(root / "tables" / "part-*.parquet"),
        "columns": _sql_path(root / "columns" / "part-*.parquet"),
        "rows": _sql_path(root / "rows" / "part-*.parquet"),
        "cea_targets": _sql_path(root / "targets" / "CEA" / "part-*.parquet"),
        "cta_targets": _sql_path(root / "targets" / "CTA" / "part-*.parquet"),
        "cea_ground_truth": _sql_path(root / "ground_truth" / "CEA" / "part-*.parquet"),
        "cta_ground_truth": _sql_path(root / "ground_truth" / "CTA" / "part-*.parquet"),
    }
    for name, path in paths.items():
        connection.execute(
            f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet('{path}', union_by_name=true)"
        )
    connection.execute("DROP TABLE IF EXISTS table_index")
    connection.execute(
        """
        CREATE TABLE table_index AS
        WITH cea AS (
            SELECT table_id, count(*)::BIGINT AS cea_target_count
            FROM cea_targets GROUP BY table_id
        ), cta AS (
            SELECT table_id, count(*)::BIGINT AS cta_target_count
            FROM cta_targets GROUP BY table_id
        )
        SELECT t.*, coalesce(cea.cea_target_count, 0) AS cea_target_count,
               coalesce(cta.cta_target_count, 0) AS cta_target_count
        FROM tables t
        LEFT JOIN cea USING (table_id)
        LEFT JOIN cta USING (table_id)
        """
    )
    connection.execute("CREATE UNIQUE INDEX table_index_id ON table_index(table_id)")
    connection.execute("ANALYZE table_index")
    connection.close()
    return database_path


def _dataset_metadata(root: Path, counts: dict[str, int], status: str) -> dict[str, Any]:
    return {
        "corpus_kind": "parquet_duckdb",
        "status": status,
        "root": str(root.resolve()),
        "duckdb_path": str((root / "mammotab.duckdb").resolve()),
        "tables_glob": str((root / "tables" / "part-*.parquet").resolve()),
        "columns_glob": str((root / "columns" / "part-*.parquet").resolve()),
        "rows_glob": str((root / "rows" / "part-*.parquet").resolve()),
        "targets": {
            "CEA": str((root / "targets" / "CEA" / "part-*.parquet").resolve()),
            "CTA": str((root / "targets" / "CTA" / "part-*.parquet").resolve()),
        },
        "ground_truth": {
            "CEA": str((root / "ground_truth" / "CEA" / "part-*.parquet").resolve()),
            "CTA": str((root / "ground_truth" / "CTA" / "part-*.parquet").resolve()),
        },
        **counts,
        "updated_at": _now_iso(),
    }


def ingest_mammotab(
    db: Session,
    archive_path: Path,
    *,
    output_dir: Path | None = None,
    chunk_tables: int = 1_000,
) -> dict[str, Any]:
    archive_path = archive_path.resolve()
    if not archive_path.exists():
        raise ValueError(f"MammoTab archive not found: {archive_path}")
    root = (output_dir or get_settings().mammotab_data_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    available = shutil.disk_usage(root).free
    if available < 5 * 1024**3:
        raise ValueError(
            f"At least 5 GiB free is required for streaming ingestion; found {available / 1024**3:.1f} GiB"
        )

    dataset = db.get(Dataset, DATASET_ID)
    if not dataset:
        dataset = Dataset(
            id=DATASET_ID,
            name="MammoTab 25 (full)",
            version=DATASET_VERSION,
            source=DATASET_SOURCE,
            manifest_path=str(archive_path),
            raw_parquet_location=str((root / "rows").resolve()),
            metadata_json=_dataset_metadata(root, {}, "ingesting"),
        )
        db.add(dataset)
        db.commit()
    elif dataset.metadata_json.get("status") == "ready" and (root / "mammotab.duckdb").exists():
        return {"dataset_id": dataset.id, **dataset.metadata_json, "resumed": True}

    counts: dict[str, int] = {}

    def update_progress(progress_value: dict[str, Any]) -> None:
        dataset.metadata_json = {
            **dataset.metadata_json,
            "ingestion_progress": progress_value,
            "updated_at": _now_iso(),
        }
        db.add(dataset)
        db.commit()

    with zipfile.ZipFile(archive_path) as archive:
        counts["cea_target_count"] = _stream_csv_member(
            archive,
            MEMBERS["cea_targets"],
            root / "targets" / "CEA",
            TARGET_SCHEMA,
            _target_transform("CEA"),
        )
        counts["cta_target_count"] = _stream_csv_member(
            archive,
            MEMBERS["cta_targets"],
            root / "targets" / "CTA",
            TARGET_SCHEMA,
            _target_transform("CTA"),
        )
        counts["cea_reference_count"] = _stream_csv_member(
            archive,
            MEMBERS["cea_ground_truth"],
            root / "ground_truth" / "CEA",
            GROUND_TRUTH_SCHEMA,
            _ground_truth_transform("CEA"),
        )
        counts["cta_reference_count"] = _stream_csv_member(
            archive,
            MEMBERS["cta_ground_truth"],
            root / "ground_truth" / "CTA",
            GROUND_TRUTH_SCHEMA,
            _ground_truth_transform("CTA"),
        )
        update_progress({"phase": "targets_and_references", **counts})
        raw_counts = _ingest_raw_tables(
            archive,
            root,
            chunk_tables=chunk_tables,
            progress=update_progress,
        )
        counts.update(raw_counts)

    index_path = build_duckdb_index(root)
    dataset.metadata_json = _dataset_metadata(root, counts, "ready")
    dataset.raw_parquet_location = str((root / "rows").resolve())
    db.add(dataset)
    db.commit()
    return {
        "dataset_id": dataset.id,
        "archive": str(archive_path),
        "duckdb_path": str(index_path),
        **counts,
        "resumed": False,
    }
