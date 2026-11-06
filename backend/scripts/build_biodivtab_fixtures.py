"""Reference-planner cases from BioDivTab (SemTab 2021, Wikidata targets): stored model links under review.

The table counterpart of build_table_dataset_fixtures.py, through the same source container
(sources.Table) and the same governed planner; no table-specific engine.

- Working annotation: the stored CEA links of one documented model run in the dev database
  (`annotations.model_identifier == MODEL`), on every cell; nothing is re-annotated here.
  Interactive-session links (`codex-interactive-session`) are not used: they are not a
  documented run.
- Rows and headers: the ingested table (data/processed/<table>.parquet) and its columns, checked
  equal to the benchmark CSV's own header row; the cell's coordinates are the source row index and
  column position.
- Authenticity: each table is compared with BioDivTab's collected originals (input_data/*.xlsx,
  read with the standard library). A table whose header and every row equal an original is the
  collected original; one sharing an original's header but not its rows is an augmented variant
  (BioDivTab augments 37 of its 50 tables). Shown as the `table_source` feature and in provenance.
- Evidence: the run's own stored alternatives. No human reference: BioDivTab's CEA ground truth is
  evaluation gold and goes only to app/evaluation/gold/reference_planner/<case>.json.
- Populations: label-blind, as for MAmmoTab: a cell value that the run links in at least two
  columns or tables, ranked by the run's own inconsistency (cells off the value's most frequent
  link). Gold never ranks.

Run (backend venv; reads the dev database read-only):
    backend/.venv/bin/python -I backend/scripts/build_biodivtab_fixtures.py
"""

from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import pyarrow.parquet as pq  # noqa: E402

from app.annotations.grouping import normalize_surface  # noqa: E402
from app.real_data.entity_labels import STORE as LABEL_STORE  # noqa: E402
from app.reference_planner.schemas import Case  # noqa: E402

DB = BACKEND / "data" / "visrevamp.db"
PROCESSED = BACKEND / "data" / "processed"
SOURCE = BACKEND.parent / "data" / "manifests" / "external" / "BiodivTab"
OUT = BACKEND / "app" / "reference_planner" / "fixtures"
GOLD = BACKEND / "app" / "evaluation" / "gold" / "reference_planner"
DATASET, DATASET_ROW = "biodivtab", "ds_94fe5563a46c55"
# The planner manifest's id: distinct from the legacy table workspace's "biodivtab" key, so that
# ?dataset=biodivtab-r3 opens the governed planner and ?dataset=biodivtab the legacy workspace.
MANIFEST = "biodivtab-r3"
MODEL = "gpt-5.6-terra"
WORKING = "gpt-5.6-terra"
NEIGHBOURS = 2
WIKIDATA = re.compile(r"^https?://www\.wikidata\.org/entity/(Q\d+)$")
XLSX = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
NAMES = json.loads(LABEL_STORE.read_text()) if LABEL_STORE.is_file() else {}


def label(uri: str | None, title: str | None) -> dict:
    found = WIKIDATA.match(uri or "")
    if not found:
        return {"kind": "nil"}
    clean = (title or "").strip() or (NAMES.get(found[1]) or {}).get("label") or found[1]
    item = {"kind": "entity", "id": found[1], "title": clean[:200]}
    description = (NAMES.get(found[1]) or {}).get("description")
    return item | ({"description": description} if description else {})


def key(item: dict) -> str:
    return f"entity:{item['id']}" if item["kind"] == "entity" else item["kind"]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize_surface(text)).strip("-")[:40] or "cell"


