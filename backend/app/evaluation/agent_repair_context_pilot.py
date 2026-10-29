"""Pilot: can a strong tool-using LLM agent repair existing GRASP annotations, and does verified
source context (original headers, captions) help?

Stages (each resumable; outputs under data/mammotab25/analysis/<version>/):
  sample    choose the main (random tables) and diagnostic samples; save coordinates and rules
  payloads  build agent inputs from an explicit allowlist (no reference labels), prefetching the
            current annotation's Wikidata record and an initial search for the mention
  dry-run   payloads + token/cost estimate, no paid model calls
  run       call the agent (Condition 1 benchmark context; Condition 2 + verified source context)
            under a hard spending cap; cached and resumable
  score     join reference labels only now, after outputs exist; write per-target results
  report    comparison tables for the main and diagnostic samples

Reference labels are read in two places only: diagnostic sampling (which coordinates to pick) and
scoring. Neither the labels nor anything derived from them enters an agent payload.

Usage: .venv/bin/python -m app.evaluation.agent_repair_context_pilot {sample,payloads,dry-run,run,score,report}
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import httpx

from app.core.config import get_settings

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "agent_repair_context_config.json").read_text())
BACKEND = HERE.parents[1]
DATA = BACKEND / "data" / "mammotab25"
BENCH = DATA / "benchmark" / "semtab-2025-round-1"
FULL_DB = DATA / "mammotab.duckdb"
PREDICTIONS = DATA / "external_baselines" / "adfr_grasp_published" / "predictions.parquet"
OUT = DATA / "analysis" / CONFIG["version"]
CACHE = OUT / "wikidata_cache"
QID = re.compile(r"(Q\d+)$")
GENERIC_HEADER = re.compile(r"^\s*col(umn)?\s*\d+\s*$", re.IGNORECASE)
CONDITIONS = ("c1_benchmark", "c2_source_context")


def qid(value: str | None) -> str | None:
    if not value or str(value).strip().upper() == "NIL":
        return None
    match = QID.search(str(value).strip())
    return match.group(1) if match else None


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def _append(path: Path, row: dict[str, Any], lock: threading.Lock | None = None) -> None:
    text = json.dumps(row, ensure_ascii=False) + "\n"
    if lock:
        with lock, path.open("a") as handle:
            handle.write(text)
    else:
        with path.open("a") as handle:
            handle.write(text)


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------------------------
# Sampling
# --------------------------------------------------------------------------------------------

def _benchmark_targets() -> list[dict[str, Any]]:
    connection = duckdb.connect()
    rows = connection.execute(
        f"""
        SELECT t.target_id, t.table_id, t.row_index, t.column_index, r.values[t.column_index + 1] AS mention,
               p.predicted_entity_uri, p.predicted_entity_label
        FROM read_parquet('{BENCH / 'targets.parquet'}') t
        JOIN read_parquet('{BENCH / 'rows.parquet'}') r USING (table_id, row_index)
        JOIN read_parquet('{PREDICTIONS}') p USING (target_id)
        ORDER BY t.target_id
        """
    ).fetchall()
    keys = ["target_id", "table_id", "row_index", "column_index", "mention", "grasp_uri", "grasp_label"]
    return [dict(zip(keys, row, strict=True)) for row in rows]


def sample() -> dict[str, Any]:
    """Main: random tables, up to N random targets each (no reference labels). Diagnostic: label-aware."""
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(CONFIG["seed"])
    targets = _benchmark_targets()
    by_table: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for target in targets:
        by_table[target["table_id"]].append(target)
    tables = sorted(by_table)
    rng.shuffle(tables)
    main: list[dict[str, Any]] = []
    spec = CONFIG["main_sample"]
    for table_id in tables:
        if len(main) >= spec["target_count"]:
            break
        pool = sorted(by_table[table_id], key=lambda item: item["target_id"])
        picked = rng.sample(pool, min(spec["max_targets_per_table"], len(pool), spec["target_count"] - len(main)))
        main.extend({**item, "sample": "main", "stratum": "random"} for item in picked)

    # Diagnostic sample: reference labels choose which coordinates to include (never sent to the agent).
    gold = _gold()
    main_tables = {item["table_id"] for item in main}
    rest = [item for item in targets if item["table_id"] not in main_tables]
    def grasp_ok(item: dict[str, Any]) -> bool:
        return _correct(item["grasp_uri"], gold[item["target_id"]])
    strata = {
        "gold_nil_grasp_linked": [i for i in rest if gold[i["target_id"]]["nil"] and qid(i["grasp_uri"])],
        "grasp_nil_gold_linked": [i for i in rest if not gold[i["target_id"]]["nil"] and not qid(i["grasp_uri"])],
        "grasp_wrong_entity": [i for i in rest if not gold[i["target_id"]]["nil"] and qid(i["grasp_uri"]) and not grasp_ok(i)],
    }
    mention_links: dict[str, set[str]] = defaultdict(set)
    mention_count: Counter[str] = Counter()
    for item in targets:
        key = (item["mention"] or "").strip().lower()
        mention_count[key] += 1
        if qid(item["grasp_uri"]):
            mention_links[key].add(qid(item["grasp_uri"]))
    conflicted = {key for key, links in mention_links.items() if len(links) >= 2 and mention_count[key] >= 5 and len(key) >= 3}
    strata["repeated_mention_conflict"] = [i for i in rest if (i["mention"] or "").strip().lower() in conflicted]
    diagnostic: list[dict[str, Any]] = []
    used: set[str] = set()
    for name, count in CONFIG["diagnostic_sample"].items():
        pool = sorted((i for i in strata[name] if i["target_id"] not in used), key=lambda item: item["target_id"])
        for item in rng.sample(pool, min(count, len(pool))):
            used.add(item["target_id"])
            diagnostic.append({**item, "sample": "diagnostic", "stratum": name})
    rows = main + diagnostic
    with (OUT / "sample.jsonl").open("w") as handle:
        for row in rows:
            handle.write(json.dumps({k: row[k] for k in ("sample", "stratum", "target_id", "table_id", "row_index", "column_index")}) + "\n")
    summary = {
        "seed": CONFIG["seed"],
        "rules": {
            "main": f"tables shuffled with the seed; from each, up to {spec['max_targets_per_table']} targets drawn at random until {spec['target_count']} targets; no reference labels used",
            "diagnostic": "tables outside the main sample; strata defined with reference labels (gold NIL but GRASP linked; GRASP NIL but gold linked; GRASP linked to a wrong entity) or by GRASP alone (mention with >=5 occurrences and >=2 distinct GRASP links); strata names are never shown to the agent",
            "diagnostic_strata_sizes_available": {name: len(pool) for name, pool in strata.items()},
        },
        "main": {"targets": len(main), "tables": len({i["table_id"] for i in main}), "distinct_mentions": len({(i["mention"] or "").strip().lower() for i in main})},
        "diagnostic": {"targets": len(diagnostic), "tables": len({i["table_id"] for i in diagnostic}), "distinct_mentions": len({(i["mention"] or "").strip().lower() for i in diagnostic}), "by_stratum": Counter(i["stratum"] for i in diagnostic)},
    }
    (OUT / "sample_summary.json").write_text(json.dumps(summary, indent=1, default=dict))
    return summary


# --------------------------------------------------------------------------------------------
# Context: benchmark table values (Condition 1) and verified source metadata (Condition 2)
# --------------------------------------------------------------------------------------------

def _clip(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    limit = CONFIG["context"]["max_cell_chars"]
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _table_rows(table_ids: set[str]) -> dict[str, dict[int, list[str]]]:
    connection = duckdb.connect()
    connection.execute("CREATE TEMP TABLE wanted(table_id VARCHAR)")
    connection.executemany("INSERT INTO wanted VALUES (?)", [[t] for t in sorted(table_ids)])
    rows: dict[str, dict[int, list[str]]] = defaultdict(dict)
    for table_id, row_index, values in connection.execute(
        f"SELECT r.table_id, r.row_index, r.values FROM read_parquet('{BENCH / 'rows.parquet'}') r JOIN wanted USING (table_id)"
    ).fetchall():
        rows[table_id][int(row_index)] = list(values)
    return rows


def _source_context(table_ids: set[str], bench_rows: dict[str, dict[int, list[str]]]) -> dict[str, dict[str, Any]]:
    """Original headers/caption from the full MammoTab copy, only for tables verified to be the same table."""
    connection = duckdb.connect(str(FULL_DB), read_only=True)
    found: dict[str, dict[str, Any]] = {}
    rule = CONFIG["header_verification"]
    for table_id in sorted(table_ids):
        full_rows = {int(r): list(v) for r, v in connection.execute("SELECT row_index, values FROM rows WHERE table_id = ?", [table_id]).fetchall()}
        bench = bench_rows.get(table_id, {})
        same_width = all(len(full_rows.get(r, [])) == len(v) for r, v in bench.items())
        cells = [(b, full_rows.get(r, [None] * len(v))[i] if i < len(full_rows.get(r, [])) else None)
                 for r, v in bench.items() for i, b in enumerate(v) if str(b or "").strip()]
        equal = sum(1 for b, f in cells if b == f) / len(cells) if cells else 0.0
        verified = bool(bench) and equal >= rule["min_equal_cell_fraction"] and (same_width or not rule["require_same_width"])
        headers = [name or "" for (_, name) in connection.execute(
            "SELECT column_index, display_name FROM columns WHERE table_id = ? ORDER BY column_index", [table_id]).fetchall()]
        headers = ["" if GENERIC_HEADER.match(name) else name.strip() for name in headers]
        caption = (connection.execute("SELECT caption FROM tables WHERE table_id = ?", [table_id]).fetchone() or [""])[0] or ""
        fields: dict[str, Any] = {}
        if verified and any(headers):
            fields["original_column_headers"] = headers
        if verified and caption.strip():
            fields["table_caption"] = caption.strip()
        found[table_id] = {"verified_same_table": verified, "equal_cell_fraction": round(equal, 3), "same_width": same_width, "fields": fields}
    return found


# --------------------------------------------------------------------------------------------
# Wikidata tools (live API; cached on disk so reruns see identical tool results)
# --------------------------------------------------------------------------------------------

KEY_PROPERTIES = {
    "P31": "instance of", "P279": "subclass of", "P361": "part of", "P17": "country", "P131": "located in",
    "P641": "sport", "P118": "league", "P3450": "season of", "P571": "inception", "P576": "dissolved",
    "P580": "start time", "P582": "end time", "P585": "point in time", "P27": "citizenship", "P106": "occupation",
    "P569": "born", "P570": "died", "P50": "author", "P57": "director", "P175": "performer", "P495": "country of origin",
}


class Wikidata:
    def __init__(self) -> None:
        CACHE.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(timeout=30, headers={"User-Agent": CONFIG["wikidata_user_agent"]})
        self.lock = threading.Lock()
        self.last = 0.0

    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        key = _hash(params)
        path = CACHE / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text())
        for attempt in range(4):
            with self.lock:  # stay polite: at most ~5 requests per second overall
                wait = 0.2 - (time.monotonic() - self.last)
                if wait > 0:
                    time.sleep(wait)
                self.last = time.monotonic()
            try:
                response = self.client.get("https://www.wikidata.org/w/api.php", params={**params, "format": "json"})
                if response.status_code == 429 or response.status_code >= 500:
                    time.sleep(2 * (attempt + 1))
                    continue
                response.raise_for_status()
                data = response.json()
                path.write_text(json.dumps(data))
                return data
            except httpx.HTTPError:
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"Wikidata request failed: {params}")

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        limit = max(1, min(10, int(limit)))
        data = self._get({"action": "wbsearchentities", "search": query[:200], "language": "en", "uselang": "en", "type": "item", "limit": limit})
        return [{"id": item.get("id"), "label": item.get("label"), "description": item.get("description")} for item in data.get("search", [])]

    def labels(self, ids: list[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        for start in range(0, len(ids), 50):
            data = self._get({"action": "wbgetentities", "ids": "|".join(ids[start:start + 50]), "props": "labels", "languages": "en"})
            for key, entity in (data.get("entities") or {}).items():
                out[key] = ((entity.get("labels") or {}).get("en") or {}).get("value", key)
        return out

    def inspect(self, entity_id: str) -> dict[str, Any]:
        entity_id = (qid(entity_id) or "").upper()
        if not entity_id:
            return {"id": None, "exists": False, "error": "not a Wikidata item ID"}
        data = self._get({"action": "wbgetentities", "ids": entity_id, "props": "labels|descriptions|aliases|claims|sitelinks", "languages": "en", "sitefilter": "enwiki", "redirects": "yes"})
        entities = data.get("entities") or {}
        if not entities:
            return {"id": entity_id, "exists": False}
        key, entity = next(iter(entities.items()))
        if "missing" in entity:
            return {"id": entity_id, "exists": False}
        claims = entity.get("claims") or {}
        values: dict[str, list[str]] = {}
        refs: set[str] = set()
        for prop in KEY_PROPERTIES:
            for claim in (claims.get(prop) or [])[:6]:
                value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                if isinstance(value, dict) and value.get("id"):
                    values.setdefault(prop, []).append(value["id"])
                    refs.add(value["id"])
                elif isinstance(value, dict) and value.get("time"):
                    values.setdefault(prop, []).append(value["time"].lstrip("+")[:10])
        names = self.labels(sorted(refs)) if refs else {}
        return {
            "id": key,
            "exists": True,
            "redirected_from": entity_id if key != entity_id else None,
            "label": ((entity.get("labels") or {}).get("en") or {}).get("value"),
            "description": ((entity.get("descriptions") or {}).get("en") or {}).get("value"),
            "aliases": [a.get("value") for a in ((entity.get("aliases") or {}).get("en") or [])[:5]],
            "enwiki_title": ((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title"),
            "properties": {KEY_PROPERTIES[p]: [names.get(v, v) for v in vs] for p, vs in values.items()},
        }


# --------------------------------------------------------------------------------------------
# Agent payloads (explicit allowlist)
# --------------------------------------------------------------------------------------------

PAYLOAD_FIELDS_C1 = ("target", "current_annotation", "benchmark_table", "initial_search")
PAYLOAD_FIELDS_C2 = PAYLOAD_FIELDS_C1 + ("source_context",)

SYSTEM_PROMPT = """You review one existing entity-linking annotation for a table cell. The knowledge graph is Wikidata.
Decide exactly one of:
- keep: the current annotation is the correct Wikidata item for what this cell denotes in its row and column.
- replace: a different Wikidata item is correct. Give its QID. You may only give a QID that a tool returned to you.
- nil: you have positive evidence that what the cell denotes has no Wikidata item (or that the cell is not an entity mention).
- abstain: the evidence is insufficient, or you could not find the right item. Failing to find a match is NOT evidence of absence; abstain in that case.
Guidance: read the whole row and the column to work out what the cell refers to; match the granularity the cell denotes (for example a league versus one season of it, a city versus a sports team, a person versus a work). Use search_wikidata and inspect_entity to check candidates; inspect before replacing. You have at most {max_tools} tool calls.
Finish with the JSON object required by the response format: decision, entity_id (QID for keep/replace, null otherwise), search_outcome (match_found, no_match_found_in_search, or evidence_absent_from_kg), evidence (one or two sentences), context_fields_used (which input sections you relied on), self_reported_confidence (low/medium/high; not a probability)."""

TOOLS = [
    {"type": "function", "name": "search_wikidata", "description": "Full-text search for Wikidata items (English labels/aliases). Returns id, label, description.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, "required": ["query", "limit"], "additionalProperties": False}, "strict": True},
    {"type": "function", "name": "inspect_entity", "description": "Fetch a Wikidata item's label, description, aliases, English Wikipedia title and key properties (instance of, part of, country, sport, league, dates, …).",
     "parameters": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"], "additionalProperties": False}, "strict": True},
]

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["keep", "replace", "nil", "abstain"]},
        "entity_id": {"type": ["string", "null"]},
        "search_outcome": {"type": "string", "enum": ["match_found", "no_match_found_in_search", "evidence_absent_from_kg"]},
        "evidence": {"type": "string"},
        "context_fields_used": {"type": "array", "items": {"type": "string", "enum": ["target", "current_annotation", "benchmark_table", "initial_search", "source_context", "tool_results"]}},
        "self_reported_confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    },
    "required": ["decision", "entity_id", "search_outcome", "evidence", "context_fields_used", "self_reported_confidence"],
    "additionalProperties": False,
}


def build_payloads(wikidata: Wikidata | None = None) -> dict[str, Any]:
    """Agent inputs for every sampled target and condition, built only from allowlisted fields."""
    sampled = _jsonl(OUT / "sample.jsonl")
    targets = {t["target_id"]: t for t in _benchmark_targets()}
    table_ids = {row["table_id"] for row in sampled}
    bench_rows = _table_rows(table_ids)
    source = _source_context(table_ids, bench_rows)
    (OUT / "source_context_audit.json").write_text(json.dumps(source, indent=1, ensure_ascii=False))
    wikidata = wikidata or Wikidata()
    spec = CONFIG["context"]
    path = OUT / "payloads.jsonl"
    path.unlink(missing_ok=True)
    counts: Counter[str] = Counter()
    for row in sampled:
        target = targets[row["target_id"]]
        rows = bench_rows[target["table_id"]]
        r, c = int(target["row_index"]), int(target["column_index"])
        width = max(len(values) for values in rows.values())
        window = [i for i in range(r - spec["rows_each_side"], r + spec["rows_each_side"] + 1) if i in rows]
        column_values = []
        for index in sorted(rows):
            value = _clip(rows[index][c]) if c < len(rows[index]) else ""
            if index != r and value and value not in column_values:
                column_values.append(value)
            if len(column_values) >= spec["column_values"]:
                break
        current = qid(target["grasp_uri"])
        current_record = wikidata.inspect(current) if current else None
        payload_c1 = {
            "target": {"table_id": target["table_id"], "row_index": r, "column_index": c, "cell_text": _clip(target["mention"])},
            "current_annotation": {"entity_id": current or "NIL", "label": target["grasp_label"] if current else None, "wikidata_record": current_record},
            "benchmark_table": {
                "note": "Benchmark headers are anonymised (col0, col1, …).",
                "headers": [f"col{i}" for i in range(width)],
                "row_count": len(rows),
                "rows": [{"row_index": i, "is_target_row": i == r, "values": [_clip(v) for v in rows[i]]} for i in window],
                "other_values_in_target_column": column_values,
            },
            "initial_search": {"query": _clip(target["mention"]), "results": wikidata.search(str(target["mention"] or "")[:200], spec["initial_search_limit"]) if str(target["mention"] or "").strip() else []},
        }
        assert set(payload_c1) == set(PAYLOAD_FIELDS_C1)
        fields = source[target["table_id"]]["fields"]
        base = {"target_id": row["target_id"], "sample": row["sample"]}
        _append(path, {**base, "condition": "c1_benchmark", "added_context_fields": [], "payload": payload_c1})
        counts["c1_benchmark"] += 1
        if fields:
            payload_c2 = {**payload_c1, "source_context": {"note": "Verified original metadata from the source table (same table as the benchmark table).", **fields}}
            assert set(payload_c2) == set(PAYLOAD_FIELDS_C2)
            _append(path, {**base, "condition": "c2_source_context", "added_context_fields": sorted(fields), "payload": payload_c2})
            counts["c2_source_context"] += 1
        else:
            counts["c2_unavailable"] += 1
    return {"payloads": dict(counts), "tables_with_verified_source_context": sum(1 for s in source.values() if s["fields"])}


# --------------------------------------------------------------------------------------------
# Agent runs
# --------------------------------------------------------------------------------------------

def _price(usage: dict[str, int]) -> float:
    prices = CONFIG["prices_per_million_usd"]
    cached = usage.get("cached_input_tokens", 0)
    uncached = max(0, usage.get("input_tokens", 0) - cached)
    return (uncached * prices["cache_write_input"] + cached * prices["cached_input"] + usage.get("output_tokens", 0) * prices["output"]) / 1e6


def _user_message(payload: dict[str, Any]) -> str:
    return "Review this annotation. Input (JSON):\n" + json.dumps(payload, ensure_ascii=False, indent=1)


def run_agent(client: Any, wikidata: Wikidata, item: dict[str, Any]) -> dict[str, Any]:
    started = time.monotonic()
    usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    trace: list[dict[str, Any]] = []
    seen_ids = {r["id"] for r in item["payload"]["initial_search"]["results"]}
    current = item["payload"]["current_annotation"]["entity_id"]
    if current != "NIL":
        seen_ids.add(current)
    tool_calls = 0
    previous_id = None
    next_input: Any = [{"role": "system", "content": SYSTEM_PROMPT.format(max_tools=CONFIG["max_tool_calls"])},
                       {"role": "user", "content": _user_message(item["payload"])}]
    final: dict[str, Any] | None = None
    error = None
    resolved_model = None
    for call in range(CONFIG["max_model_calls"]):
        exhausted = tool_calls >= CONFIG["max_tool_calls"] or call == CONFIG["max_model_calls"] - 1
        response = client.responses.create(
            model=CONFIG["model"], input=next_input, previous_response_id=previous_id, tools=TOOLS,
            tool_choice="none" if exhausted else "auto", reasoning={"effort": CONFIG["reasoning_effort"]},
            max_output_tokens=CONFIG["max_output_tokens_per_call"],
            text={"format": {"type": "json_schema", "name": "annotation_review", "schema": OUTPUT_SCHEMA, "strict": True}},
        )
        u = response.usage
        usage["input_tokens"] += u.input_tokens
        usage["cached_input_tokens"] += getattr(u.input_tokens_details, "cached_tokens", 0) or 0
        usage["output_tokens"] += u.output_tokens
        usage["reasoning_tokens"] += getattr(u.output_tokens_details, "reasoning_tokens", 0) or 0
        previous_id = response.id
        resolved_model = getattr(response, "model", None)
        calls = [o for o in response.output if getattr(o, "type", "") == "function_call"]
        if not calls:
            try:
                final = json.loads(response.output_text)
            except (json.JSONDecodeError, TypeError) as exc:
                error = f"unparseable final output: {exc}"
            break
        outputs = []
        for fc in calls:
            args = json.loads(fc.arguments or "{}")
            if tool_calls >= CONFIG["max_tool_calls"]:
                result: Any = {"error": "tool budget exhausted; give your final answer now"}
            elif fc.name == "search_wikidata":
                result = wikidata.search(args.get("query", ""), args.get("limit", 8))
                seen_ids.update(r["id"] for r in result)
            elif fc.name == "inspect_entity":
                result = wikidata.inspect(args.get("entity_id", ""))
                if result.get("exists"):
                    seen_ids.add(result["id"])
            else:
                result = {"error": f"unknown tool {fc.name}"}
            tool_calls += 1
            trace.append({"tool": fc.name, "args": args, "result": result})
            outputs.append({"type": "function_call_output", "call_id": fc.call_id, "output": json.dumps(result, ensure_ascii=False)})
        next_input = outputs
    # Validate the proposed entity against the KG and against what tools actually returned.
    validation: dict[str, Any] = {}
    if final and final.get("decision") in ("keep", "replace"):
        proposed = qid(final.get("entity_id"))
        record = wikidata.inspect(proposed) if proposed else {"exists": False}
        validation = {"proposed_qid": proposed, "exists_in_live_wikidata": bool(record.get("exists")),
                      "resolved_qid": record.get("id") if record.get("exists") else None,
                      "returned_by_a_tool": proposed in seen_ids,
                      "keep_matches_current": final["decision"] != "keep" or proposed == current}
    return {"final": final, "error": error, "validation": validation, "tool_calls": tool_calls, "trace": trace, "resolved_model": resolved_model,
            "usage": usage, "cost_usd": round(_price(usage), 6), "latency_s": round(time.monotonic() - started, 2)}


def applied_annotation(row: dict[str, Any]) -> tuple[str, str]:
    """(final annotation, how it was reached). Abstain and invalid outputs retain GRASP's annotation."""
    current = row["grasp_qid"] or "NIL"
    final = row.get("final") or {}
    decision = final.get("decision")
    validation = row.get("validation") or {}
    if decision == "nil":
        return "NIL", "nil"
    if decision == "keep":
        return current, "keep"
    if decision == "replace":
        if validation.get("exists_in_live_wikidata") and validation.get("returned_by_a_tool"):
            return validation.get("proposed_qid") or current, "replace"
        return current, "invalid_replace_retained"
    return current, "abstain" if decision == "abstain" else "error_retained"


