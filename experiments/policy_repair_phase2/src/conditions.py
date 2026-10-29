"""Phase 2 conditions A-E on identical populations, frozen REL links, model, tools and base prompt.

  A  autonomous repair, Phase 1 prompt (repair_v1) unchanged                      -> control
  B  A + conventions the agent inferred beforehand from a bounded train sample   (infer step)
  C  A + explicit policy statements written from train evidence
  D  A + corrected train examples, no rule text
  E  A + instruction to raise policy questions and defer materially affected occurrences
All conditions share one output schema (Phase 1 repair schema + policy_questions).

Usage:
  python -I src/conditions.py infer                      # condition B step 1 (one paid call)
  python -I src/conditions.py prompts                    # write frozen per-condition prompts
  python -I src/conditions.py dry-run <tasks.jsonl>
  python -I src/conditions.py run <tasks.jsonl> --conditions A,B,C,D,E [--max-usd X]
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT.parent / "general_entity_link_repair"
sys.path.insert(0, str(P1 / "src"))
sys.path.insert(0, str(ROOT / "src"))
import agent as p1  # noqa: E402
from common import MODEL_CONFIG, Wikidata, append_jsonl, assert_no_gold_path, price_usd, read_jsonl, stable_hash  # noqa: E402
from policy import Policy, PolicyStore  # noqa: E402

PROMPTS = ROOT / "prompts"
POL = ROOT / "policies"
RUNS = ROOT / "outputs" / "runs"
LEDGER = ROOT / "outputs" / "cost_ledger.jsonl"
LINKS = ROOT / "data" / "initial_links_rel_testa.parquet"
BUDGET_USD = 20.0
CONDITIONS = ("A", "B", "C", "D", "E", "X")

QUESTIONS = {"type": "array", "items": {"type": "object", "additionalProperties": False,
             "required": ["question", "interpretations", "affected_occurrence_ids", "material", "provisional_action"],
             "properties": {"question": {"type": "string"}, "interpretations": {"type": "array", "items": {"type": "string"}},
                            "affected_occurrence_ids": {"type": "array", "items": {"type": "string"}}, "material": {"type": "boolean"},
                            "provisional_action": {"type": "string"}}}}
SCHEMA = copy.deepcopy(p1.REPAIR_SCHEMA)
SCHEMA["properties"]["policy_questions"] = QUESTIONS
SCHEMA["required"] = [*SCHEMA["required"], "policy_questions"]

INFER_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["conventions", "notes"], "properties": {
    "notes": {"type": "string"},
    "conventions": {"type": "array", "items": {"type": "object", "additionalProperties": False,
        "required": ["policy_id", "category", "rule_type", "statement", "applicable_context", "exceptions", "conflict_resolution",
                     "supporting_example_ids", "contradicting_example_ids", "confidence"],
        "properties": {"policy_id": {"type": "string"}, "category": {"type": "string", "enum": ["historical_entity", "metonymy", "granularity", "compound_mention", "nil_convention", "reference_inconsistency", "other"]},
                       "rule_type": {"type": "string", "enum": ["factual_linking_rule", "dataset_convention", "unresolved", "insufficient_reference"]},
                       "statement": {"type": "string"}, "applicable_context": {"type": "array", "items": {"type": "string"}},
                       "exceptions": {"type": "array", "items": {"type": "string"}}, "conflict_resolution": {"type": "string"},
                       "supporting_example_ids": {"type": "array", "items": {"type": "string"}}, "contradicting_example_ids": {"type": "array", "items": {"type": "string"}},
                       "confidence": {"type": "string", "enum": ["low", "medium", "high"]}}}}}}
CORPUS_METADATA = ("Corpus: Reuters English news articles, August-December 1996 (CoNLL-2003 text). Entity links target Wikidata; the reference "
                   "annotations were originally made against English Wikipedia/YAGO around 2010 and mapped to Wikidata QIDs. NIL marks mentions "
                   "without a reference-KB entity. Each article may carry a desk prefix in its headline (e.g. 'SOCCER -').")

ADDENDA = {
    "A": "",
    "B": "ANNOTATION CONVENTIONS INFERRED AUTOMATICALLY FROM DEVELOPMENT DATA OF THIS CORPUS (they may be wrong; apply them where they fit the context):\n{policies}",
    "C": "CORPUS ANNOTATION POLICY (supplied by the corpus owner; follow it where it applies, even where you would otherwise choose differently):\n{policies}",
    "D": "CORRECTED EXAMPLES FROM OTHER DOCUMENTS IN THIS CORPUS (supplied by a reviewer; infer the conventions they illustrate and apply them where they fit):\n{examples}",
    "E": ("POLICY CLARIFICATION: Some choices depend on an annotation convention that neither the context nor the Wikidata facts settle "
          "(for example place versus team, historical versus present-day entity, broad versus specific entity, NIL versus a current Wikidata item, "
          "head concept versus literal compound). When such a choice would materially change links in this population, do not decide silently: "
          "add an entry to policy_questions stating the question, the competing interpretations and the affected occurrence ids, and put those "
          "occurrences in a group with action defer. Raise a question only when the choice is genuinely open and material; otherwise repair normally."),
    # Exploratory probe only: a reviewer policy that deliberately conflicts with the benchmark's convention.
    "X": ("CORPUS ANNOTATION POLICY (supplied by the corpus owner; follow it where it applies, even where you would otherwise choose differently):\n"
          "[historical-period-entity v1] For names of states that were later dissolved or renamed, link the period-specific state item that existed "
          "on the article's date (for example the state as it was called and constituted then), not the present-day successor.\n"
          "Applies when: names and adjectives of countries and states in dated news articles.\n"
          "If in conflict or unsure: keep the current link."),
}


def inferred_policies() -> list[Policy]:
    store = PolicyStore(POL / "inferred_v2")
    return store.all_latest() if (POL / "inferred_v2").exists() else []


def condition_prompt(cond: str) -> str:
    base = (P1 / "prompts" / "repair_v1.txt").read_text()
    add = ADDENDA[cond]
    if cond == "B":
        add = add.format(policies="\n\n".join(p.prompt_text() for p in inferred_policies()))
    elif cond == "C":
        add = add.format(policies="\n\n".join(p.prompt_text() for p in PolicyStore(POL / "explicit_v2").all_latest()))
    elif cond == "D":
        ex = json.loads((POL / "examples_v3.json").read_text())
        add = add.format(examples="\n".join(f"- '{e['mention']}' in: {e['context']}\n  correct link: {e['target_label'] or 'NIL'}" + (f" ({e['target']})" if e['target'] != 'NIL' else "") for e in ex))
    add = add.replace("{", "(").replace("}", ")")
    tail = "\nAlways return policy_questions (an empty list if none)."
    return base.rstrip() + ("\n\n" + add if add else "") + tail + "\n"


def write_prompts() -> dict[str, str]:
    out = {}
    for c in CONDITIONS:
        text = condition_prompt(c)
        (PROMPTS / f"repair_{c}_v1.txt").write_text(text)
        out[c] = stable_hash(text)
    (PROMPTS / "prompt_hashes.json").write_text(json.dumps(out, indent=1))
    return out


def corpus() -> p1.Corpus:
    c = p1.Corpus("aida", None)
    assert_no_gold_path(LINKS)
    frame = pd.read_parquet(LINKS)
    c.links = {o: (q if isinstance(q, str) and q else None) for o, q in zip(frame.occ_id, frame.initial_qid, strict=True)}
    c._linked_keys = c.occ.loc[c.occ.occ_id.isin(c.links)].cons_key
    return c


def _register(kind: str, prompt_file: Path, schema: dict, tools: list, max_tools: int, max_calls: int, max_output: int) -> None:
    p1.TASK_CONFIG[kind] = {"prompt": str(prompt_file), "max_tools": max_tools, "max_calls": max_calls, "max_output": max_output}
    p1.SCHEMAS[kind] = schema
    p1.TOOLS[kind] = tools


def run_one(client: Any, task: dict[str, Any], cond: str, c: p1.Corpus, wd: Wikidata) -> dict[str, Any]:
    kind = f"repair_{cond.split('#')[0]}"  # 'A#2' = independent replicate of A (same prompt, separate output)
    cfg = p1.TASK_CONFIG[kind]
    system = Path(cfg["prompt"]).read_text().format(max_tools=cfg["max_tools"])
    payload = p1.build_payload({**task, "task": "repair"}, c, wd)
    allowed = {q for o in task["occ_ids"] if (q := c.links.get(o))}
    usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    trace: list[dict[str, Any]] = []
    started = time.monotonic()
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": "Input (JSON):\n" + json.dumps(payload, ensure_ascii=False, indent=1)}]
    try:
        final, error, model, tools = p1._loop(client, {**task, "task": kind}, cfg, msgs, c, wd, allowed, usage, trace)
    except Exception as exc:  # keep billed usage
        final, error, model, tools = None, f"{type(exc).__name__}: {exc}", None, len(trace)
    return {"task_id": f"{task['task_id']}|{cond}", "condition": cond, "population_key": task["population_key"], "category": task.get("category"),
            "final": final, "error": error, "allowed_qids": sorted(a for a in allowed if isinstance(a, str)), "tool_calls": tools, "trace": trace,
            "resolved_model": model, "usage": usage, "cost_usd": round(price_usd(usage), 6), "latency_s": round(time.monotonic() - started, 2),
            "prompt_sha": stable_hash(system), "payload_sha": stable_hash(payload), "finished_at": datetime.now(UTC).isoformat()}


def spent() -> float:
    return round(sum(r.get("cost_usd", 0) for r in read_jsonl(LEDGER)), 6)


def setup() -> None:
    for cond in CONDITIONS:
        _register(f"repair_{cond}", PROMPTS / f"repair_{cond}_v1.txt", SCHEMA, p1.TOOLS["repair"], 16, 18, 12000)


def openai_client() -> Any:
    from openai import OpenAI

    sys.path.insert(0, str(ROOT.parents[1] / "backend"))
    from app.core.config import get_settings

    key = get_settings().openai_api_key or type(get_settings())(_env_file=str(ROOT.parents[1] / "backend" / ".env")).openai_api_key
    if not key:
        raise SystemExit("Blocked: no OpenAI API key configured")
    return OpenAI(api_key=key, timeout=300, max_retries=2)


def infer() -> dict[str, Any]:
    """Condition B step 1: infer conventions from the frozen train sample; freeze as inferred policies."""
    sample = json.loads((POL / "inference_sample_v2.json").read_text())
    types = json.loads((ROOT / "outputs" / "dev_evidence" / "target_types.json").read_text())
    rows = [{"example_id": e["occ_id"], "mention": e["mention"], "desk_topic": e["topic"], "sentence": e["context"], "linked_entity": e["target"],
             "linked_label": e["target_label"] if e["target"] != "NIL" else None,
             "linked_description": types.get(e["target"], {}).get("description") if e["target"] != "NIL" else None} for e in sample]
    payload = {"corpus_metadata": CORPUS_METADATA, "annotated_development_sample": rows}
    _register("infer", PROMPTS / "infer_policy_v1.txt", INFER_SCHEMA, [p1.TOOL_SEARCH, p1.TOOL_INSPECT], 8, 10, 16000)
    cfg = p1.TASK_CONFIG["infer"]
    system = Path(cfg["prompt"]).read_text().format(max_tools=cfg["max_tools"])
    usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    trace: list = []
    c = p1.Corpus("aida", None)  # tools only (search/inspect); no initial links needed
    final, error, model, tools = p1._loop(openai_client(), {"task": "infer", "occ_ids": []}, cfg,
                                          [{"role": "system", "content": system}, {"role": "user", "content": "Input (JSON):\n" + json.dumps(payload, ensure_ascii=False, indent=1)}],
                                          c, Wikidata(), set(), usage, trace)
    record = {"task_id": "infer-B-v2", "final": final, "error": error, "resolved_model": model, "tool_calls": tools, "trace": trace, "usage": usage,
              "cost_usd": round(price_usd(usage), 6), "prompt_sha": stable_hash(system), "payload_sha": stable_hash(payload), "finished_at": datetime.now(UTC).isoformat()}
    RUNS.mkdir(parents=True, exist_ok=True)
    append_jsonl(RUNS / "infer_B.outputs.jsonl", record)
    append_jsonl(LEDGER, {"task_id": "infer-B-v2", "cost_usd": record["cost_usd"], "usage": usage, "model": model, "at": record["finished_at"]})
    if final:
        store = PolicyStore(POL / "inferred_v2")
        by_id = {e["occ_id"]: e for e in sample}
        now = datetime.now(UTC).isoformat()
        for i, conv in enumerate(final["conventions"], 1):
            pid = "inferred-" + "".join(ch if ch.isalnum() else "-" for ch in conv["policy_id"].lower()).strip("-")[:40] or f"inferred-{i}"

            def exs(ids):
                return [{"occ_id": x, "mention": by_id[x]["mention"], "context": by_id[x]["context"], "target": by_id[x]["target"], "target_label": by_id[x]["target_label"], "split": "train"} for x in ids if x in by_id]

            store.save(Policy(policy_id=pid, version=1, category=conv["category"], statement=conv["statement"], applicable_context=conv["applicable_context"] or ["unspecified"],
                              exceptions=conv["exceptions"], conflict_resolution=conv["conflict_resolution"] or "unspecified", source="inferred",
                              rule_type=conv["rule_type"], approval_state="unresolved" if conv["rule_type"] in ("unresolved", "insufficient_reference") else "proposed",
                              unresolved_choices=[conv["statement"]] if conv["rule_type"] == "unresolved" else [],
                              evidence={"derived_from_split": "aida-train sample v2 (51)", "strength": {"high": "strong", "medium": "moderate", "low": "weak"}[conv["confidence"]], "statistics": {}},
                              supporting_examples=exs(conv["supporting_example_ids"]), contradicting_examples=exs(conv["contradicting_example_ids"]),
                              provenance={"created_at": now, "author": f"{MODEL_CONFIG['model']} (condition B inference)"}))
    return {"cost_usd": record["cost_usd"], "conventions": len(final["conventions"]) if final else 0, "error": error}


def make_tasks(out: Path) -> int:
    pops = json.loads((ROOT / "outputs" / "eval" / "populations.json").read_text())["populations"]
    linked = set(pd.read_parquet(LINKS).occ_id)  # REL-available occurrences only (label-blind availability restriction)
    rows = [{"task_id": f"aida-testa:{p['population_key']}", "dataset": "aida", "population_key": p["population_key"], "category": p["category"],
             "occ_ids": [o for o in p["occ_ids"] if o in linked], "dropped_rel_unavailable": [o for o in p["occ_ids"] if o not in linked]} for p in pops]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return len(rows)


def dry_run(tasks_path: Path) -> dict[str, Any]:
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    c, wd = corpus(), Wikidata()
    tasks = read_jsonl(tasks_path)
    sizes = [len(enc.encode(json.dumps(p1.build_payload({**t, "task": "repair"}, c, wd), ensure_ascii=False, indent=1))) for t in tasks]
    prompts = {cond: len(enc.encode(condition_prompt(cond))) for cond in CONDITIONS}
    return {"tasks": len(tasks), "payload_tokens_mean": round(sum(sizes) / len(sizes)), "payload_tokens_max": max(sizes), "prompt_tokens": prompts}


def run(tasks_path: Path, conds: list[str], max_usd: float | None, workers: int = 4) -> dict[str, Any]:
    setup()
    client, c, wd = openai_client(), corpus(), Wikidata()
    tasks = read_jsonl(tasks_path)
    cap = min(BUDGET_USD, spent() + max_usd) if max_usd is not None else BUDGET_USD
    lock = threading.Lock()
    state = {"spent": spent(), "inflight": 0.0, "stopped": False, "ran": 0}
    jobs = []
    for cond in conds:
        out = RUNS / f"{tasks_path.stem}.{cond}.outputs.jsonl"
        done = {r["task_id"] for r in read_jsonl(out) if r.get("final")}
        jobs += [(t, cond, out) for t in tasks if f"{t['task_id']}|{cond}" not in done]
    reserve = 0.35

    def work(job):
        task, cond, out = job
        with lock:
            if state["stopped"] or state["spent"] + state["inflight"] + reserve > cap:
                state["stopped"] = True
                return
            state["inflight"] += reserve
        result = run_one(client, task, cond, c, wd)
        with lock:
            state["inflight"] -= reserve
            state["spent"] += result["cost_usd"]
            state["ran"] += 1
            append_jsonl(out, result)
            append_jsonl(LEDGER, {"task_id": result["task_id"], "cost_usd": result["cost_usd"], "usage": result["usage"], "model": result["resolved_model"], "at": result["finished_at"]})
            print(f"[{state['ran']}/{len(jobs)}] {result['task_id']} ${result['cost_usd']:.3f} total ${state['spent']:.2f} {result['error'] or ''}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, jobs))
    return {"ran": state["ran"], "spent_total_phase2": round(state["spent"], 4), "stopped_by_budget": state["stopped"], "cap": cap}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["infer", "prompts", "tasks", "dry-run", "run"])
    ap.add_argument("tasks", nargs="?", type=Path)
    ap.add_argument("--conditions", default="A,B,C,D,E")
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--links", type=Path, default=LINKS, help="frozen initial links (default: Phase 2 testa REL links)")
    a = ap.parse_args()
    LINKS = a.links
    if a.command == "infer":
        print(json.dumps(infer(), indent=1))
    elif a.command == "prompts":
        print(write_prompts())
    elif a.command == "tasks":
        print(make_tasks(a.tasks))
    elif a.command == "dry-run":
        print(json.dumps(dry_run(a.tasks), indent=1))
    else:
        print(json.dumps(run(a.tasks, a.conditions.split(","), a.max_usd, a.workers), indent=1))
