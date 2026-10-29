"""Tool-using LLM agent for linking (B1), autonomous population repair (B2) and boundary judgment (B3).

Agent-side module: it reads only data/corpus (occurrences, source context, frozen initial links) and
task files produced by select_samples.py, which contain occurrence ids and, for B3, the seed's
proposed target. It never opens data/gold (``assert_no_gold_path`` guards every read).

Usage:
  python -I src/agent.py dry-run <tasks.jsonl>
  python -I src/agent.py run <tasks.jsonl> [--limit N] [--max-usd X]
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters import adapter_for  # noqa: E402
from common import (  # noqa: E402
    CORPUS, LEDGER, MODEL_CONFIG, OUT, ROOT, Wikidata, append_jsonl, assert_no_gold_path, conservative_key,
    price_usd, read_jsonl, stable_hash, total_spent,
)

PROMPTS = ROOT / "prompts"
TASK_CONFIG = {
    "link": {"prompt": "link_v1.txt", "max_tools": 8, "max_calls": 10, "max_output": 6000},
    "repair": {"prompt": "repair_v1.txt", "max_tools": 16, "max_calls": 18, "max_output": 12000},
    "boundary": {"prompt": "boundary_v1.txt", "max_tools": 12, "max_calls": 14, "max_output": 12000},
}
BUDGET_CAP_USD = float(MODEL_CONFIG.get("budget_usd_total", 20.0))

TOOL_SEARCH = {"type": "function", "name": "search_wikidata", "strict": True,
               "description": "Search Wikidata items by English label/alias and full text. Returns id, label, description.",
               "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}},
                              "required": ["query", "limit"], "additionalProperties": False}}
TOOL_INSPECT = {"type": "function", "name": "inspect_entity", "strict": True,
                "description": "Fetch a Wikidata item's label, description, aliases, English Wikipedia title and key properties.",
                "parameters": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"], "additionalProperties": False}}
TOOL_CONTEXT = {"type": "function", "name": "get_occurrence_context", "strict": True,
                "description": "Full source context for one occurrence id (table: headers, row, neighbouring rows, column values; text: surrounding sentences, document excerpt, other mentions).",
                "parameters": {"type": "object", "properties": {"occurrence_id": {"type": "string"}}, "required": ["occurrence_id"], "additionalProperties": False}}
TOOL_FIND = {"type": "function", "name": "find_occurrences", "strict": True,
             "description": "Find other occurrences in the linked corpus whose surface text contains the query (case-insensitive). Returns ids, current links and short context.",
             "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"], "additionalProperties": False}}

LINK_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"decision": {"type": "string", "enum": ["link", "nil", "defer"]}, "entity_id": {"type": ["string", "null"]},
                              "evidence": {"type": "string"}, "what_would_resolve": {"type": "string"},
                              "self_reported_confidence": {"type": "string", "enum": ["low", "medium", "high"]}},
               "required": ["decision", "entity_id", "evidence", "what_would_resolve", "self_reported_confidence"]}
REPAIR_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["groups", "summary"],
                 "properties": {"summary": {"type": "string"}, "groups": {"type": "array", "items": {
                     "type": "object", "additionalProperties": False,
                     "required": ["label", "context_rule", "occurrence_ids", "action", "entity_id", "evidence"],
                     "properties": {"label": {"type": "string"}, "context_rule": {"type": "string"},
                                    "occurrence_ids": {"type": "array", "items": {"type": "string"}},
                                    "action": {"type": "string", "enum": ["keep", "relink", "nil", "defer"]},
                                    "entity_id": {"type": ["string", "null"]}, "evidence": {"type": "string"}}}}}}
BOUNDARY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["boundary_rule", "decisions"],
                   "properties": {"boundary_rule": {"type": "string"}, "decisions": {"type": "array", "items": {
                       "type": "object", "additionalProperties": False, "required": ["occurrence_id", "decision", "reason", "evidence_needed"],
                       "properties": {"occurrence_id": {"type": "string"}, "decision": {"type": "string", "enum": ["INCLUDE", "EXCLUDE", "DEFER"]},
                                      "reason": {"type": "string"}, "evidence_needed": {"type": "string"}}}}}}
SCHEMAS = {"link": LINK_SCHEMA, "repair": REPAIR_SCHEMA, "boundary": BOUNDARY_SCHEMA}
TOOLS = {"link": [TOOL_SEARCH, TOOL_INSPECT], "repair": [TOOL_SEARCH, TOOL_INSPECT, TOOL_CONTEXT, TOOL_FIND],
         "boundary": [TOOL_SEARCH, TOOL_INSPECT, TOOL_CONTEXT]}


class Corpus:
    """Agent-visible view of one dataset: occurrences, source context and the frozen initial links."""

    def __init__(self, dataset: str, linker: str | None):
        occ_path = CORPUS / dataset / "occurrences.parquet"
        assert_no_gold_path(occ_path)
        self.dataset = dataset
        self.occ = pd.read_parquet(occ_path).set_index("occ_id", drop=False)
        self.adapter = adapter_for(dataset)
        self.links: dict[str, str | None] = {}
        if linker:
            path = CORPUS / dataset / f"initial_links_{linker}.parquet"
            assert_no_gold_path(path)
            frame = pd.read_parquet(path)
            self.links = {o: (q if isinstance(q, str) and q else None) for o, q in zip(frame.occ_id, frame.initial_qid, strict=True)}
        self._linked_keys = self.occ.loc[self.occ.occ_id.isin(self.links)].cons_key if self.links else None

    def row(self, occ_id: str) -> Any:
        return self.occ.loc[occ_id]

    def context(self, occ_id: str, detail: str) -> dict[str, Any]:
        return self.adapter.render(self.row(occ_id), detail)

    def find(self, query: str, wd: Wikidata, limit: int = 15) -> list[dict[str, Any]]:
        if self._linked_keys is None:
            return []
        key = conservative_key(query)
        hits = self._linked_keys[self._linked_keys.str.contains(key, regex=False)].index[:limit] if key else []
        labels = wd.labels([q for h in hits if (q := self.links.get(h))])
        return [{"occurrence_id": h, "mention": self.row(h).mention, "current_link": self.links.get(h) or "NIL",
                 "current_label": labels.get(self.links.get(h) or "", None), "context": self.context(h, "compact")} for h in hits]


def _link_card(wd: Wikidata, entity: str | None) -> dict[str, Any]:
    if not entity:
        return {"entity_id": "NIL"}
    record = wd.inspect(entity)
    return {"entity_id": entity, "label": record.get("label"), "description": record.get("description")}


def build_payload(task: dict[str, Any], corpus: Corpus, wd: Wikidata) -> dict[str, Any]:
    kind = task["task"]
    if kind == "link":
        occ_id = task["occ_ids"][0]
        return {"occurrence_id": occ_id, "mention": corpus.row(occ_id).mention, "source_context": corpus.context(occ_id, "full"),
                "initial_search": wd.search(corpus.row(occ_id).mention, 8) if corpus.row(occ_id).mention.strip() else []}
    cards: dict[str, dict[str, Any]] = {}

    def card(entity: str | None) -> dict[str, Any]:
        k = entity or "NIL"
        if k not in cards:
            cards[k] = _link_card(wd, entity)
        return cards[k]

    def item(occ_id: str) -> dict[str, Any]:
        current = corpus.links.get(occ_id)
        card(current)
        return {"occurrence_id": occ_id, "current_link": current or "NIL", "context": corpus.context(occ_id, "compact")}

    if kind == "repair":
        return {"mention_population": task["population_key"], "occurrences": [item(o) for o in task["occ_ids"]],
                "current_link_details": list(cards.values())}
    seed = task["seed_occ_id"]
    target = task["proposed_target"]
    return {"seed": {"occurrence_id": seed, "context": corpus.context(seed, "full"), "old_link": card(corpus.links.get(seed)),
                     "proposed_target": _link_card(wd, target)},
            "population": [item(o) for o in task["occ_ids"] if o != seed], "current_link_details": list(cards.values())}


def _execute_tool(name: str, args: dict[str, Any], corpus: Corpus, wd: Wikidata, allowed: set[str]) -> Any:
    if name == "search_wikidata":
        result = wd.search(args.get("query", ""), args.get("limit", 8))
        allowed.update(r["id"] for r in result)
        return result
    if name == "inspect_entity":
        result = wd.inspect(args.get("entity_id", ""))
        if result.get("exists"):
            allowed.add(result["id"])
        return result
    if name == "get_occurrence_context":
        occ_id = args.get("occurrence_id", "")
        if occ_id not in corpus.occ.index:
            return {"error": "unknown occurrence id"}
        return corpus.context(occ_id, "full")
    if name == "find_occurrences":
        result = corpus.find(args.get("query", ""), wd)
        allowed.update(r["current_link"] for r in result if r["current_link"] != "NIL")
        return result
    return {"error": f"unknown tool {name}"}


def run_task(client: Any, task: dict[str, Any], corpus: Corpus, wd: Wikidata) -> dict[str, Any]:
    cfg = TASK_CONFIG[task["task"]]
    system = (PROMPTS / cfg["prompt"]).read_text().format(max_tools=cfg["max_tools"])
    payload = build_payload(task, corpus, wd)
    allowed = {r["id"] for r in payload.get("initial_search", [])} | {q for o in task["occ_ids"] if (q := corpus.links.get(o))}
    if task.get("proposed_target"):
        allowed.add(task["proposed_target"])
    started = time.monotonic()
    usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    trace: list[dict[str, Any]] = []
    next_input: Any = [{"role": "system", "content": system},
                       {"role": "user", "content": "Input (JSON):\n" + json.dumps(payload, ensure_ascii=False, indent=1)}]
    try:
        final, error, model, tool_calls = _loop(client, task, cfg, next_input, corpus, wd, allowed, usage, trace)
    except Exception as exc:  # keep the usage already billed
        final, error, model = None, f"{type(exc).__name__}: {exc}", None
        tool_calls = len(trace)
    return {"task_id": task["task_id"], "task": task["task"], "dataset": task["dataset"], "final": final, "error": error,
            "allowed_qids": sorted(a for a in allowed if isinstance(a, str)), "tool_calls": tool_calls, "trace": trace, "resolved_model": model,
            "usage": usage, "cost_usd": round(price_usd(usage), 6), "latency_s": round(time.monotonic() - started, 2),
            "prompt_file": cfg["prompt"], "prompt_sha": stable_hash(system), "payload_sha": stable_hash(payload),
            "config": {k: v for k, v in cfg.items() if k != "prompt"} | {"model": MODEL_CONFIG["model"], "reasoning_effort": MODEL_CONFIG["reasoning_effort"]},
            "finished_at": datetime.now(UTC).isoformat()}


def _loop(client: Any, task: dict[str, Any], cfg: dict[str, Any], next_input: Any, corpus: Corpus, wd: Wikidata,
          allowed: set[str], usage: dict[str, int], trace: list[dict[str, Any]]) -> tuple[Any, str | None, str | None, int]:
    tool_calls, previous, final, error, model = 0, None, None, None, None
    for call in range(cfg["max_calls"]):
        exhausted = tool_calls >= cfg["max_tools"] or call == cfg["max_calls"] - 1
        response = client.responses.create(
            model=MODEL_CONFIG["model"], input=next_input, previous_response_id=previous, tools=TOOLS[task["task"]],
            tool_choice="none" if exhausted else "auto", reasoning={"effort": MODEL_CONFIG["reasoning_effort"]},
            max_output_tokens=cfg["max_output"],
            text={"format": {"type": "json_schema", "name": f"{task['task']}_result", "schema": SCHEMAS[task["task"]], "strict": True}})
        u = response.usage
        usage["input_tokens"] += u.input_tokens
        usage["cached_input_tokens"] += getattr(u.input_tokens_details, "cached_tokens", 0) or 0
        usage["output_tokens"] += u.output_tokens
        usage["reasoning_tokens"] += getattr(u.output_tokens_details, "reasoning_tokens", 0) or 0
        previous, model = response.id, getattr(response, "model", None)
        calls = [o for o in response.output if getattr(o, "type", "") == "function_call"]
        if not calls:
            try:
                final = json.loads(response.output_text)
            except (json.JSONDecodeError, TypeError) as exc:
                error = f"unparseable final output: {exc}; status={getattr(response, 'status', None)}"
            break
        outputs = []
        for fc in calls:
            args = json.loads(fc.arguments or "{}")
            result = {"error": "tool budget exhausted; answer now"} if tool_calls >= cfg["max_tools"] else _execute_tool(fc.name, args, corpus, wd, allowed)
            tool_calls += 1
            trace.append({"tool": fc.name, "args": args, "result_digest": json.dumps(result, ensure_ascii=False)[:600]})
            outputs.append({"type": "function_call_output", "call_id": fc.call_id, "output": json.dumps(result, ensure_ascii=False)})
        next_input = outputs
    return final, error, model, tool_calls


def _outputs_path(tasks_path: Path) -> Path:
    return OUT / "runs" / f"{tasks_path.stem}.outputs.jsonl"


def dry_run(tasks_path: Path) -> dict[str, Any]:
    import tiktoken

    assert_no_gold_path(tasks_path)
    tasks = read_jsonl(tasks_path)
    enc = tiktoken.get_encoding("o200k_base")
    wd = Wikidata()
    corpora: dict[tuple[str, str | None], Corpus] = {}
    per_kind: dict[str, list[int]] = {}
    for task in tasks:
        key = (task["dataset"], task.get("linker"))
        corpus = corpora.setdefault(key, Corpus(*key))
        payload = build_payload(task, corpus, wd)
        system = (PROMPTS / TASK_CONFIG[task["task"]]["prompt"]).read_text()
        per_kind.setdefault(task["task"], []).append(len(enc.encode(system + json.dumps(payload, ensure_ascii=False, indent=1))))
    return {"tasks": len(tasks), "initial_prompt_tokens": {k: {"n": len(v), "mean": round(sum(v) / len(v)), "max": max(v)} for k, v in per_kind.items()}}


def run(tasks_path: Path, limit: int | None, max_usd: float | None, workers: int = 5) -> dict[str, Any]:
    from openai import OpenAI

    sys.path.insert(0, str(ROOT.parents[1] / "backend"))
    from app.core.config import get_settings  # reuse the backend's key loading (OPENAI_API_KEY / OPEN_API_KEY)

    assert_no_gold_path(tasks_path)
    key = get_settings().openai_api_key or type(get_settings())(_env_file=str(ROOT.parents[1] / "backend" / ".env")).openai_api_key
    if not key:
        raise SystemExit("Blocked: no OpenAI API key configured")
    client = OpenAI(api_key=key, timeout=300, max_retries=2)
    wd = Wikidata()
    out_path = _outputs_path(tasks_path)
    done = {r["task_id"] for r in read_jsonl(out_path) if r.get("final") or str(r.get("error") or "").startswith("unparseable")}
    tasks = [t for t in read_jsonl(tasks_path) if t["task_id"] not in done][: limit or None]
    cap = min(BUDGET_CAP_USD, max_usd + total_spent()) if max_usd is not None else BUDGET_CAP_USD
    reserve = {"link": 0.08, "repair": 0.6, "boundary": 0.5}
    lock = threading.Lock()
    state = {"spent": total_spent(), "inflight": 0.0, "stopped": False, "ran": 0}
    corpora: dict[tuple[str, str | None], Corpus] = {}
    for t in tasks:
        k = (t["dataset"], t.get("linker"))
        if k not in corpora:
            corpora[k] = Corpus(*k)

    def work(task: dict[str, Any]) -> None:
        r = reserve[task["task"]]
        with lock:
            if state["stopped"] or state["spent"] + state["inflight"] + r > cap:
                state["stopped"] = True
                return
            state["inflight"] += r
        try:
            result = run_task(client, task, corpora[(task["dataset"], task.get("linker"))], wd)
        except Exception as exc:  # API failure: logged, retried on the next invocation
            result = {"task_id": task["task_id"], "task": task["task"], "dataset": task["dataset"], "final": None,
                      "error": f"{type(exc).__name__}: {exc}", "cost_usd": 0.0, "usage": {}}
        with lock:
            state["inflight"] -= r
            state["spent"] += result.get("cost_usd", 0.0)
            state["ran"] += 1
            append_jsonl(out_path, result)
            append_jsonl(LEDGER, {"task_id": task["task_id"], "tasks_file": tasks_path.name, "cost_usd": result.get("cost_usd", 0.0),
                                  "usage": result.get("usage"), "model": result.get("resolved_model"), "at": datetime.now(UTC).isoformat()})
            print(f"[{state['ran']}/{len(tasks)}] {task['task_id']} ${result.get('cost_usd', 0):.3f} total ${state['spent']:.2f} {result.get('error') or ''}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, tasks))
    return {"ran": state["ran"], "spent_total": round(state["spent"], 4), "stopped_by_budget": state["stopped"], "cap": cap}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["dry-run", "run"])
    parser.add_argument("tasks", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-usd", type=float)
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(dry_run(args.tasks) if args.command == "dry-run" else run(args.tasks, args.limit, args.max_usd, args.workers), indent=1))