def run(limit: int | None = None, conditions: tuple[str, ...] = CONDITIONS, samples: tuple[str, ...] = ("main", "diagnostic")) -> dict[str, Any]:
    from openai import OpenAI

    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("Blocked: no OpenAI API key (OPENAI_API_KEY / OPEN_API_KEY) configured.")
    client = OpenAI(api_key=settings.openai_api_key, timeout=300, max_retries=2)
    wikidata = Wikidata()
    payloads = [p for p in _jsonl(OUT / "payloads.jsonl") if p["condition"] in conditions and p["sample"] in samples]
    results_path = OUT / "agent_outputs.jsonl"
    # Finished = a final answer, or a deterministic failure (unparseable output); API errors are retried.
    done = {(r["target_id"], r["condition"]) for r in _jsonl(results_path) if r.get("final") or str(r.get("error") or "").startswith("unparseable")}
    spent = sum(r.get("cost_usd", 0) for r in _jsonl(results_path))
    # Paired order: targets in sample order, both conditions together, main sample first.
    order = {row["target_id"]: index for index, row in enumerate(_jsonl(OUT / "sample.jsonl"))}
    pending = sorted((p for p in payloads if (p["target_id"], p["condition"]) not in done), key=lambda p: (order[p["target_id"]], p["condition"]))
    if limit is not None:
        keep_targets = list(dict.fromkeys(p["target_id"] for p in pending))[:limit]
        pending = [p for p in pending if p["target_id"] in set(keep_targets)]
    lock = threading.Lock()
    state = {"spent": spent, "stopped": False, "ran": 0}
    config_hash = _hash({k: CONFIG[k] for k in ("model", "reasoning_effort", "max_tool_calls", "max_model_calls", "max_output_tokens_per_call")} | {"prompt": SYSTEM_PROMPT, "tools": TOOLS, "schema": OUTPUT_SCHEMA})

    def work(item: dict[str, Any]) -> None:
        with lock:
            if state["stopped"] or state["spent"] + CONFIG["per_run_reserve_usd"] > CONFIG["budget_usd"]:
                state["stopped"] = True
                return
            state["spent"] += CONFIG["per_run_reserve_usd"]  # reserve before the call
        try:
            result = run_agent(client, wikidata, item)
        except Exception as exc:  # recorded, retried on resume
            result = {"final": None, "error": f"{type(exc).__name__}: {exc}"[:500], "usage": {}, "cost_usd": 0.0, "tool_calls": 0, "trace": [], "validation": {}, "latency_s": None}
        with lock:
            state["spent"] += result["cost_usd"] - CONFIG["per_run_reserve_usd"]
            state["ran"] += 1
        _append(results_path, {"target_id": item["target_id"], "condition": item["condition"], "sample": item["sample"],
                               "model": CONFIG["model"], "config_hash": config_hash, "payload_hash": _hash(item["payload"]),
                               "finished_at": datetime.now(UTC).isoformat(), **result}, lock)

    with ThreadPoolExecutor(max_workers=CONFIG["workers"]) as pool:
        list(pool.map(work, pending))
    return {"ran": state["ran"], "spent_usd_including_previous": round(state["spent"], 4), "stopped_by_budget": state["stopped"], "pending_before": len(pending)}


