"""Build one label-joined *unit* table per dataset (offline, no model calls).

A unit is one annotated mention (text span or table cell) with its reference answer and enough
source context to compare it with other units of the same mention population.

Columns: unit_id, dataset, source_id, row, col, family_id, mention, key, role, topic, answer, nil,
gold_raw, bench_split, partition, hetero, ctx, ctx_sig.

- ``key``      conservative mention key (Phase 1 normalization).
- ``role``     AIDA: NER tag. Tables: normalized column header ("" if the benchmark anonymized it).
- ``topic``    AIDA: news-desk headline prefix (e.g. SOCCER). Tables: table header signature.
- ``family_id`` independent-source cluster. AIDA: near-duplicate document clusters (computed here).
               2T/BioDivTab: Phase 1 families. MammoTab: per table here; near-duplicate tables are
               merged inside each candidate group by ``detect.py`` (no page provenance is shipped).
- ``ctx``      human-readable context, only for units in heterogeneous populations.
- ``ctx_sig``  normalized local-context signature for identical-context detection.

Usage: python -I src/build_units.py [aida|biodivtab|toughtables|mammotab ...]
"""

from __future__ import annotations

import csv
import json
import re
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fcommon import (
    DATA,
    MAMMOTAB_DB,
    P1,
    answer_of,
    components,
    conservative_key,
    partition,
    previously_examined_keys,
    write_json,
)

TOPIC = re.compile(r"^([A-Z][A-Z /&]+?) - ")
DIGITS = re.compile(r"\d")
GENERIC_HEADER = re.compile(r"^\s*col(umn)?\s*\d+\s*$", re.IGNORECASE)
WINDOW = 25  # tokens each side for the readable AIDA context
SIG_WINDOW = 6  # tokens each side for the identical-context signature
MAMMOTAB_SAMPLE_MOD = 10  # tables with hash(table_id) % 10 == 0 (about 10% of 838,930)


def _norm_token(token: str) -> str:
    return DIGITS.sub("0", token.casefold())


