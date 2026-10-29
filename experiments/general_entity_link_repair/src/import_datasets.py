"""Import Tough Tables (WD v3), BioDivTab (2021 WD) and AIDA CoNLL-YAGO (Wikidata mapping) into a
shared occurrence representation.

Outputs (originals are only read):
  data/corpus/<ds>/occurrences.parquet  label-free: id, mention, coordinates/offsets, family, split
  data/corpus/<ds>/tables.json          tables: per-table header, recovered source header/title, family
  data/corpus/aida/docs.parquet         text documents
  data/gold/<ds>/gold.parquet           evaluation-only: occ_id, gold_qids, gold_nil, gold_raw

Families group records that share a source (augmented/noisy copies of one table, or one news
article) and are computed label-blind from cell values. Dev/held-out splits are assigned per family.

Usage: python -I src/import_datasets.py [toughtables|biodivtab|aida ...]
"""

from __future__ import annotations

import csv
import hashlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORPUS, EXTERNAL, GOLD, RAW, conservative_key, exact_key, qid, write_json  # noqa: E402

csv.field_size_limit(10**8)
NUMERIC = re.compile(r"^[\s\d.,:%/+\-–()$€£]*$")
DEV_FRACTION = 0.25


def _dev_or_heldout(family: str) -> str:
    bucket = int(hashlib.sha256(f"split-v1|{family}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "dev" if bucket < DEV_FRACTION else "heldout"


def _read_table(path: Path) -> list[list[str]]:
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        return list(csv.reader(handle))


def _value_set(rows: list[list[str]], limit: int = 5000) -> set[str]:
    out: set[str] = set()
    for row in rows[1:limit]:
        for cell in row:
            key = conservative_key(cell)
            if key and not NUMERIC.match(key) and len(key) > 2:
                out.add(key)
    return out


def _cluster(values: dict[str, set[str]], threshold: float) -> dict[str, str]:
    """Connected components of tables whose distinct-value Jaccard (or containment) >= threshold."""
    ids = sorted(values)
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    index: dict[str, list[str]] = defaultdict(list)
    for table_id in ids:
        for value in values[table_id]:
            index[value].append(table_id)
    shared: Counter[tuple[str, str]] = Counter()
    for tables in index.values():
        if len(tables) > 60:  # ubiquitous values (country names) carry no family signal
            continue
        for i, a in enumerate(tables):
            for b in tables[i + 1:]:
                shared[(a, b)] += 1
    for (a, b), n in shared.items():
        small = min(len(values[a]), len(values[b])) or 1
        union = len(values[a] | values[b]) or 1
        if n / union >= threshold or n / small >= 0.8:
            parent[find(a)] = find(b)
    return {i: find(i) for i in ids}


# --------------------------------------------------------------------------------------------
# Tough Tables
# --------------------------------------------------------------------------------------------

TT = EXTERNAL / "ToughTables-WD_v3" / "DataSets" / "ToughTablesR2-WD"
TT_SOURCE = RAW / "tt_source"


def _source_title(path: Path) -> str:
    """A readable table title from the source file name, without benchmark category folders."""
    stem = path.stem
    stem = re.sub(r"^(BUS|GEO|MUS|POL|SPO)_", "", stem)
    stem = re.sub(r"^[\d_.\-a-z]*?___", "", stem) if "___" in stem else stem
    source = "Wikipedia" if stem.startswith("wiki_") or path.parent.name == "wiki" else ("Web table (T2D)" if path.parent.name == "t2d" else "source table")
    stem = stem.removeprefix("wiki_")
    return f"{stem.replace('_', ' ')} ({source})"


def _tt_sources() -> list[dict[str, Any]]:
    """Source CSVs with real headers. URI columns hold the original annotations: dropped here, before
    anything else touches them; only header names of non-URI columns and the file title survive."""
    out = []
    for path in sorted(TT_SOURCE.glob("control/wiki/*.csv")) + sorted(TT_SOURCE.glob("tough/*/*.csv")):
        rows = _read_table(path)
        if not rows:
            continue
        keep = [i for i, name in enumerate(rows[0]) if not name.endswith("__URI")]
        columns = [{conservative_key(r[i]) for r in rows[1:5000] if i < len(r) and conservative_key(r[i])} for i in keep]
        out.append({"path": str(path.relative_to(TT_SOURCE)), "title": _source_title(path), "headers": [rows[0][i] for i in keep], "columns": columns,
                    "union": set().union(*columns) if columns else set()})
    return out


def _match_source(rows: list[list[str]], sources: list[dict[str, Any]]) -> dict[str, Any] | None:
    width = len(rows[0])
    cols = [{conservative_key(r[j]) for r in rows[1:3000] if j < len(r) and conservative_key(r[j])} for j in range(width)]
    probe = sorted({v for c in cols for v in c if not NUMERIC.match(v)})[:400]
    best = None
    for source in sources:
        if not probe or sum(v in source["union"] for v in probe) / len(probe) < 0.15:
            continue
        mapping, scores = [], []
        for values in cols:
            overlaps = [(len(values & s) / len(values), k) for k, s in enumerate(source["columns"])] if values else []
            score, k = max(overlaps) if overlaps else (0.0, None)
            mapping.append(k if score >= 0.3 else None)
            scores.append(score)
        textual = [s for s, v in zip(scores, cols, strict=True) if v and not all(NUMERIC.match(x) for x in list(v)[:50])]
        score = sum(textual) / len(textual) if textual else 0.0
        if best is None or score > best["score"]:
            best = {"score": round(score, 3), "source": source, "mapping": mapping}
    if not best or best["score"] < 0.5:
        return None
    src = best["source"]
    return {"source_file": src["path"], "match_score": best["score"], "title": src["title"],
            "headers": [src["headers"][k] if k is not None else None for k in best["mapping"]]}


def import_toughtables() -> dict[str, Any]:
    sources = _tt_sources()
    tables: dict[str, dict[str, Any]] = {}
    values: dict[str, set[str]] = {}
    for split in ("Valid", "Test"):
        for path in sorted((TT / split / "tables").glob("*.csv")):
            rows = _read_table(path)
            table_id = path.stem
            match = _match_source(rows, sources)
            tables[table_id] = {"table_id": table_id, "benchmark_split": split.lower(), "path": str(path), "n_rows": len(rows) - 1,
                                "benchmark_header": rows[0], "source_match": match}
            values[table_id] = _value_set(rows)
    family = _cluster(values, threshold=0.3)
    occ, gold = [], []
    for split in ("Valid", "Test"):
        cache: dict[str, list[list[str]]] = {}
        with (TT / split / "gt" / "cea_gt.csv").open(newline="") as handle:
            for table_id, row, col, entities in csv.reader(handle):
                if table_id not in cache:
                    cache[table_id] = _read_table(TT / split / "tables" / f"{table_id}.csv")
                rows = cache[table_id]
                r, c = int(row), int(col)  # raw CSV row index; row 0 is the (anonymized) header
                mention = rows[r][c] if r < len(rows) and c < len(rows[r]) else ""
                occ_id = f"tt:{table_id}:{r}:{c}"
                occ.append({"occ_id": occ_id, "dataset": "toughtables", "doc_id": table_id, "row": r, "col": c, "is_header": False,
                            "mention": mention, "exact_key": exact_key(mention), "cons_key": conservative_key(mention),
                            "benchmark_split": split.lower(), "family_id": f"tt-fam:{family[table_id]}"})
                tokens = entities.split()
                qids = sorted({q for t in tokens if (q := qid(t))})
                gold.append({"occ_id": occ_id, "gold_qids": qids, "gold_nil": any(t.lower() == "nil" for t in tokens) or not qids, "gold_raw": entities})
    for t in tables.values():
        t["family_id"] = f"tt-fam:{family[t['table_id']]}"
    return _finish("toughtables", occ, gold, tables)


# --------------------------------------------------------------------------------------------
# BioDivTab
# --------------------------------------------------------------------------------------------

BD = EXTERNAL / "BiodivTab" / "biodivtab_benchmark"


def import_biodivtab() -> dict[str, Any]:
    tables: dict[str, dict[str, Any]] = {}
    values: dict[str, set[str]] = {}
    contents: dict[str, list[list[str]]] = {}
    for path in sorted((BD / "tables").glob("*.csv")):
        rows = _read_table(path)
        contents[path.stem] = rows
        values[path.stem] = _value_set(rows) | {conservative_key(h) for h in rows[0]}
        tables[path.stem] = {"table_id": path.stem, "benchmark_split": "benchmark", "path": str(path), "n_rows": len(rows) - 1,
                             "benchmark_header": rows[0], "source_match": None}
    family = _cluster(values, threshold=0.3)
    # Verified coordinate convention (see dataset_repairability_audit.md): targets are
    # (table, raw_row, col) and GT is (table, col, raw_row); raw row 0 is the header row.
    gt: dict[tuple[str, int, int], str] = {}
    with (BD / "gt" / "CEA_biodivtab_2021_gt.csv").open(newline="") as handle:
        for table_id, col, row, entities in csv.reader(handle):
            gt[(table_id, int(row), int(col))] = entities
    occ, gold, missing = [], [], 0
    with (BD / "targets" / "BioDiv_CEA_WD_Round3_Targets.csv").open(newline="") as handle:
        for table_id, row, col in csv.reader(handle):
            r, c = int(row), int(col)
            rows = contents[table_id]
            mention = rows[r][c] if r < len(rows) and c < len(rows[r]) else ""
            occ_id = f"bd:{table_id}:{r}:{c}"
            occ.append({"occ_id": occ_id, "dataset": "biodivtab", "doc_id": table_id, "row": r, "col": c, "is_header": r == 0,
                        "mention": mention, "exact_key": exact_key(mention), "cons_key": conservative_key(mention),
                        "benchmark_split": "benchmark", "family_id": f"bd-fam:{family[table_id]}"})
            raw = gt.get((table_id, r, c))
            if raw is None:
                missing += 1
                raw = ""
            tokens = [t.strip() for t in raw.split(",") if t.strip()]
            qids = sorted({q for t in tokens if (q := qid(t))})
            gold.append({"occ_id": occ_id, "gold_qids": qids, "gold_nil": any(t.upper() == "NIL" for t in tokens), "gold_raw": raw})
    for t in tables.values():
        t["family_id"] = f"bd-fam:{family[t['table_id']]}"
    summary = _finish("biodivtab", occ, gold, tables)
    summary["targets_without_gt"] = missing
    summary["gt_rows_total"] = len(gt)
    return summary


# --------------------------------------------------------------------------------------------
# AIDA CoNLL-YAGO (Wikidata mapping of cyanic-selkie, HF revision 577cd1ae)
# --------------------------------------------------------------------------------------------

AIDA = RAW / "aida_wikidata_hf"
SENTENCE_END = re.compile(r"(?<= [.?!]) ")


def import_aida() -> dict[str, Any]:
    occ, gold, docs = [], [], []
    hashes: dict[str, list[int]] = defaultdict(list)
    for split in ("train", "validation", "test"):
        frame = duckdb.sql(f"select document_id, text, entities.list as ents from read_parquet('{AIDA / f'{split}.parquet'}')").fetchall()
        for document_id, text, ents in frame:
            data = text.encode("utf-8")
            title = SENTENCE_END.split(text, maxsplit=1)[0][:200]
            doc_id = f"aida-doc:{document_id}"
            docs.append({"doc_id": doc_id, "aida_split": split, "title": title, "text": text, "n_chars": len(text)})
            hashes[hashlib.sha256(" ".join(text.split()[2:]).encode()).hexdigest()].append(document_id)
            for i, e in enumerate(ents):
                start_char = len(data[: e["start"]].decode("utf-8", errors="replace"))
                mention = data[e["start"]: e["end"]].decode("utf-8", errors="replace")
                occ_id = f"aida:{document_id}:{i}"
                occ.append({"occ_id": occ_id, "dataset": "aida", "doc_id": doc_id, "start": start_char, "end": start_char + len(mention),
                            "ner_tag": e["tag"], "mention": mention, "exact_key": exact_key(mention), "cons_key": conservative_key(mention),
                            "benchmark_split": split, "family_id": doc_id})
                gold.append({"occ_id": occ_id, "gold_qids": [f"Q{e['qid']}"] if e["qid"] else [], "gold_nil": e["qid"] is None,
                             "gold_raw": e["title"] or "", "gold_pageid": e["pageid"]})
    CORPUS.joinpath("aida").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(docs).to_parquet(CORPUS / "aida" / "docs.parquet", index=False)
    summary = _finish("aida", occ, gold, None, split_by_benchmark={"train": "train", "validation": "dev", "test": "heldout"})
    summary["duplicate_text_groups"] = [v for v in hashes.values() if len(v) > 1]
    return summary


# --------------------------------------------------------------------------------------------

def _finish(dataset: str, occ: list[dict[str, Any]], gold: list[dict[str, Any]], tables: dict[str, Any] | None,
            split_by_benchmark: dict[str, str] | None = None) -> dict[str, Any]:
    for row in occ:
        row["split"] = split_by_benchmark[row["benchmark_split"]] if split_by_benchmark else _dev_or_heldout(row["family_id"])
    (CORPUS / dataset).mkdir(parents=True, exist_ok=True)
    (GOLD / dataset).mkdir(parents=True, exist_ok=True)
    pd.DataFrame(occ).to_parquet(CORPUS / dataset / "occurrences.parquet", index=False)
    pd.DataFrame(gold).to_parquet(GOLD / dataset / "gold.parquet", index=False)
    summary: dict[str, Any] = {"dataset": dataset, "occurrences": len(occ), "documents": len({o["doc_id"] for o in occ}),
                               "families": len({o["family_id"] for o in occ}), "splits": dict(Counter(o["split"] for o in occ))}
    if tables is not None:
        for t in tables.values():
            t["split"] = _dev_or_heldout(t["family_id"])
        write_json(CORPUS / dataset / "tables.json", tables)
        summary["tables"] = len(tables)
        summary["tables_with_recovered_source_header"] = sum(1 for t in tables.values() if t.get("source_match"))
        summary["family_sizes"] = sorted(Counter(t["family_id"] for t in tables.values()).values(), reverse=True)
        cross = defaultdict(set)
        for t in tables.values():
            cross[t["family_id"]].add(t["benchmark_split"])
        summary["families_spanning_benchmark_splits"] = sum(1 for s in cross.values() if len(s) > 1)
    write_json(CORPUS / dataset / "import_summary.json", summary)
    return summary


if __name__ == "__main__":
    wanted = sys.argv[1:] or ["biodivtab", "aida", "toughtables"]
    for name in wanted:
        result = {"toughtables": import_toughtables, "biodivtab": import_biodivtab, "aida": import_aida}[name]()
        print({k: v for k, v in result.items() if k != "duplicate_text_groups"}, "duplicate_text_groups:", len(result.get("duplicate_text_groups", [])))
