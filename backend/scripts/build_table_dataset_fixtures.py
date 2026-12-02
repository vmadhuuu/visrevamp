"""Reference-planner cases from real tables: MAmmoTab (SemTab 2025 round 1) cells under review.

The table counterpart of build_text_dataset_fixtures.py. Every occurrence is one table cell with
its real table around it (sources.Table): the rows, the source's own headers where they are
verified against the original MAmmoTab table (real_data/source_headers.py; an unverified header is
left empty, never shown as "colN"), the caption, and the cell's coordinates.

- Working annotation (the existing link under review): the published GRASP submission's link
  (AD Freiburg, SemTab 2025), on every cell.
- Evidence: Wikidata candidates from the label-blind KG candidate cache (keyed by the cell text).
  No human reference: MAmmoTab's CEA ground truth is evaluation gold and goes only to
  app/evaluation/gold/reference_planner/<case>.json (app/evaluation/reference_gold.py).
- Only cells whose column header the original table verifies are kept. Population selection is
  label-blind: name-like cell values (capitalised, not an all-caps code) recurring in at least
  MIN_TABLES tables, that GRASP
  mostly links, ranked by GRASP's own inconsistency (cells off the value's most frequent link + NIL
  among links) x log2(1 + tables); a value whose tables mostly overlap a chosen case's is skipped,
  and at most MAX_CELLS cells are kept, round-robin over its tables. Gold never ranks.

Run (backend venv; reads the dev database's candidate cache read-only):
    backend/.venv/bin/python -I backend/scripts/build_table_dataset_fixtures.py [--limit N]
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import duckdb  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from app.annotations.grouping import normalize_surface  # noqa: E402
from app.real_data.entity_labels import STORE as LABEL_STORE  # noqa: E402
from app.real_data.source_headers import verified_mammotab_headers  # noqa: E402
from app.reference_planner.schemas import Case  # noqa: E402

ROOT = BACKEND / "data" / "mammotab25"
BENCH = ROOT / "benchmark" / "semtab-2025-round-1"
PREDICTIONS = ROOT / "external_baselines" / "adfr_grasp_published" / "predictions.parquet"
CACHE_DB = BACKEND / "data" / "visrevamp.db"
OUT = BACKEND / "app" / "reference_planner" / "fixtures"
GOLD = BACKEND / "app" / "evaluation" / "gold" / "reference_planner"
DATASET = "mammotab"
WORKING = "grasp"
MIN_TABLES, MIN_CELLS, MAX_CELLS, LIMIT = 3, 6, 60, 3
NEIGHBOURS = 2  # rows above and below the cell's row, as for text
WIKIDATA = re.compile(r"^https?://www\.wikidata\.org/entity/(Q\d+)$")


NAMES = json.loads(LABEL_STORE.read_text()) if LABEL_STORE.is_file() else {}  # offline Wikidata labels (entity_labels.py)


def label(uri: str | None, title: str | None) -> dict:
    """A Wikidata link as a planner label, named from the link itself or the offline label store."""
    found = WIKIDATA.match(uri or "")
    if not found:
        return {"kind": "nil"}
    clean = (title or "").strip()
    if not clean or clean.startswith("Wikidata Q") or clean == found[1]:
        clean = (NAMES.get(found[1]) or {}).get("label") or found[1]
    item = {"kind": "entity", "id": found[1], "title": clean}
    description = (NAMES.get(found[1]) or {}).get("description")
    return item | ({"description": description} if description else {})


def key(item: dict) -> str:
    return f"entity:{item['id']}" if item["kind"] == "entity" else item["kind"]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize_surface(text)).strip("-")[:40] or "cell"


def label_blind_priority(links: list[dict], tables: int) -> float:
    counts = Counter(map(key, links))
    off_majority = len(links) - counts.most_common(1)[0][1]
    nil_among_links = min(counts.get("nil", 0), len(links) - counts.get("nil", 0))
    return (off_majority + nil_among_links) * math.log2(1 + tables)


def round_robin(members: list[dict]) -> list[dict]:
    """Cells in turn from each table (tables by id, cells in reading order), so a cap keeps every table."""
    by_table: dict[str, list[dict]] = defaultdict(list)
    for m in sorted(members, key=lambda m: (m["table_id"], int(m["row_index"]), int(m["column_index"]))):
        by_table[m["table_id"]].append(m)
    queues = [by_table[t] for t in sorted(by_table)]
    return [q[i] for i in range(max(map(len, queues))) for q in queues if i < len(q)]


def cached_candidates(db: sqlite3.Connection, query: str) -> list[dict]:
    """Wikidata candidates the KG search returned for the cell text (any context), best rank first."""
    found: dict[str, dict] = {}
    for (raw,) in db.execute("SELECT candidates FROM kg_candidate_cache WHERE normalized_query = ? ORDER BY cache_key", [query]):
        for rank, item in enumerate(json.loads(raw)):
            match = WIKIDATA.match(str(item.get("uri") or ""))
            if not match:
                continue
            title = re.sub(r"<[^>]+>", "", str(item.get("label") or ""))
            score = item.get("retrieval_score")
            prior = found.get(match[1])
            if prior is None or (score is not None and (prior["score"] is None or score > prior["score"])):
                found[match[1]] = {"label": label(match[0], title), "score": score, "rank": rank}
    return sorted(found.values(), key=lambda c: (c["rank"], -(c["score"] or 0), c["label"]["id"]))


def load_gold() -> dict[str, dict]:
    return {r["target_id"]: r for r in pq.read_table(BENCH / "ground_truth" / "cea.parquet",
                                                    columns=["target_id", "accepted_uris", "official_label"]).to_pylist()}


def write_case(case_id: str, members: list[dict], headers: dict, candidates: list[dict], links: dict, source, gold_rows: dict,
               selection: str) -> dict:
    """One review case (and its withheld gold) from its cells: real rows, the source's own headers where verified
    (an unverified header stays empty, never "colN"), the caption, and GRASP's link as the working annotation."""
    tables = sorted({m["table_id"] for m in members})
    rows = defaultdict(dict)
    for r in pq.read_table(BENCH / "rows.parquet", columns=["table_id", "row_index", "values"],
                           filters=[("table_id", "in", tables)]).to_pylist():
        rows[r["table_id"]][int(r["row_index"])] = [str(v or "") for v in r["values"]]
    tags = {t: tag for t, tag in source.execute("SELECT table_id, challenge_tags FROM tables WHERE table_id IN "
                                               f"({','.join('?' * len(tables))})", tables).fetchall()}
    occurrences = []
    for m in sorted(members, key=lambda m: (m["table_id"], int(m["row_index"]), int(m["column_index"]))):
        table, row, column = m["table_id"], int(m["row_index"]), int(m["column_index"])
        order = sorted(rows[table])
        at = order.index(row)
        window = order[max(0, at - NEIGHBOURS): at + NEIGHBOURS + 1]
        h = headers[table]
        width = len(rows[table][row])
        shown = list(h["headers"]) if h["verified"] and len(h["headers"]) == width else [""] * width  # missing stays missing
        link = links[m["target_id"]]
        occurrences.append({
            "id": f"{DATASET}:{table}:{row}:{column}",
            "document_id": table,
            "document_title": " · ".join(x for x in shown if x) or h.get("caption") or table,
            "surface": rows[table][row][column],
            "context": {},
            "features": {"column_header": shown[column], "layout": " · ".join(x or "?" for x in shown)},
            "references": {},
            "predictions": [{"source": WORKING, "label": label(link["predicted_entity_uri"], link["predicted_entity_label"]), "score": None,
                             "margin": None, "candidates": [{"label": c["label"], "score": c["score"]} for c in candidates[:8]],
                             "provenance": {"model": str(link["model_identifier"] or ""), "run": "adfr_grasp_published",
                                            "target_id": m["target_id"]}}],
            "cell": {"table_id": table, "row_index": row, "column_index": column, "headers": shown,
                     "caption": h.get("caption", ""), "rows": [rows[table][i] for i in window],
                     "target_row_offset": window.index(row),
                     "provenance": {"headers": h.get("source", "none: the source alignment did not verify this table"), "header_check": h["reason"],
                                    "equal_cell_fraction": h.get("equal_cell_fraction"),
                                    "challenge_tags": list(tags.get(table) or [])}},
        })
    surface = Counter(o["surface"] for o in occurrences).most_common(1)[0][0]
    distinct = len({key(o["predictions"][0]["label"]) for o in occurrences})
    case = {
        "id": case_id,
        "title": f"“{surface}”",
        "description": f"GRASP's links for “{surface}” in {len(tables)} tables under review: {distinct} distinct links.",
        "medium": "table",
        "working_reference": WORKING,
        "references": {},
        "occurrences": occurrences,
        "reference_usage": [],
        "provenance": {
            "generator": "backend/scripts/build_table_dataset_fixtures.py",
            "dataset_source": "MAmmoTab, SemTab 2025 round 1 (benchmark rows; original tables for headers and captions)",
            "working_annotation": "published GRASP submission (AD Freiburg, SemTab 2025), adfr_grasp_published",
            "evidence": "Wikidata candidates from the label-blind KG candidate cache (cell text)",
            "selection": selection,
            "evaluation_gold": "withheld from the review case (app/evaluation/gold/reference_planner)",
            "license_note": "Wikipedia tables via MAmmoTab (CC BY-SA)",
        },
    }
    Case.model_validate(case)
    (OUT / f"{case['id']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    gold = {"case_id": case["id"], "sources": {"mammotab-cea": "MAmmoTab CEA ground truth"}, "occurrences": {}}
    for o in occurrences:
        row = gold_rows.get(o["predictions"][0]["provenance"]["target_id"])
        if row:
            uris = list(row["accepted_uris"] or [])
            gold["occurrences"][o["id"]] = {"references": {"mammotab-cea": label(uris[0] if uris else None, row["official_label"])},
                                            "accepted_uris": uris}
    (GOLD / f"{case['id']}.json").write_text(json.dumps(gold, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return case


def explicit(value: str, tables: list[str], case_id: str, max_cells: int | None, exclude: set[str]) -> None:
    """A predeclared population: every cell whose normalized value is `value` in exactly these tables (minus `exclude`
    target ids), headers verified or not (an unverified header stays empty), at most `max_cells` (round-robin over
    tables) or all of them. Adds the case to the MAmmoTab manifest; never rewrites the other cases."""
    targets = [t for t in pq.read_table(BENCH / "targets.parquet", columns=["target_id", "table_id", "row_index", "column_index", "raw_value",
                                                                          "normalized_value"]).to_pylist()
               if t["normalized_value"] == value and t["table_id"] in set(tables) and t["target_id"] not in exclude]
    links = {r["target_id"]: r for r in pq.read_table(PREDICTIONS, columns=["target_id", "predicted_entity_uri", "predicted_entity_label",
                                                                          "model_identifier"]).to_pylist()}
    missing_links = [t["target_id"] for t in targets if t["target_id"] not in links]
    if missing_links or {t["table_id"] for t in targets} != set(tables):
        raise SystemExit(f"cells without a GRASP link: {missing_links}; tables without the value: {set(tables) - {t['table_id'] for t in targets}}")
    members = round_robin(targets)[:max_cells] if max_cells else targets
    headers = {t: verified_mammotab_headers(t) for t in tables}
    cache = sqlite3.connect(f"file:{CACHE_DB}?mode=ro", uri=True)
    source = duckdb.connect(str(ROOT / "mammotab.duckdb"), read_only=True)
    selection = (f"predeclared: every cell whose normalized value is “{value}” in tables {', '.join(sorted(tables))}"
                 + (f", minus {len(exclude)} excluded target ids" if exclude else "")
                 + (f"; at most {max_cells} cells, round-robin over tables" if max_cells else "; no cell cap")
                 + "; source headers shown only where verified")
    case = write_case(case_id, members, headers, cached_candidates(cache, value), links, source, load_gold(), selection)
    manifest_path = OUT / "datasets" / f"{DATASET}.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["cases"] = sorted(set(manifest["cases"]) | {case_id})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(case_id, {"cells": len(case["occurrences"]), "tables": len(tables),
                    "verified_header_cells": sum(1 for o in case["occurrences"] if o["cell"]["headers"][o["cell"]["column_index"]])})


def main(limit: int) -> None:
    targets = pq.read_table(BENCH / "targets.parquet", columns=["target_id", "table_id", "row_index", "column_index", "raw_value",
                                                              "normalized_value"]).to_pylist()
    links = {r["target_id"]: r for r in pq.read_table(PREDICTIONS, columns=["target_id", "predicted_entity_uri", "predicted_entity_label",
                                                                          "model_identifier"]).to_pylist()}
    headers = {t: verified_mammotab_headers(t) for t in sorted({t["table_id"] for t in targets})}
    groups: dict[str, list[dict]] = defaultdict(list)
    for t in targets:
        value, h = str(t["raw_value"] or ""), headers[t["table_id"]]
        if (t["target_id"] in links and len(value) >= 3 and value[:1].isupper() and not value.isupper()
                and h["verified"] and h["headers"][t["column_index"]]):
            groups[normalize_surface(value)].append(t)

    def ranked_link(t: dict) -> dict:
        r = links[t["target_id"]]
        return label(r["predicted_entity_uri"], r["predicted_entity_label"])

    eligible = []
    for value, members in groups.items():
        tables = {m["table_id"] for m in members}
        if len(tables) >= MIN_TABLES and len(members) >= MIN_CELLS:
            found = [ranked_link(m) for m in members]
            score = label_blind_priority(found, len(tables))
            if score > 0 and sum(item["kind"] == "nil" for item in found) * 2 <= len(found):
                eligible.append((score, value, members))
    eligible.sort(key=lambda x: (-x[0], x[1]))

    cache = sqlite3.connect(f"file:{CACHE_DB}?mode=ro", uri=True)
    source = duckdb.connect(str(ROOT / "mammotab.duckdb"), read_only=True)
    chosen = []
    for score, value, members in eligible:
        tables = {m["table_id"] for m in members}
        if any(len(tables & {m["table_id"] for m in other[2]}) * 2 > len(tables) for other in chosen):
            continue  # mostly the same tables as a chosen case (e.g. one election table's parties)
        members = round_robin(members)
        candidates = cached_candidates(cache, value)
        if len(candidates) < 2:
            continue
        chosen.append((score, value, members[:MAX_CELLS], headers, candidates))
        if len(chosen) == limit:
            break

    gold_rows = load_gold()
    OUT.mkdir(exist_ok=True)
    GOLD.mkdir(parents=True, exist_ok=True)
    case_ids = []
    selection = (f"label-blind: values in >= {MIN_TABLES} tables with verified headers, ranked by (cells off the value's "
                 f"most frequent GRASP link + NIL among links) x log2(1 + tables); top {limit}; at most {MAX_CELLS} cells")
    for score, value, members, headers, candidates in chosen:
        case = write_case(f"{DATASET}-{slug(value)}", members, headers, candidates, links, source, gold_rows, selection)
        case_ids.append(case["id"])
        print(case["id"], {"cells": len(case["occurrences"]), "tables": len({o["document_id"] for o in case["occurrences"]}),
                           "priority": round(score, 2)})
    manifest = {
        "id": DATASET, "name": "MAmmoTab", "modality": "table", "task": "cell entity annotation (CEA) in Wikipedia tables",
        "split": "semtab-2025-round-1", "status": "prototype",
        "status_note": "Recurring cell values across real Wikipedia tables; GRASP's published links under review; verified source headers.",
        "annotation_versions": [{"source": WORKING, "kind": "prediction", "label": "GRASP",
                                 "description": "Published GRASP submission (AD Freiburg, SemTab 2025): the annotation under repair"}],
        "annotator_panel": None,
        "evaluation_withheld": ["MAmmoTab CEA ground truth"],
        "workspace_dataset_id": "reference-planner-mammotab",
        "document_source": "Wikipedia table (MAmmoTab): real rows and verified source headers",
        "license_note": "Wikipedia tables via MAmmoTab (CC BY-SA).",
        "cases": sorted(case_ids),
    }
    (OUT / "datasets" / f"{DATASET}.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({"values": len(groups), "eligible": len(eligible), "cases": len(case_ids)})


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--value" in args:  # a predeclared population: --value V --tables T1,T2 --case-id ID [--max-cells N] [--exclude FILE]
        excluded = set(Path(args[args.index("--exclude") + 1]).read_text().split()) if "--exclude" in args else set()
        explicit(args[args.index("--value") + 1], args[args.index("--tables") + 1].split(","), args[args.index("--case-id") + 1],
                 int(args[args.index("--max-cells") + 1]) if "--max-cells" in args else None, excluded)
    else:
        main(int(args[args.index("--limit") + 1]) if "--limit" in args else LIMIT)
