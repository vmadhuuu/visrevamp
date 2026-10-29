"""Baseline 3 (LLM analyst with read-only SQL) and Baseline 4 (LLM-assisted ranked report). Paid.

Both receive the same CHECK_KEYS (population judgements, evaluated against the review labels) and
DISAGREEMENT_KEYS (detector disagreements), chosen from the held-out verification sample by a seed.

B3 tools: run_sql (DuckDB over held-out units + answer labels; SELECT only; 40 rows shown),
entity_labels, inspect_entity, get_context, wikipedia_at.
B4 has no tools: its input is the top composite-ranked groups plus the check/disagreement keys, each
with evidence (outputs/case_evidence.jsonl when available) and Method C's diagnosis when available.

Usage:
  python -I src/baseline_llm.py keys
  python -I src/baseline_llm.py b3 <dataset>
  python -I src/baseline_llm.py b4 <dataset>
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cases
import llm
from evidence import Evidence
from fcommon import (
    DATA,
    OUT,
    PROMPTS,
    append_jsonl,
    load_json,
    openai_client,
    read_jsonl,
    stable_hash,
    total_spent,
    write_json,
)

B3_MAX_TOOLS, B3_MAX_CALLS = 20, 23
KEYS_PATH = OUT / "baseline_keys.json"
DATASET_NOTES = {
    "aida": "  Dataset: AIDA-CoNLL (Reuters 1996 news), annotated against YAGO2/Wikipedia ~2010; QIDs via a 2023 mapping.",
    "mammotab": "  Dataset: MammoTab 25, a 10% table sample; labels come automatically from Wikipedia editors' hyperlinks "
                "(NIL = red link). No page provenance is available.",
    "toughtables": "  Dataset: Tough Tables (2T) WD; part SPARQL-generated, part manually annotated web tables; noisy copies share families.",
    "biodivtab": "  Dataset: BioDivTab; 13 real tables plus 37 augmented copies (families); manual annotation, Sept 2021 Wikidata.",
}
S = {"type": "string"}
I = {"type": ["integer", "null"]}
CAT = {"type": "string", "enum": ["T1_contextual_variation", "T2_convention_disagreement", "T3_apparent_label_error",
                                  "T4_kb_temporal_drift", "T5_duplicate_inconsistency", "T6_underdetermined"]}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["patterns", "population_judgments", "priorities", "detector_disagreements", "limitations"],
    "properties": {
        "patterns": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                     "required": ["name", "category", "description", "keys", "example_unit_ids", "affected_units", "independent_sources", "evidence"],
                     "properties": {"name": S, "category": CAT, "description": S, "keys": {"type": "array", "items": S},
                                    "example_unit_ids": {"type": "array", "items": S}, "affected_units": I, "independent_sources": I, "evidence": S}}},
        "population_judgments": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                 "required": ["key", "category", "inconsistency_present", "explanation"],
                                 "properties": {"key": S, "category": CAT, "inconsistency_present": {"type": "string", "enum": ["yes", "no", "unsure"]}, "explanation": S}}},
        "priorities": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["pattern_name", "rank", "rationale"],
                       "properties": {"pattern_name": S, "rank": {"type": "integer"}, "rationale": S}}},
        "detector_disagreements": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["key", "explanation", "verdict"],
                                   "properties": {"key": S, "explanation": S, "verdict": {"type": "string", "enum": ["inconsistent", "legitimate", "unclear"]}}}},
        "limitations": {"type": "array", "items": S},
    },
}


def choose_keys() -> None:
    sample = pd.read_csv(OUT / "method_c_sample.csv")  # keys Method C also diagnosed
    rng = random.Random(20261027)
    out = {}
    for dataset, g in sample.groupby("dataset"):
        keys = sorted(g.key)
        check = sorted(rng.sample(keys, min(15, len(keys))))
        dis = g[(g.A3_convention_split != g.B_context_similar) | (g.A1_same_container != g.A2_identical_context)]
        disagreement = sorted(rng.sample(sorted(dis.key), min(4, len(dis))))
        out[dataset] = {"check_keys": check, "disagreement_keys": disagreement}
    write_json(KEYS_PATH, out)
    print(json.dumps(out, indent=1, ensure_ascii=False))


# --------------------------------------------------------------------------------------------
# B3
# --------------------------------------------------------------------------------------------

def _db(dataset: str, ev: Evidence) -> Any:
    import duckdb

    frame = pd.read_parquet(DATA / f"units_{dataset}.parquet")
    frame = frame[frame.partition == "heldout"][["unit_id", "source_id", "family_id", "mention", "key", "role", "topic", "answer", "nil", "hetero", "ctx"]]
    het = frame[frame.hetero]
    if dataset == "mammotab":  # label table scoped to the keys the tasks concern; entity_labels covers the rest
        ranks = pd.read_parquet(OUT / "rankings_heldout.parquet")
        keys = load_json(KEYS_PATH)[dataset]
        scope = set(ranks[ranks.dataset == dataset].nsmallest(200, "rank_composite").key) | set(keys["check_keys"]) | set(keys["disagreement_keys"])
        het = het[het.key.isin(scope)]
    qids = sorted({q for a in het.answer.unique() for q in a.split("|") if q != "NIL"})
    labels_path = DATA / f"answer_labels_{dataset}.json"
    if labels_path.exists():
        labels = load_json(labels_path)
    else:
        ev.facts(qids)
        ev.save()
        labels = {q: [(ev.store.get(q) or {}).get("label"), (ev.store.get(q) or {}).get("description")] for q in qids}
        write_json(labels_path, labels)
    con = duckdb.connect()
    con.register("units_df", frame)
    con.execute("CREATE TABLE units AS SELECT * FROM units_df")
    lab = pd.DataFrame([{"answer": q, "label": v[0], "description": v[1]} for q, v in labels.items()])
    con.register("lab_df", lab)
    con.execute("CREATE TABLE answer_labels AS SELECT * FROM lab_df")
    return con


FORBIDDEN = re.compile(r"\b(insert|update|delete|create|drop|alter|attach|copy|export|install|load|pragma|set|call)\b", re.IGNORECASE)


def sql_tool(con: Any, query: str) -> dict[str, Any]:
    q = query.strip().rstrip(";")
    if ";" in q or not re.match(r"^(select|with)\b", q, re.IGNORECASE) or FORBIDDEN.search(q):
        return {"error": "only a single read-only SELECT/WITH statement is allowed"}
    try:
        cur = con.execute(f"SELECT * FROM ({q}) LIMIT 41")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    except Exception as exc:  # noqa: BLE001 - report SQL errors to the model
        return {"error": str(exc)[:500]}
    return {"columns": cols, "rows": [[str(v)[:200] if v is not None else None for v in r] for r in rows[:40]], "truncated": len(rows) > 40}


def b3(dataset: str) -> None:
    keys = load_json(KEYS_PATH)[dataset]
    ev = Evidence()
    con = _db(dataset, ev)
    system = (PROMPTS / "analyst_b3_v1.txt").read_text().format(dataset=dataset, max_tools=B3_MAX_TOOLS, dataset_note=DATASET_NOTES[dataset],
                                                                 check_keys=json.dumps(keys["check_keys"], ensure_ascii=False),
                                                                 disagreement_keys=json.dumps(keys["disagreement_keys"], ensure_ascii=False))
    tools = [
        llm.fn("run_sql", "Run one read-only DuckDB SELECT/WITH query over units and answer_labels; at most 40 rows are returned.", {"query": S}),
        llm.fn("entity_labels", "Wikidata labels for up to 50 QIDs.", {"ids": {"type": "array", "items": S}}),
        llm.fn("inspect_entity", "Wikidata facts for one item (instance-of, kind, inception/dissolution, enwiki).", {"entity_id": S}),
        llm.fn("get_context", "Wider source context for one unit_id.", {"unit_id": S}),
        llm.fn("wikipedia_at", "English Wikipedia page as it was on a date (YYYY-MM-DD).", {"title": S, "date": S}),
    ]

    def execute(name: str, args: dict[str, Any]) -> Any:
        if name == "run_sql":
            return sql_tool(con, args["query"])
        if name == "entity_labels":
            return ev.wd.labels([str(i).upper() for i in args["ids"][:50]])
        if name == "inspect_entity":
            q = str(args["entity_id"]).upper()
            ev.facts([q])
            return ev.card(q)
        if name == "get_context":
            return cases.wide_context(dataset, args["unit_id"])
        if name == "wikipedia_at":
            return ev.wikipedia_at(args["title"], f"{args['date'][:10]}T23:59:59Z")
        return {"error": f"unknown tool {name}"}

    print("label table ready", flush=True)
    res = llm.loop(openai_client(), run_id=f"B3:{dataset}", step="baseline3", system=system,
                   user="Begin the audit. Use your tools, then return the JSON report.", tools=tools, execute=execute, schema=SCHEMA,
                   max_tools=B3_MAX_TOOLS, max_calls=B3_MAX_CALLS, max_output=16000, reserve_usd=0.3)
    ev.save()
    res |= {"dataset": dataset, "prompt_sha": stable_hash(system), "keys": keys}
    append_jsonl(OUT / "runs" / "baseline3.jsonl", res)
    print(dataset, "tool_calls", res["tool_calls"], "cost", res["cost_usd"], "total", total_spent(), "error", res["error"])


# --------------------------------------------------------------------------------------------
# B4
# --------------------------------------------------------------------------------------------

def b4_input(dataset: str, top: int = 25) -> dict[str, Any]:
    keys = load_json(KEYS_PATH)[dataset]
    ranks = pd.read_parquet(OUT / "rankings_heldout.parquet")
    ranks = ranks[ranks.dataset == dataset]
    chosen = list(dict.fromkeys(ranks.nsmallest(top, "rank_composite").key.tolist() + keys["check_keys"] + keys["disagreement_keys"]))
    evidence = {e["key"]: e for e in read_jsonl(OUT / "case_evidence.jsonl") if e["dataset"] == dataset}
    diagnoses = {}
    sample = pd.read_csv(OUT / "verification_sample.csv")
    case_key = dict(zip(sample.case_id, sample.key, strict=True))
    for r in read_jsonl(OUT / "runs" / "method_c.method_c_sample.jsonl"):
        if r.get("dataset") == dataset and r.get("final"):
            diagnoses[case_key[r["case_id"]]] = {k: r["final"][k] for k in ("category", "subtype", "explanation", "questionable_units")}
    groups = []
    for key in chosen:
        rk = ranks[ranks.key == key]
        item: dict[str, Any] = {"key": key}
        if len(rk):
            r = rk.iloc[0]
            item |= {"composite_rank": int(r.rank_composite), "units": int(r.units), "answers": int(r.answers), "minority_units": int(r.minority_units),
                     "min_side_families": int(r.min_side_families),
                     "detectors": [d for d in ("A1_same_container", "A2_identical_context", "A3_convention_split", "B_context_similar") if bool(r[d])]}
        if key in evidence:
            e = evidence[key]
            item |= {"answer_counts": e["answer_counts"], "families_per_answer": e["families_per_answer"], "relation_top2": e["relation_top2"],
                     "answer_cards": [{k: c.get(k) for k in ("id", "label", "description", "kind")} for c in e["answer_cards"]][:6],
                     "examples": [{k: m[k] for k in ("unit_id", "reference_answer", "role", "context")} for m in e["members_shown"][:6]],
                     "gold_title_history": e["gold_title_history"][:6]}
        else:
            pop = cases.population_summary(dataset, key)
            item |= {"population": pop}
        if key in diagnoses:
            item["llm_diagnosis"] = diagnoses[key]
        groups.append(item)
    return {"keys": keys, "groups": groups}


def b4(dataset: str) -> None:
    data = b4_input(dataset)
    system = (PROMPTS / "report_b4_v1.txt").read_text().format(dataset=dataset, check_keys=json.dumps(data["keys"]["check_keys"], ensure_ascii=False),
                                                                disagreement_keys=json.dumps(data["keys"]["disagreement_keys"], ensure_ascii=False))
    user = "Input (JSON):\n" + json.dumps(data["groups"], ensure_ascii=False, indent=1)
    res = llm.loop(openai_client(), run_id=f"B4:{dataset}", step="baseline4", system=system, user=user, tools=[], execute=lambda n, a: None,
                   schema=SCHEMA, max_tools=0, max_calls=1, max_output=16000, reserve_usd=1.0)
    res |= {"dataset": dataset, "prompt_sha": stable_hash(system), "input_sha": stable_hash(data), "n_groups": len(data["groups"])}
    append_jsonl(OUT / "runs" / "baseline4.jsonl", res)
    print(dataset, "cost", res["cost_usd"], "total", total_spent(), "error", res["error"])


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "keys":
        choose_keys()
    elif mode == "b3":
        b3(sys.argv[2])
    elif mode == "b4":
        b4(sys.argv[2])