def dry_run() -> dict[str, Any]:
    payloads = _jsonl(OUT / "payloads.jsonl")
    system = SYSTEM_PROMPT.format(max_tools=CONFIG["max_tool_calls"])
    tool_text = json.dumps(TOOLS) + json.dumps(OUTPUT_SCHEMA)
    # Rough token estimate (~3.6 bytes/token); each tool round adds ~700 tokens of results.
    base = [int(len((system + _user_message(p["payload"]) + tool_text).encode()) / 3.6) for p in payloads]
    rounds = 3  # expected model calls per run
    est_input = sum(b * rounds + 700 * (rounds * (rounds - 1) // 2) for b in base)
    est_cached = sum(b * (rounds - 1) for b in base)
    est_output = len(payloads) * rounds * 900
    usage = {"input_tokens": est_input, "cached_input_tokens": est_cached, "output_tokens": est_output}
    report = {"runs": len(payloads), "by_condition": Counter(p["condition"] for p in payloads), "by_sample": Counter(p["sample"] for p in payloads),
              "mean_initial_prompt_tokens": round(sum(base) / max(1, len(base))), "assumed_model_calls_per_run": rounds,
              "estimated_usage": usage, "estimated_cost_usd": round(_price(usage), 2), "budget_usd": CONFIG["budget_usd"]}
    (OUT / "dry_run.json").write_text(json.dumps(report, indent=1, default=dict))
    return report


# --------------------------------------------------------------------------------------------
# Scoring (reference labels are read only here and in diagnostic sampling)
# --------------------------------------------------------------------------------------------

def _gold() -> dict[str, dict[str, Any]]:
    connection = duckdb.connect()
    return {t: {"nil": state == "NIL", "accepted": sorted({q for q in (qid(u) for u in (uris or [])) if q})}
            for t, state, uris in connection.execute(f"SELECT target_id, label_state, accepted_uris FROM read_parquet('{BENCH / 'ground_truth' / 'cea.parquet'}')").fetchall()}


def _correct(annotation: str | None, gold: dict[str, Any]) -> bool:
    """SemTab CEA rule as in grasp_published: NIL is correct only for NIL targets; otherwise the QID must be accepted."""
    entity = qid(annotation)
    return entity is None if gold["nil"] else entity in gold["accepted"]


def score() -> dict[str, Any]:
    outputs: dict[tuple[str, str], dict[str, Any]] = {}
    for r in _jsonl(OUT / "agent_outputs.jsonl"):  # a later successful attempt replaces an earlier failed one
        key = (r["target_id"], r["condition"])
        if r.get("final") or key not in outputs:
            outputs[key] = r
    initial = {(p["target_id"], p["condition"]): {c["id"] for c in p["payload"]["initial_search"]["results"]} for p in _jsonl(OUT / "payloads.jsonl")}
    sampled = {r["target_id"]: r for r in _jsonl(OUT / "sample.jsonl")}
    targets = {t["target_id"]: t for t in _benchmark_targets() if t["target_id"] in sampled}
    gold = _gold()
    payload_fields = {(p["target_id"], p["condition"]): p["added_context_fields"] for p in _jsonl(OUT / "payloads.jsonl")}
    rows: list[dict[str, Any]] = []
    for target_id, s in sampled.items():
        t = targets[target_id]
        g = gold[target_id]
        base = {"sample": s["sample"], "stratum": s["stratum"], "target_id": target_id, "table_id": t["table_id"], "row_index": t["row_index"],
                "column_index": t["column_index"], "mention": t["mention"], "grasp_qid": qid(t["grasp_uri"]), "grasp_label": t["grasp_label"],
                "gold_nil": g["nil"], "gold_qids": "|".join(g["accepted"]), "grasp_correct": _correct(t["grasp_uri"], g)}
        rows.append({**base, "condition": "c0_grasp", "decision": "original", "final_annotation": base["grasp_qid"] or "NIL", "applied": "original", "correct_after": base["grasp_correct"]})
        for condition in CONDITIONS:
            out = outputs.get((target_id, condition))
            if not out:
                continue
            row = {**base, **{k: out.get(k) for k in ("final", "validation", "error")}}
            annotation, applied = applied_annotation(row)
            final = out.get("final") or {}
            rows.append({**base, "condition": condition, "decision": final.get("decision") or "error", "proposed_entity": final.get("entity_id"),
                         "search_outcome": final.get("search_outcome"), "evidence": final.get("evidence"),
                         "context_fields_used": "|".join(final.get("context_fields_used") or []), "added_context_fields": "|".join(payload_fields.get((target_id, condition), [])),
                         "self_reported_confidence": final.get("self_reported_confidence"), "applied": applied, "final_annotation": annotation,
                         "correct_after": _correct(annotation, g), "tool_calls": out.get("tool_calls"), "input_tokens": (out.get("usage") or {}).get("input_tokens"),
                         "cached_input_tokens": (out.get("usage") or {}).get("cached_input_tokens"), "output_tokens": (out.get("usage") or {}).get("output_tokens"),
                         "reasoning_tokens": (out.get("usage") or {}).get("reasoning_tokens"), "cost_usd": out.get("cost_usd"), "latency_s": out.get("latency_s"),
                         "candidates_seen": "|".join(sorted({c["id"] for step in out.get("trace", []) if step["tool"] == "search_wikidata" for c in (step["result"] or [])})),
                         # Post-hoc retrieval coverage: did the accepted entity appear anywhere the agent looked?
                         "gold_in_initial_search": bool(set(g["accepted"]) & initial.get((target_id, condition), set())),
                         "gold_retrieved_anywhere": bool(set(g["accepted"]) & (initial.get((target_id, condition), set()) | {base["grasp_qid"]}
                             | {c["id"] for step in out.get("trace", []) if step["tool"] == "search_wikidata" for c in (step["result"] or [])}
                             | {step["result"].get("id") for step in out.get("trace", []) if step["tool"] == "inspect_entity" and isinstance(step["result"], dict)})),
                         "error": out.get("error")})
    fields = sorted({k for r in rows for k in r}, key=lambda k: (k not in ("sample", "condition", "target_id"), k))
    with (OUT / "per_target_results.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with (OUT / "per_target_results.jsonl").open("w") as handle:
        for r in rows:
            handle.write(json.dumps(r, ensure_ascii=False) + "\n")
    return summarize(rows)


def _metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    if not n:
        return {"targets": 0}
    before = sum(r["grasp_correct"] for r in rows)
    after = sum(r["correct_after"] for r in rows)
    fixed = sum((not r["grasp_correct"]) and r["correct_after"] for r in rows)
    broken = sum(r["grasp_correct"] and not r["correct_after"] for r in rows)
    changed = [r for r in rows if (r["final_annotation"] or "NIL") != (r["grasp_qid"] or "NIL")]
    decisions = Counter(r["decision"] for r in rows)
    return {
        "targets": n, "accuracy_before": round(before / n, 3), "accuracy_after": round(after / n, 3),
        "fixed": fixed, "broken": broken, "net": fixed - broken, "still_wrong": sum(not r["correct_after"] for r in rows),
        "proposed_changes": len(changed), "change_precision": round(sum(r["correct_after"] for r in changed) / len(changed), 3) if changed else None,
        "decisions": dict(decisions), "abstention_rate": round(decisions.get("abstain", 0) / n, 3),
        "invalid_or_error_retained": sum(r["applied"] in ("invalid_replace_retained", "error_retained") for r in rows),
        "nil": {"gold_nil": sum(r["gold_nil"] for r in rows), "gold_nil_correct_after": sum(r["gold_nil"] and r["correct_after"] for r in rows),
                "nil_assigned": sum((r["final_annotation"] or "NIL") == "NIL" for r in rows),
                "nil_assigned_wrongly": sum((r["final_annotation"] or "NIL") == "NIL" and not r["gold_nil"] for r in rows)},
        "gold_retrieved_anywhere": sum(bool(r.get("gold_retrieved_anywhere")) for r in rows),
        "tool_calls": sum(r.get("tool_calls") or 0 for r in rows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 4),
        "latency_s_total": round(sum(r.get("latency_s") or 0 for r in rows), 1),
        "tokens": {k: sum(r.get(k) or 0 for r in rows) for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens")},
    }


def audit_payloads() -> dict[str, Any]:
    """Every saved agent input: only allowlisted sections, and no reference-label or sampling vocabulary."""
    forbidden = ("label_state", "accepted_uris", "ground_truth", "gold", "stratum", "grasp_correct", "is_error")
    report = {"payloads": 0, "unexpected_sections": 0, "forbidden_terms": Counter()}
    for p in _jsonl(OUT / "payloads.jsonl"):
        report["payloads"] += 1
        allowed = PAYLOAD_FIELDS_C2 if p["condition"] == "c2_source_context" else PAYLOAD_FIELDS_C1
        report["unexpected_sections"] += int(set(p["payload"]) != set(allowed))
        keys: set[str] = set()
        stack: list[Any] = [p["payload"]]
        while stack:  # every field name at any depth (table cell text such as a "Gold" medal column is not a field)
            node = stack.pop()
            if isinstance(node, dict):
                keys.update(k.lower() for k in node)
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
        for term in forbidden:
            report["forbidden_terms"][term] += sum(term in key for key in keys)
    report["forbidden_terms"] = dict(report["forbidden_terms"])
    return report


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"scorer": "SemTab CEA rule (as in app/evaluation/grasp_published.py): a target is correct when its annotation's QID is in accepted_uris, or the annotation is NIL and the reference is NIL. Every target carries an annotation (GRASP NIL counts as submitted), so precision = recall = F1 = accuracy here. Abstention and invalid outputs keep GRASP's annotation and are scored as GRASP's.",
                               "kg": "live Wikidata API (no benchmark KG snapshot available); proposed QIDs validated to exist at query time"}
    by = defaultdict(list)
    for r in rows:
        by[(r["sample"], r["condition"])].append(r)
    for sample_name in ("main", "diagnostic"):
        # Report every condition on the same targets: those the agent ran under Condition 1.
        ran = {r["target_id"] for r in by[(sample_name, "c1_benchmark")]}
        block = {"c0_grasp_on_c1_targets": _metrics([r for r in by[(sample_name, "c0_grasp")] if r["target_id"] in ran]),
                 "c1_benchmark": _metrics(by[(sample_name, "c1_benchmark")])}
        c2 = {r["target_id"]: r for r in by[(sample_name, "c2_source_context")]}
        c1 = {r["target_id"]: r for r in by[(sample_name, "c1_benchmark")]}
        paired = sorted(set(c1) & set(c2))
        block["paired_context"] = {
            "targets_with_source_context": len(paired),
            "c0_grasp": _metrics([r for r in by[(sample_name, "c0_grasp")] if r["target_id"] in paired]),
            "c1_benchmark": _metrics([c1[t] for t in paired]),
            "c2_source_context": _metrics([c2[t] for t in paired]),
            "improved_by_context": [t for t in paired if c2[t]["correct_after"] and not c1[t]["correct_after"]],
            "harmed_by_context": [t for t in paired if c1[t]["correct_after"] and not c2[t]["correct_after"]],
            "unchanged_correct": sum(c1[t]["correct_after"] and c2[t]["correct_after"] for t in paired),
            "unchanged_wrong": sum((not c1[t]["correct_after"]) and not c2[t]["correct_after"] for t in paired),
            "same_decision": sum(c1[t]["final_annotation"] == c2[t]["final_annotation"] for t in paired),
            "added_fields": dict(Counter(c2[t]["added_context_fields"] for t in paired)),
        }
        if sample_name == "diagnostic":
            block["by_stratum"] = {s: {c: _metrics([r for r in by[(sample_name, c)] if r["stratum"] == s and r["target_id"] in ran]) for c in ("c0_grasp", "c1_benchmark")}
                                   for s in sorted({r["stratum"] for r in by[(sample_name, "c0_grasp")]})}
        summary[sample_name] = block
    summary["total_cost_usd"] = round(sum(r.get("cost_usd") or 0 for r in rows), 4)
    summary["input_audit"] = audit_payloads()
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=list))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["sample", "payloads", "dry-run", "run", "score"])
    parser.add_argument("--limit", type=int, help="run: at most this many targets (both conditions each)")
    parser.add_argument("--samples", default="main,diagnostic")
    args = parser.parse_args()
    if args.stage == "sample":
        result: Any = sample()
    elif args.stage == "payloads":
        result = build_payloads()
    elif args.stage == "dry-run":
        result = dry_run()
    elif args.stage == "run":
        result = run(limit=args.limit, samples=tuple(args.samples.split(",")))
    else:
        result = score()
    print(json.dumps(result, indent=1, default=dict)[:6000])


if __name__ == "__main__":
    main()