def _clip(value: object, limit: int = 60) -> str:
    text = "" if value is None or (isinstance(value, float) and np.isnan(value)) else str(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _mark_hetero(frame: pd.DataFrame) -> pd.Series:
    hetero = pd.Series(False, index=frame.index)
    for idx in frame.groupby("key").groups.values():
        if len(idx) < 2:
            continue
        answers = frame.loc[idx, "answer"].tolist()
        if len(set(answers)) > 1 and len(set(components(answers))) > 1:
            hetero.loc[idx] = True
    return hetero


def _finish(frame: pd.DataFrame, forced: set[str]) -> pd.DataFrame:
    frame = frame[frame.key.str.len() > 0].copy()
    frame["partition"] = [partition(k, forced) for k in frame.key]
    frame["hetero"] = _mark_hetero(frame)
    return frame


# --------------------------------------------------------------------------------------------
# AIDA
# --------------------------------------------------------------------------------------------

def _shingles(text: str, n: int = 5) -> set[int]:
    tokens = [_norm_token(t) for t in text.split()]
    return {zlib.crc32("\x1f".join(tokens[i:i + n]).encode()) for i in range(max(1, len(tokens) - n + 1))}


def near_duplicate_families(docs: pd.DataFrame, threshold: float = 0.5) -> dict[str, str]:
    """Documents whose 5-gram shingle Jaccard >= threshold share a family (connected components)."""
    sets = [_shingles(t) for t in docs.text]
    vocab: dict[int, int] = {}
    rows, cols = [], []
    for i, s in enumerate(sets):
        for h in s:
            rows.append(i)
            cols.append(vocab.setdefault(h, len(vocab)))
    m = sparse.csr_matrix((np.ones(len(rows), dtype=np.float32), (rows, cols)), shape=(len(sets), len(vocab)))
    inter = (m @ m.T).tocoo()
    sizes = np.asarray(m.sum(axis=1)).ravel()
    parent = list(range(len(sets)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j, v in zip(inter.row, inter.col, inter.data, strict=True):
        if i < j and v / (sizes[i] + sizes[j] - v) >= threshold:
            parent[find(i)] = find(j)
    ids = docs.doc_id.tolist()
    return {ids[i]: f"aida-fam:{ids[find(i)]}" for i in range(len(ids))}


def build_aida(forced: set[str]) -> pd.DataFrame:
    occ = pd.read_parquet(P1 / "data" / "corpus" / "aida" / "occurrences.parquet")
    gold = pd.read_parquet(P1 / "data" / "gold" / "aida" / "gold.parquet")
    docs = pd.read_parquet(P1 / "data" / "corpus" / "aida" / "docs.parquet")
    family = near_duplicate_families(docs)
    text = dict(zip(docs.doc_id, docs.text, strict=True))
    title = dict(zip(docs.doc_id, docs.title, strict=True))
    frame = occ.merge(gold, on="occ_id", validate="one_to_one")
    rows = []
    for r in frame.itertuples():
        doc = text[r.doc_id]
        left, right = doc[: r.start].split(), doc[r.end:].split()
        topic = TOPIC.match(title[r.doc_id] + " ")
        rows.append({
            "unit_id": r.occ_id, "dataset": "aida", "source_id": r.doc_id, "row": -1, "col": -1, "family_id": family[r.doc_id],
            "mention": r.mention, "key": r.cons_key, "role": r.ner_tag, "topic": topic.group(1).strip() if topic else "",
            "answer": answer_of(list(r.gold_qids), bool(r.gold_nil)), "nil": bool(r.gold_nil), "gold_raw": r.gold_raw or "",
            "bench_split": r.benchmark_split,
            "ctx": " ".join(left[-WINDOW:]) + " [[" + r.mention + "]] " + " ".join(right[:WINDOW]),
            "ctx_sig": " ".join(_norm_token(t) for t in left[-SIG_WINDOW:]) + " <E> " + " ".join(_norm_token(t) for t in right[:SIG_WINDOW]),
        })
    out = _finish(pd.DataFrame(rows), forced)
    write_json(DATA / "aida_families.json", {"n_docs": len(docs), "n_families": len(set(family.values())),
                                             "multi_doc_families": sum(1 for f in pd.Series(family).value_counts() if f > 1)})
    return out


# --------------------------------------------------------------------------------------------
# Tough Tables and BioDivTab (Phase 1 imports)
# --------------------------------------------------------------------------------------------

def build_table_dataset(dataset: str, forced: set[str]) -> pd.DataFrame:
    sys.path.insert(0, str(P1 / "src"))
    from adapters import TableAdapter

    adapter = TableAdapter(dataset)
    occ = pd.read_parquet(P1 / "data" / "corpus" / dataset / "occurrences.parquet")
    gold = pd.read_parquet(P1 / "data" / "gold" / dataset / "gold.parquet")
    frame = occ[~occ.is_header.fillna(False).astype(bool)].merge(gold, on="occ_id", validate="one_to_one")
    frame = frame.assign(key=frame.cons_key, answer=[answer_of(list(q), bool(n)) for q, n in zip(frame.gold_qids, frame.gold_nil, strict=True)])
    frame = frame[frame.key.str.len() > 0]
    hetero = _mark_hetero(frame)
    rows = []
    cache: dict[str, list[list[str]]] = {}
    for r, is_het in zip(frame.itertuples(), hetero, strict=True):
        headers, source = adapter.headers(r.doc_id)
        header = headers[r.col] if r.col < len(headers) else ""
        role = "" if source == "anonymized_in_benchmark" or GENERIC_HEADER.match(header or "") else conservative_key(header)
        ctx = ctx_sig = None
        if is_het:
            if r.doc_id not in cache:
                with Path(adapter.tables[r.doc_id]["path"]).open(newline="", encoding="utf-8", errors="replace") as handle:
                    cache[r.doc_id] = list(csv.reader(handle))
            values = cache[r.doc_id][r.row] if r.row < len(cache[r.doc_id]) else []
            cells = [f"{headers[j] if j < len(headers) else f'col{j}'}={_clip(v)}" for j, v in enumerate(values) if j != r.col and str(v).strip()]
            ctx = f"[{header or f'col{r.col}'}]=[[{r.mention}]] | " + " | ".join(cells[:14])
            ctx_sig = "\x1f".join(conservative_key(str(v)) for j, v in enumerate(values) if j != r.col)
        rows.append({
            "unit_id": r.occ_id, "dataset": dataset, "source_id": r.doc_id, "row": int(r.row), "col": int(r.col), "family_id": r.family_id,
            "mention": r.mention, "key": r.key, "role": role, "topic": "", "answer": r.answer, "nil": bool(r.gold_nil),
            "gold_raw": str(r.gold_raw), "bench_split": r.benchmark_split, "ctx": ctx, "ctx_sig": ctx_sig,
        })
    return _finish(pd.DataFrame(rows), forced)


# --------------------------------------------------------------------------------------------
# MammoTab (local DuckDB ingest of the full 2025 release; table sample)
# --------------------------------------------------------------------------------------------

def build_mammotab(forced: set[str]) -> pd.DataFrame:
    import duckdb

    con = duckdb.connect(str(MAMMOTAB_DB), read_only=True)
    con.execute("SET enable_progress_bar=false")
    con.execute(f"CREATE TEMP TABLE s AS SELECT table_id, display_name FROM table_index WHERE hash(table_id) % {MAMMOTAB_SAMPLE_MOD} = 0")
    cells = con.execute("""
        SELECT g.table_id, g.row_index, g.column_index, g.label_state, g.accepted_uris, r.values[g.column_index + 1] AS mention,
               c.display_name AS header, s.display_name AS signature
        FROM cea_ground_truth g JOIN s USING (table_id)
        JOIN rows r ON r.table_id = g.table_id AND r.row_index = g.row_index
        LEFT JOIN columns c ON c.table_id = g.table_id AND c.column_index = g.column_index
        WHERE g.label_state IN ('labeled', 'NIL')""").fetchdf()
    n_tables = con.execute("SELECT count(*) FROM s").fetchone()[0]
    unknown = con.execute("SELECT count(*) FROM cea_ground_truth g JOIN s USING (table_id) WHERE g.label_state = 'UNKNOWN'").fetchone()[0]
    cells = cells[cells.mention.notna()]
    cells["key"] = [conservative_key(str(m)) for m in cells.mention]
    cells["answer"] = [answer_of([q for u in (uris if uris is not None else []) if (q := _qid(u))], state == "NIL")
                       for uris, state in zip(cells.accepted_uris, cells.label_state, strict=True)]
    cells = cells[cells.key.str.len() > 0]
    hetero = _mark_hetero(cells)
    het = cells[hetero.values]
    rows_needed = het[["table_id", "row_index"]].drop_duplicates()
    con.register("need", rows_needed)
    row_values = con.execute("SELECT r.table_id, r.row_index, r.values FROM rows r JOIN need USING (table_id, row_index)").fetchdf()
    headers = con.execute("SELECT c.table_id, list(c.display_name ORDER BY c.column_index) AS headers FROM columns c JOIN (SELECT DISTINCT table_id FROM need) t USING (table_id) GROUP BY 1").fetchdf()
    con.close()
    values = {(t, int(r)): list(v) for t, r, v in zip(row_values.table_id, row_values.row_index, row_values["values"], strict=True)}
    head = {t: list(h) for t, h in zip(headers.table_id, headers.headers, strict=True)}
    out = []
    for r, is_het in zip(cells.itertuples(), hetero, strict=True):
        ctx = ctx_sig = None
        if is_het:
            vals = values.get((r.table_id, int(r.row_index)), [])
            hs = head.get(r.table_id, [])
            cells_txt = [f"{hs[j] if j < len(hs) else f'col{j}'}={_clip(v)}" for j, v in enumerate(vals) if j != r.column_index and v is not None and str(v).strip()]
            ctx = f"[{r.header}]=[[{r.mention}]] | " + " | ".join(cells_txt[:14])
            ctx_sig = "\x1f".join(conservative_key(str(v)) for j, v in enumerate(vals) if j != r.column_index)
        header = r.header or ""
        out.append({
            "unit_id": f"mt:{r.table_id}:{int(r.row_index)}:{int(r.column_index)}", "dataset": "mammotab", "source_id": r.table_id,
            "row": int(r.row_index), "col": int(r.column_index), "family_id": f"mt-table:{r.table_id}", "mention": str(r.mention),
            "key": r.key, "role": "" if GENERIC_HEADER.match(header) else conservative_key(header), "topic": r.signature or "",
            "answer": r.answer, "nil": r.label_state == "NIL", "gold_raw": ",".join(u for u in (r.accepted_uris if r.accepted_uris is not None else [])),
            "bench_split": "mammotab25-full", "ctx": ctx, "ctx_sig": ctx_sig,
        })
    write_json(DATA / "mammotab_sample.json", {"sample_rule": f"hash(table_id) % {MAMMOTAB_SAMPLE_MOD} = 0 (DuckDB hash)", "tables": int(n_tables),
                                               "labeled_or_nil_cells": len(cells), "unknown_cells_excluded": int(unknown)})
    return _finish(pd.DataFrame(out), forced)


def _qid(uri: str) -> str | None:
    match = re.search(r"(Q\d+)$", str(uri).rstrip("/"))
    return match.group(1) if match else None


def main(datasets: list[str]) -> None:
    forced = previously_examined_keys()
    write_json(DATA / "forced_dev_keys.json", sorted(forced))
    builders = {"aida": build_aida, "biodivtab": lambda f: build_table_dataset("biodivtab", f),
                "toughtables": lambda f: build_table_dataset("toughtables", f), "mammotab": build_mammotab}
    summary = {}
    for dataset in datasets:
        frame = builders[dataset](forced)
        frame.to_parquet(DATA / f"units_{dataset}.parquet", index=False)
        summary[dataset] = {"units": len(frame), "sources": int(frame.source_id.nunique()), "families": int(frame.family_id.nunique()),
                            "keys": int(frame.key.nunique()), "hetero_units": int(frame.hetero.sum()),
                            "hetero_keys": int(frame[frame.hetero].key.nunique()),
                            "partition_units": {k: int(v) for k, v in frame.partition.value_counts().items()}}
        print(dataset, json.dumps(summary[dataset]))
    path = DATA / "units_summary.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    write_json(path, old | summary)


if __name__ == "__main__":
    main(sys.argv[1:] or ["aida", "biodivtab", "toughtables", "mammotab"])
