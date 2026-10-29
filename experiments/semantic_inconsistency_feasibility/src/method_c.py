"""Method C: LLM-assisted anomaly diagnosis of candidate groups (paid; bounded tools and budget).

Input per case: the group's members (context + reference answer) and entity cards for the answers.
Tools: inspect_entity, search_wikidata, get_context, wikipedia_at (historical revision),
wikipedia_now, population (all occurrences of the mention, grouped by answer and role).

Usage:
  python -I src/method_c.py dry-run outputs/verification_sample.csv
  python -I src/method_c.py run outputs/verification_sample.csv [--limit N] [--workers 4]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cases
import llm
from evidence import Evidence
from fcommon import (
    MODEL_CONFIG,
    OUT,
    PROMPTS,
    append_jsonl,
    openai_client,
    read_jsonl,
    stable_hash,
    total_spent,
)

PROMPT = PROMPTS / "method_c_v1.txt"
MAX_TOOLS, MAX_CALLS, MAX_OUTPUT = 8, 10, 6000
MAX_MEMBERS = 12
CATEGORIES = ["T1_contextual_variation", "T2_convention_disagreement", "T3_apparent_label_error", "T4_kb_temporal_drift",
              "T5_duplicate_inconsistency", "T6_underdetermined"]
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["category", "subtype", "coherent_policy_explains", "questionable_units", "preferred_answer", "explanation", "evidence",
                 "abstain", "self_reported_strength"],
    "properties": {
        "category": {"type": "string", "enum": CATEGORIES},
        "subtype": {"type": "string", "description": "short label, e.g. country_vs_national_team, historical_vs_continuant, nil_vs_linked"},
        "coherent_policy_explains": {"type": "string", "enum": ["yes", "no", "unclear"]},
        "questionable_units": {"type": "array", "items": {"type": "string"}},
        "preferred_answer": {"type": ["string", "null"], "description": "QID or NIL that the questionable units should carry, if any"},
        "explanation": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
        "abstain": {"type": "boolean"},
        "self_reported_strength": {"type": "string", "enum": ["weak", "moderate", "strong"]},
    },
}
S = {"type": "string"}
TOOLS = [
    llm.fn("inspect_entity", "Wikidata facts for an item: label, description, instance-of, key relations, enwiki title, redirect.", {"entity_id": S}),
    llm.fn("search_wikidata", "Search Wikidata items by name.", {"query": S}),
    llm.fn("get_context", "Wider source context for one unit_id of this group (more text, or the full row and nearby rows).", {"unit_id": S}),
    llm.fn("wikipedia_at", "English Wikipedia page as it was on a date (YYYY-MM-DD): shows whether it was a redirect then.", {"title": S, "date": S}),
    llm.fn("wikipedia_now", "Where an English Wikipedia title resolves today and its Wikidata item.", {"title": S}),
    llm.fn("population", "All occurrences of this mention in the dataset, grouped by reference answer and role.", {"unit_id": S}),
]


def members(dataset: str, unit_ids: list[str]) -> list[str]:
    """Up to MAX_MEMBERS units, balanced across answers (deterministic order)."""
    frame = cases.units(dataset).loc[sorted(unit_ids)]
    groups = [g.unit_id.tolist() for _, g in frame.groupby("answer", sort=True)]
    per = max(1, math.ceil(MAX_MEMBERS / max(1, len(groups))))
    chosen = [u for g in groups for u in g[:per]]
    return chosen[:MAX_MEMBERS]


def packet(row: Any, ev: Evidence) -> dict[str, Any]:
    ids = members(row.dataset, json.loads(row.unit_ids))
    answers = sorted({a for u in ids for a in cases.units(row.dataset).loc[u].answer.split("|")})
    ev.facts([a for a in answers if a != "NIL"])
    return {"dataset": row.dataset, "mention": row.mention, "group_size": int(row.n_units),
            "members_shown": [cases.member(row.dataset, u) for u in ids], "answer_cards": [ev.card(a) for a in answers]}


def executor(row: Any, ev: Evidence) -> Any:
    allowed = set(json.loads(row.unit_ids))

    def run(name: str, args: dict[str, Any]) -> Any:
        if name == "inspect_entity":
            q = str(args["entity_id"]).strip().upper()
            ev.facts([q])
            card = ev.card(q)
            claims = (ev.store.get(q) or {}).get("claims", {})
            linked = sorted({v for p in ("P1365", "P1366", "P155", "P156", "P361", "P279", "P131", "P17", "P641", "P118") for v in claims.get(p, []) if v.startswith("Q")})[:30]
            names = ev.wd.labels(linked) if linked else {}
            card["relations"] = {p: [f"{names.get(v, v)} [{v}]" for v in claims.get(p, [])[:6]] for p in ("P1365", "P1366", "P155", "P156", "P361", "P279", "P131", "P17", "P641", "P118", "P576", "P571") if claims.get(p)}
            return card
        if name == "search_wikidata":
            return ev.wd.search(args["query"], 8)
        if name == "get_context":
            if args["unit_id"] not in allowed:
                return {"error": "unit_id not in this group"}
            return cases.wide_context(row.dataset, args["unit_id"])
        if name == "wikipedia_at":
            return ev.wikipedia_at(args["title"], f"{args['date'][:10]}T23:59:59Z")
        if name == "wikipedia_now":
            return ev.wikipedia_now(args["title"])
        if name == "population":
            return cases.population_summary(row.dataset, cases.units(row.dataset).loc[next(iter(allowed))].key)
        return {"error": f"unknown tool {name}"}

    return run


def _out(sample: Path) -> Path:
    return OUT / "runs" / f"method_c.{sample.stem}.jsonl"


def dry_run(sample: Path) -> None:
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    frame = pd.read_csv(sample)
    ev = Evidence()
    system = PROMPT.read_text().format(max_tools=MAX_TOOLS)
    sizes = [len(enc.encode(system + json.dumps(packet(r, ev), ensure_ascii=False))) for r in frame.itertuples()]
    ev.save()
    # Assumption from Phase 1/2 traces: ~5 requests per case, prefix cached after the first,
    # ~1.5k tokens of tool output per request, ~2.5k output (incl. reasoning) per case.
    p = MODEL_CONFIG["prices_per_million_usd"]
    est = sum((s * p["cache_write_input"] + 4 * (s + 3000) * p["cached_input"] + 6000 * p["cache_write_input"] + 2500 * p["output"]) / 1e6 for s in sizes)
    print(json.dumps({"cases": len(sizes), "mean_initial_tokens": round(sum(sizes) / len(sizes)), "estimated_usd": round(est, 2), "spent_so_far": total_spent()}))


def run(sample: Path, limit: int | None, workers: int) -> None:
    frame = pd.read_csv(sample)
    out = _out(sample)
    done = {r["case_id"] for r in read_jsonl(out) if r.get("final")}
    todo = [r for r in frame.itertuples() if r.case_id not in done][: limit or None]
    client = openai_client()
    ev = Evidence()
    system = PROMPT.read_text().format(max_tools=MAX_TOOLS)

    def work(row: Any) -> None:
        pk = packet(row, ev)
        try:
            res = llm.loop(client, run_id=f"C:{row.case_id}", step="method_c", system=system,
                           user="Group to audit (JSON):\n" + json.dumps(pk, ensure_ascii=False, indent=1), tools=TOOLS,
                           execute=executor(row, ev), schema=SCHEMA, max_tools=MAX_TOOLS, max_calls=MAX_CALLS, max_output=MAX_OUTPUT, reserve_usd=0.3)
        except llm.BudgetExceeded as exc:
            print("stopped:", exc)
            return
        res |= {"case_id": row.case_id, "dataset": row.dataset, "prompt_sha": stable_hash(system), "packet_sha": stable_hash(pk),
                "members_shown": [m["unit_id"] for m in pk["members_shown"]]}
        append_jsonl(out, res)
        print(row.case_id, (res["final"] or {}).get("category"), res["cost_usd"], "total", total_spent(), flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, todo))
    ev.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["dry-run", "run"])
    parser.add_argument("sample", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=4)
    a = parser.parse_args()
    dry_run(a.sample) if a.mode == "dry-run" else run(a.sample, a.limit, a.workers)
