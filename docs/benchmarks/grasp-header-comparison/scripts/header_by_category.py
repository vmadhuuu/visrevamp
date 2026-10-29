"""Authentic-header availability and type per error category (trace-covered baseline errors).

Bounds what a headers-only condition could change: a cell whose verified header is missing or
is only a number (round number, parliament index) gains no descriptive column name.

Usage (from backend/): .venv/bin/python ../docs/benchmarks/grasp-header-comparison/scripts/header_by_category.py
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

DATA = Path("../docs/benchmarks/grasp-header-comparison/data")
QUERY = f"""
WITH e AS (
  SELECT CASE WHEN category IN ('nil_overlink', 'execution_failure') THEN category ELSE subcategory END AS grp,
         coalesce(authentic_header, '') AS header, gold_in_any_result
  FROM read_csv_auto('{DATA}/covered_errors.csv')
)
SELECT grp, count(*),
       round(avg((header = '')::int), 3),
       round(avg(regexp_matches(header, '^[0-9 .,:/()–-]+$')::int), 3),
       round(avg((lower(header) IN ('year', 'years', 'season', 'yeae'))::int), 3),
       round(avg(gold_in_any_result::int), 3)
FROM e GROUP BY grp ORDER BY 2 DESC
"""
FIELDS = ["group", "errors", "share_no_header", "share_numeric_header", "share_year_or_season_header", "share_gold_retrieved"]


def main() -> None:
    rows = [dict(zip(FIELDS, row, strict=True)) for row in duckdb.connect().execute(QUERY).fetchall()]
    (DATA / "header_by_category.json").write_text(json.dumps(rows, indent=2))
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
