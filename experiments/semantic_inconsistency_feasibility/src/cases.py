"""Source context for units: readable member rows, wider context, and population summaries.

Used by the adjudication packets, Method C tools and the LLM analyst baselines. Read-only.
"""

from __future__ import annotations

import csv
import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fcommon import DATA, MAMMOTAB_DB, P1


@lru_cache(maxsize=4)
def units(dataset: str) -> pd.DataFrame:
    return pd.read_parquet(DATA / f"units_{dataset}.parquet").set_index("unit_id", drop=False)


@lru_cache(maxsize=1)
def _aida_docs() -> dict[str, tuple[str, str]]:
    docs = pd.read_parquet(P1 / "data" / "corpus" / "aida" / "docs.parquet")
    return {d: (t, x) for d, t, x in zip(docs.doc_id, docs.title, docs.text, strict=True)}


@lru_cache(maxsize=1)
def _aida_offsets() -> dict[str, tuple[int, int]]:
    occ = pd.read_parquet(P1 / "data" / "corpus" / "aida" / "occurrences.parquet", columns=["occ_id", "start", "end"])
    return {o: (s, e) for o, s, e in zip(occ.occ_id, occ.start, occ.end, strict=True)}


@lru_cache(maxsize=2)
def _tables(dataset: str) -> dict[str, Any]:
    return json.loads((P1 / "data" / "corpus" / dataset / "tables.json").read_text())


@lru_cache(maxsize=256)
def _csv(path: str) -> list[list[str]]:
    with Path(path).open(newline="", encoding="utf-8", errors="replace") as handle:
        return list(csv.reader(handle))


_mt = None


def _mammotab() -> Any:
    global _mt
    if _mt is None:
        import duckdb

        _mt = duckdb.connect(str(MAMMOTAB_DB), read_only=True)
        _mt.execute("SET enable_progress_bar=false")
    return _mt


def wide_context(dataset: str, unit_id: str, tokens: int = 70, rows: int = 4) -> dict[str, Any]:
    """AIDA: headline plus +-tokens around the mention. Tables: header, the full row and nearby rows."""
    u = units(dataset).loc[unit_id]
    if dataset == "aida":
        title, text = _aida_docs()[u.source_id]
        start, end = _aida_offsets()[unit_id]
        left, right = text[:start].split(), text[end:].split()
        return {"unit_id": unit_id, "document": u.source_id, "headline": title,
                "context": " ".join(left[-tokens:]) + " [[" + u.mention + "]] " + " ".join(right[:tokens])}
    if dataset == "mammotab":
        con = _mammotab()
        header = [h for (h,) in con.execute("SELECT display_name FROM columns WHERE table_id=? ORDER BY column_index", [u.source_id]).fetchall()]
        meta = con.execute("SELECT display_name, caption, row_count FROM table_index WHERE table_id=?", [u.source_id]).fetchone()
        got = con.execute("SELECT row_index, values FROM rows WHERE table_id=? AND row_index BETWEEN ? AND ? ORDER BY row_index",
                          [u.source_id, int(u.row) - rows, int(u.row) + rows]).fetchall()
        return {"unit_id": unit_id, "table": u.source_id, "caption": meta[1] if meta else None, "n_rows": meta[2] if meta else None,
                "header": header, "target": {"row": int(u.row), "column": header[int(u.col)] if int(u.col) < len(header) else int(u.col)},
                "rows": {int(r): [str(v)[:60] if v is not None else "" for v in vals] for r, vals in got}}
    table = _tables(dataset)[u.source_id]
    data = _csv(table["path"])
    header = table.get("source_match", {}).get("headers") if table.get("source_match") else None
    header = header or table["benchmark_header"]
    lo, hi = max(1, int(u.row) - rows), min(len(data), int(u.row) + rows + 1)
    return {"unit_id": unit_id, "table": u.source_id, "family": u.family_id, "header": header,
            "target": {"row": int(u.row), "column": header[int(u.col)] if int(u.col) < len(header) else int(u.col)},
            "rows": {r: [v[:60] for v in data[r]] for r in range(lo, hi)}}


def member(dataset: str, unit_id: str, with_label: bool = True) -> dict[str, Any]:
    u = units(dataset).loc[unit_id]
    out = {"unit_id": unit_id, "source": u.source_id, "source_family": u.family_id, "role": u.role, "topic": u.topic, "context": u.ctx}
    if with_label:
        out["reference_answer"] = u.answer
    return out


def population_summary(dataset: str, key: str, with_labels: bool = True, limit: int = 12) -> dict[str, Any]:
    frame = units(dataset)
    pop = frame[frame.key == key]
    out: dict[str, Any] = {"key": key, "occurrences": len(pop), "sources": int(pop.source_id.nunique()), "families": int(pop.family_id.nunique())}
    if with_labels:
        rows = []
        for (answer, role), g in pop.groupby(["answer", "role"]):
            rows.append({"answer": answer, "role": role, "occurrences": len(g), "sources": int(g.source_id.nunique()),
                         "families": int(g.family_id.nunique()), "example_units": g.unit_id.head(3).tolist()})
        out["by_answer_and_role"] = sorted(rows, key=lambda r: -r["occurrences"])[:limit]
    return out