def read_xlsx(path: Path) -> list[list[str]]:
    """The first worksheet of an .xlsx file as rows of text (standard library only)."""
    archive = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in archive.namelist():
        for item in ElementTree.fromstring(archive.read("xl/sharedStrings.xml")).findall("m:si", XLSX):
            shared.append("".join(t.text or "" for t in item.iter(f"{{{XLSX['m']}}}t")))
    sheet = sorted(n for n in archive.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml", n))[0]
    rows = []
    for row in ElementTree.fromstring(archive.read(sheet)).iter(f"{{{XLSX['m']}}}row"):
        cells: dict[int, str] = {}
        for cell in row.findall("m:c", XLSX):
            column = 0
            for char in re.match(r"[A-Z]+", cell.get("r", "A")).group(0):
                column = column * 26 + ord(char) - 64
            value = cell.find("m:v", XLSX)
            text = (shared[int(value.text)] if cell.get("t") == "s" else value.text) if value is not None else ""
            cells[column - 1] = text or ""
        rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
    return rows


def _norm(value: object) -> str:
    return re.sub(r"\.0$", "", str(value).strip())


def authenticity(benchmark_rows: list[list[str]]) -> tuple[str, str]:
    """('original' | 'augmented' | 'unverified', the collected original it derives from)."""
    best = ("unverified", "")
    for path in sorted(SOURCE.glob("input_data/*/*/*.xlsx")):
        if path.stem.endswith(("_CEA", "_CTA")):
            continue
        original = read_xlsx(path)
        header = [_norm(x).lower() for x in benchmark_rows[0]]
        if not original or [_norm(x).lower() for x in original[0][:len(header)]] != header:
            continue
        same = sum(1 for a, b in zip(benchmark_rows[1:], original[1:], strict=False) if [_norm(x) for x in a] == [_norm(x) for x in b[:len(a)]])
        if same == len(benchmark_rows) - 1 == len(original) - 1:
            return "original", path.stem
        best = ("augmented", path.stem)
    return best


def main() -> None:
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = db.execute("""
        SELECT a.id, a.row_id, a.label_uri, a.label_text, a.model_score, a.alternatives, a.cell_id,
               c.position, c.source_name, t.id, t.source_table_identifier
        FROM annotations a JOIN semantic_columns c ON a.column_id = c.id JOIN semantic_tables t ON a.table_id = t.id
        WHERE t.dataset_id = ? AND a.task_type = 'CEA' AND a.model_identifier = ?""", [DATASET_ROW, MODEL]).fetchall()
    tables: dict[str, dict] = {}
    cells = []
    for ann_id, row_id, uri, text, score, alternatives, cell_id, position, column, table_row, source_id in rows:
        if table_row not in tables:
            frame = pq.read_table(PROCESSED / f"{table_row}.parquet").to_pylist()
            headers = [name for (name,) in db.execute("SELECT source_name FROM semantic_columns WHERE table_id = ? ORDER BY position", [table_row])]
            benchmark = SOURCE / "biodivtab_benchmark" / "tables" / f"{source_id.split('/')[-1]}.csv"
            with benchmark.open(encoding="utf-8") as handle:
                benchmark_rows = list(csv.reader(handle))
            if [h.strip() for h in benchmark_rows[0]] != headers:
                raise SystemExit(f"{source_id}: ingested headers differ from the benchmark CSV")
            kind, original = authenticity(benchmark_rows)
            tables[table_row] = {"rows": frame, "headers": headers, "name": source_id.split("/")[-1], "kind": kind, "original": original,
                                 "index": {r["__row_id"]: i for i, r in enumerate(frame)}}
        table = tables[table_row]
        at = table["index"][row_id]
        surface = str(table["rows"][at][column] or "")
        cells.append({"ann": ann_id, "cell_id": cell_id, "table": table_row, "at": at, "column": position, "header": column, "surface": surface,
                      "link": label(uri, text), "score": score, "alternatives": json.loads(alternatives or "[]")})

    groups: dict[str, list[dict]] = defaultdict(list)
    for cell in cells:
        groups[normalize_surface(cell["surface"])].append(cell)
    eligible = []
    for value, members in groups.items():
        spread = len({(m["table"], m["column"]) for m in members})
        links = Counter(key(m["link"]) for m in members)
        off = len(members) - links.most_common(1)[0][1]
        if spread >= 2 and off > 0:
            eligible.append((off * math.log2(1 + spread), value, members))
    eligible.sort(key=lambda item: (-item[0], item[1]))

    OUT.mkdir(exist_ok=True)
    GOLD.mkdir(parents=True, exist_ok=True)
    case_ids = []
    for score, value, members in eligible:
        occurrences = []
        for m in sorted(members, key=lambda m: (tables[m["table"]]["name"], m["at"], m["column"])):
            table = tables[m["table"]]
            source_rows = table["rows"]
            row_index = int(source_rows[m["at"]]["__source_row_index"])
            window = list(range(max(0, m["at"] - NEIGHBOURS), min(len(source_rows), m["at"] + NEIGHBOURS + 1)))
            values = [[str(source_rows[i][h] or "") for h in table["headers"]] for i in window]
            provenance_kind = {"original": f"collected original ({table['original']})",
                               "augmented": f"augmented variant of {table['original']} (BioDivTab data augmentation)",
                               "unverified": "not matched to a collected original"}[table["kind"]]
            candidates = [{"label": m["link"], "score": m["score"]}] + [
                {"label": label(a.get("uri") or a.get("entity_id"), a.get("label")), "score": a.get("score")}
                for a in m["alternatives"] if isinstance(a, dict) and WIKIDATA.match(str(a.get("uri") or a.get("entity_id") or ""))]
            occurrences.append({
                "id": f"{DATASET}:{table['name']}:{row_index}:{m['column']}",
                "document_id": table["name"],
                "document_title": f"BioDivTab table {table['name'][:8]} · {provenance_kind}",
                "surface": m["surface"],
                "context": {},
                "features": {"column_header": m["header"], "layout": " · ".join(table["headers"]), "table_source": table["kind"]},
                "references": {},
                "predictions": [{"source": WORKING, "label": m["link"], "score": m["score"], "margin": None, "candidates": candidates[:8],
                                 "provenance": {"model": MODEL, "annotation_id": m["ann"], "kg": "Wikidata"}}],
                "cell": {"table_id": table["name"], "row_index": row_index, "column_index": m["column"], "headers": table["headers"],
                         "caption": "", "rows": values, "target_row_offset": window.index(m["at"]),
                         "provenance": {"headers": "BioDivTab benchmark CSV header row (verified equal to the ingested columns)",
                                        "header_check": "verified source headers", "table_source": provenance_kind}},
            })
        surface = Counter(o["surface"] for o in occurrences).most_common(1)[0][0]
        distinct = len({key(o["predictions"][0]["label"]) for o in occurrences})
        columns = sorted({o["features"]["column_header"] for o in occurrences})
        case = {
            "id": f"{DATASET}-{slug(value)}",
            "title": f"“{surface}”",
            "description": f"{MODEL}'s links for “{surface}” in the {', '.join(columns)} columns of {len({o['document_id'] for o in occurrences})} BioDivTab tables: {distinct} distinct links.",
            "medium": "table",
            "working_reference": WORKING,
            "references": {},
            "occurrences": occurrences,
            "reference_usage": [],
            "provenance": {
                "generator": "backend/scripts/build_biodivtab_fixtures.py",
                "dataset_source": "BioDivTab (SemTab 2021 Round 3, Wikidata targets): benchmark tables as ingested, headers from the benchmark CSVs",
                "working_annotation": f"stored CEA links of the {MODEL} annotation run (dev database), Wikidata",
                "evidence": "the run's stored alternatives (no KG candidate cache exists for these values)",
                "tables": {t["name"]: t["kind"] + (f" ({t['original']})" if t["original"] else "") for t in tables.values()
                           if any(o["document_id"] == t["name"] for o in occurrences)},
                "selection": "label-blind: a value the run links in >= 2 columns or tables, ranked by cells off its most frequent link",
                "evaluation_gold": "withheld from the review case (app/evaluation/gold/reference_planner)",
                "license_note": "BioDivTab (CC BY 4.0); source data from biodiversity portals",
            },
        }
        Case.model_validate(case)
        (OUT / f"{case['id']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        gold = {"case_id": case["id"], "sources": {"biodivtab-cea": "BioDivTab CEA ground truth"}, "occurrences": {}}
        for o, m in zip(occurrences, sorted(members, key=lambda m: (tables[m["table"]]["name"], m["at"], m["column"])), strict=True):
            found = db.execute("SELECT accepted_uris FROM benchmark_references WHERE cell_id = ? AND task_type = 'CEA'", [m["cell_id"]]).fetchone()
            if found:
                uris = json.loads(found[0])
                gold["occurrences"][o["id"]] = {"references": {"biodivtab-cea": label(uris[0] if uris else None, None)}, "accepted_uris": uris}
        (GOLD / f"{case['id']}.json").write_text(json.dumps(gold, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        case_ids.append(case["id"])
        print(case["id"], {"cells": len(occurrences), "links": distinct, "gold_cells": len(gold["occurrences"]), "priority": round(score, 2)})
    manifest = {
        "id": MANIFEST, "name": "BioDivTab", "modality": "table", "task": "cell entity annotation (CEA) in biodiversity tables",
        "split": "semtab-2021-round-3", "status": "prototype",
        "status_note": f"Stored {MODEL} links on BioDivTab tables (a collected original and its augmented variant are marked); verified headers.",
        "annotation_versions": [{"source": WORKING, "kind": "prediction", "label": MODEL,
                                 "description": f"Stored CEA links of the {MODEL} annotation run: the annotation under repair"}],
        "annotator_panel": None,
        "evaluation_withheld": ["BioDivTab CEA ground truth"],
        "workspace_dataset_id": "reference-planner-biodivtab",
        "document_source": "BioDivTab benchmark table: ingested rows and the benchmark CSV's own headers",
        "license_note": "BioDivTab (CC BY 4.0).",
        "cases": sorted(case_ids),
    }
    (OUT / "datasets" / f"{MANIFEST}.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({"cells": len(cells), "values": len(groups), "cases": len(case_ids), "tables": {t["name"][:8]: t["kind"] for t in tables.values()}})


if __name__ == "__main__":
    main()
