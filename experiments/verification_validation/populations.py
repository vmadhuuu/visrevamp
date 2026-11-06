"""Held-out, label-blind evaluation populations for text and tables, built in memory.

Nothing here writes fixtures or touches the app: each population is a reviewer-visible planner
Case (no gold inside) plus, kept apart, the evaluation gold per occurrence.

Selection reads only what a reviewer could see (the AI run's links, scores and candidates, and the
source context); gold is attached afterwards, for scoring only. Held out: every population whose
surface is one of the shipped demonstration cases (the curated AIDA/MSNBC/Reddit cases and the
three MAmmoTab cases), on which the verification ranking was designed.

Tables: MAmmoTab cells with verified source headers; GRASP's published links under review;
         Wikidata candidates from the label-blind KG cache. Gold: CEA accepted URIs (a set).
Text:   MSNBC and Reddit EL mentions; ReFinED's links under review with its top-k candidates.
         Gold: the dataset's reference (MSNBC gold; Reddit annotator majority), never in the case.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path[:0] = [str(BACKEND), str(BACKEND / "scripts")]

import build_table_dataset_fixtures as tables
import build_text_dataset_fixtures as texts
import pyarrow.parquet as pq
from app.annotations.grouping import normalize_surface
from app.real_data.source_headers import verified_mammotab_headers
from app.reference_planner.cases import load_datasets
from app.reference_planner.schemas import Case

MAX_MENTIONS = 60
NEIGHBOURS = 2


@dataclass
class Population:
    id: str
    medium: str
    case: Case                      # reviewer-visible: no gold
    gold: dict[str, set[str]]       # occurrence id -> accepted label keys (evaluation only)
    uncertainty: dict[str, float]   # occurrence id -> label-blind AI uncertainty in [0, 1]


def demonstration_surfaces() -> set[str]:
    """Normalised surfaces of every shipped case (held out of evaluation)."""
    from app.reference_planner.cases import load_case
    return {normalize_surface(load_case(c).occurrences[0].surface) for d in load_datasets() for c in d["cases"]}


def _round_robin(members: list[dict], container: str) -> list[dict]:
    by: dict[str, list[dict]] = defaultdict(list)
    for m in sorted(members, key=lambda m: m["id"]):
        by[m[container]].append(m)
    queues = [by[k] for k in sorted(by)]
    return [q[i] for i in range(max(map(len, queues))) for q in queues if i < len(q)]


# ---- tables --------------------------------------------------------------------------------------

def table_populations(limit: int, held_out: set[str]) -> list[Population]:
    targets = pq.read_table(tables.BENCH / "targets.parquet", columns=["target_id", "table_id", "row_index", "column_index", "raw_value"]).to_pylist()
    links = {r["target_id"]: r for r in pq.read_table(tables.PREDICTIONS, columns=["target_id", "predicted_entity_uri", "predicted_entity_label", "model_identifier"]).to_pylist()}
    headers = {t: verified_mammotab_headers(t) for t in sorted({t["table_id"] for t in targets})}
    groups: dict[str, list[dict]] = defaultdict(list)
    for t in targets:
        value, h = str(t["raw_value"] or ""), headers[t["table_id"]]
        if (t["target_id"] in links and len(value) >= 3 and value[:1].isupper() and not value.isupper()
                and h["verified"] and h["headers"][t["column_index"]]):
            groups[normalize_surface(value)].append(t)
    link = lambda t: tables.label(links[t["target_id"]]["predicted_entity_uri"], links[t["target_id"]]["predicted_entity_label"])
    eligible = []
    for value, members in groups.items():
        found = [link(m) for m in members]
        n_tables = len({m["table_id"] for m in members})
        score = tables.label_blind_priority(found, n_tables)
        if (value not in held_out and n_tables >= tables.MIN_TABLES and len(members) >= tables.MIN_CELLS and score > 0
                and sum(f["kind"] == "nil" for f in found) * 2 <= len(found)):
            eligible.append((score, value, members))
    eligible.sort(key=lambda x: (-x[0], x[1]))
    cache = sqlite3.connect(f"file:{tables.CACHE_DB}?mode=ro", uri=True)
    gold_rows = {r["target_id"]: r for r in pq.read_table(tables.BENCH / "ground_truth" / "cea.parquet",
                                                         columns=["target_id", "accepted_uris"]).to_pylist()}
    out, used_tables = [], []
    for _, value, members in eligible:
        member_tables = {m["table_id"] for m in members}
        if any(len(member_tables & other) * 2 > len(member_tables) for other in used_tables):
            continue
        candidates = tables.cached_candidates(cache, value)
        if len(candidates) < 2:
            continue
        members = [{**m, "id": m["target_id"]} for m in members]
        members = _round_robin(members, "table_id")[:MAX_MENTIONS]
        rows: dict[str, dict[int, list[str]]] = defaultdict(dict)
        for r in pq.read_table(tables.BENCH / "rows.parquet", columns=["table_id", "row_index", "values"],
                               filters=[("table_id", "in", sorted(member_tables))]).to_pylist():
            rows[r["table_id"]][int(r["row_index"])] = [str(v or "") for v in r["values"]]
        occurrences, gold, uncertain = [], {}, {}
        majority = Counter(tables.key(link(m)) for m in members).most_common(1)[0][0]
        top = tables.key(candidates[0]["label"])
        for m in members:
            table, row, column = m["table_id"], int(m["row_index"]), int(m["column_index"])
            order = sorted(rows[table])
            at = order.index(row)
            window = order[max(0, at - NEIGHBOURS): at + NEIGHBOURS + 1]
            h = headers[table]
            oid = f"mammotab:{table}:{row}:{column}"
            current = link(m)
            occurrences.append({
                "id": oid, "document_id": table, "document_title": " · ".join(x for x in h["headers"] if x) or table,
                "surface": rows[table][row][column], "context": {}, "references": {},
                "features": {"column_header": h["headers"][column], "layout": " · ".join(x or "?" for x in h["headers"])},
                "predictions": [{"source": "grasp", "label": current,
                                 "candidates": [{"label": c["label"], "score": c["score"]} for c in candidates[:8]]}],
                "cell": {"table_id": table, "row_index": row, "column_index": column, "headers": h["headers"],
                         "caption": h.get("caption", ""), "rows": [rows[table][i] for i in window], "target_row_offset": window.index(row)}})
            accepted = {f"entity:{u.rsplit('/', 1)[-1]}" for u in (gold_rows.get(m["target_id"], {}).get("accepted_uris") or [])}
            if accepted:
                gold[oid] = accepted
            # GRASP publishes no confidence: uncertainty = off the value's majority link, and not the KG's top candidate.
            uncertain[oid] = 0.5 * (tables.key(current) != majority) + 0.5 * (tables.key(current) != top)
        case = Case.model_validate({"id": f"eval-table-{tables.slug(value)}", "title": value, "medium": "table",
                                    "working_reference": "grasp", "references": {}, "occurrences": occurrences})
        out.append(Population(case.id, "table", case, gold, uncertain))
        used_tables.append(member_tables)
        if len(out) == limit:
            break
    return out


# ---- text ----------------------------------------------------------------------------------------

def text_populations(folder: Path, limit: int, held_out: set[str]) -> list[Population]:
    bundle = json.loads((folder / "bundle.json").read_text(encoding="utf-8"))
    predictions = {json.loads(line)["mention_id"]: json.loads(line) for line in (folder / "predictions.jsonl").read_text(encoding="utf-8").splitlines()}
    titles = json.loads((folder / "titles.json").read_text(encoding="utf-8"))
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in texts.occurrences(bundle, predictions, titles):
        groups[normalize_surface(item["surface"])].append(item)
    eligible = []
    for value, members in groups.items():
        surface = Counter(m["surface"] for m in members).most_common(1)[0][0]
        links = Counter(texts.key(m["predictions"][0]["label"]) for m in members)
        if (value in held_out or len(members) < texts.MIN_MENTIONS or not surface[:1].isupper()
                or links.get("nil", 0) * 2 > len(members) or texts.label_blind_priority(members) <= 0):
            continue
        eligible.append((texts.label_blind_priority(members), value, members))
    eligible.sort(key=lambda x: (-x[0], x[1]))
    out = []
    for _, value, members in eligible[:limit]:
        members = _round_robin(members, "document_id")[:MAX_MENTIONS]
        occurrences, gold, uncertain = [], {}, {}
        for item in sorted(members, key=lambda m: m["id"]):
            review, withheld = texts.split_gold(item, visible=set(), panel_visible=False)
            occurrences.append(review)
            labels = list(withheld["references"].values())
            if labels:
                gold[item["id"]] = {texts.key(labels[0]) if labels[0]["kind"] == "entity" else "nil:"}
            link = item["predictions"][0]
            scores = sorted((c["score"] for c in link["candidates"] if c.get("score") is not None), reverse=True)
            margin = scores[0] - scores[1] if len(scores) > 1 else 1.0
            uncertain[item["id"]] = max(0.0, min(1.0, 1 - (link.get("score") or 0) + (0.5 if margin < 0.2 else 0)))
        case = Case.model_validate({"id": f"eval-{bundle['dataset']['id']}-{texts.slug(value)}", "title": value,
                                    "working_reference": "refined", "references": {}, "occurrences": occurrences})
        out.append(Population(case.id, "text", case, gold, uncertain))
    return out


def all_populations(table_limit: int = 24, text_limit: int = 20) -> list[Population]:
    held_out = demonstration_surfaces()
    found = table_populations(table_limit, held_out)
    for folder in ("msnbc", "reddit_el"):
        found += text_populations(BACKEND / "data" / "external" / folder, text_limit, held_out)
    return found


if __name__ == "__main__":
    for p in all_populations():
        print(p.id, p.medium, len(p.case.occurrences), "gold", len(p.gold),
              "AI correct", sum(any(k in p.gold.get(o.id, set()) for k in [p.case.current(o).key()]) for o in p.case.occurrences))
