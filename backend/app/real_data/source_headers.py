"""Verified source headers for reviewer display, never for benchmark inference."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb
import pyarrow.parquet as pq

from app.core.config import get_settings

GENERIC = re.compile(r"^\s*col(?:umn)?\s*\d+\s*$", re.IGNORECASE)


@lru_cache(maxsize=4096)
def verified_mammotab_headers(table_id: str) -> dict[str, Any]:
    """Recover only positionally verified headers from the immutable full source.

    SemTab row values occasionally differ from the full table. We compare rows by their
    source row index, require the same width and strong cell agreement, and withhold any
    individual column whose values do not sufficiently align. This result is UI metadata.
    """
    configured = Path(get_settings().mammotab_data_dir)
    root = configured if configured.is_absolute() else Path(__file__).resolve().parents[2] / configured
    source = root / "mammotab.duckdb"
    benchmark = root / "benchmark/semtab-2025-round-1/rows.parquet"
    unavailable: dict[str, Any] = {"verified": False, "headers": [], "reason": "source alignment unavailable"}
    if not source.is_file() or not benchmark.is_file():
        return unavailable
    try:
        bench_rows = pq.read_table(
            benchmark,
            columns=["row_index", "values"],
            filters=[("table_id", "=", table_id)],
        ).to_pylist()
        with duckdb.connect(str(source), read_only=True) as db:
            source_rows = {
                int(index): list(values)
                for index, values in db.execute(
                    "SELECT row_index, values FROM rows WHERE table_id = ?", [table_id]
                ).fetchall()
            }
            columns = db.execute(
                "SELECT column_index, display_name FROM columns WHERE table_id = ? ORDER BY column_index",
                [table_id],
            ).fetchall()
            caption_row = db.execute(
                "SELECT caption FROM tables WHERE table_id = ?", [table_id]
            ).fetchone()
    except (OSError, duckdb.Error, ValueError):
        return unavailable
    width = len(columns)
    if not bench_rows or not width or [int(row[0]) for row in columns] != list(range(width)):
        return unavailable
    if any(
        int(row["row_index"]) not in source_rows
        or len(row["values"]) != width
        or len(source_rows[int(row["row_index"])]) != width
        for row in bench_rows
    ):
        return unavailable
    compared = [0] * width
    equal = [0] * width
    for row in bench_rows:
        source_values = source_rows[int(row["row_index"])]
        for column, (left, right) in enumerate(zip(row["values"], source_values, strict=True)):
            if str(left or "").strip() or str(right or "").strip():
                compared[column] += 1
                equal[column] += str(left or "") == str(right or "")
    total = sum(compared)
    fraction = sum(equal) / total if total else 0.0
    if fraction < 0.8:
        return {**unavailable, "equal_cell_fraction": round(fraction, 3)}
    headers = [
        str(name or "").strip()
        if compared[index] and equal[index] / compared[index] >= 0.8
        and not GENERIC.fullmatch(str(name or ""))
        else ""
        for index, (_, name) in enumerate(columns)
    ]
    return {
        "verified": any(headers),
        "headers": headers,
        "equal_cell_fraction": round(fraction, 3),
        "column_equal_fractions": [round(equal[i] / compared[i], 3) if compared[i] else None for i in range(width)],
        "caption": str(caption_row[0] or "").strip() if caption_row else "",
        "source": "original MAmmoTab DuckDB; row-index, width, and cell-value alignment",
        "reason": "verified source headers" if any(headers) else "no individually aligned descriptive headers",
    }


def enrich_review_case(case: dict[str, Any]) -> dict[str, Any]:
    """Add verified source display context without mutating stored SemTab cases."""
    table_id = str(case.get("table_id") or "")
    if not table_id.startswith("mammotab25:"):
        return case
    source_id = table_id.split(":", 1)[1]
    recovered = verified_mammotab_headers(source_id)
    table_context = dict(case.get("table_context") or {})
    original_headers = list(table_context.get("headers") or [])
    table_context["benchmark_headers"] = original_headers
    table_context["source_header_provenance"] = {
        key: value for key, value in recovered.items() if key != "headers" and key != "caption"
    }
    if recovered["verified"]:
        table_context["headers"] = recovered["headers"]
        if recovered.get("caption"):
            table_context["caption"] = recovered["caption"]
    else:
        table_context["headers"] = [""] * len(original_headers)
    column_context = dict(case.get("column_context") or {})
    column = int(case.get("column_index") or 0)
    header = recovered["headers"][column] if recovered["verified"] and column < len(recovered["headers"]) else ""
    column_context["benchmark_header"] = column_context.get("header")
    column_context["header"] = header
    return {**case, "table_context": table_context, "column_context": column_context}


def warm_review_headers(table_ids: list[str]) -> None:
    """Verify each distinct source table once before serializing a review population."""
    identifiers = sorted({value.split(":", 1)[1] for value in table_ids if value.startswith("mammotab25:")})
    if not identifiers:
        return
    with ThreadPoolExecutor(max_workers=min(8, len(identifiers))) as pool:
        list(pool.map(verified_mammotab_headers, identifiers))
