"""Run the approved pilot: 46 runs on claude-opus-5-5, once each, total spend capped at $40.

Usage (from the repository root, with the pilot venv and ANTHROPIC_API_KEY or an `ant` profile):
    python runner.py --freeze        hash prompts, tools, runs, rubric and this file (outputs/freeze.json)
    python runner.py --dry-run       one non-evaluation example (instrumentation check)
    python runner.py --run           the 46 frozen runs, once each; resumes skip finished runs

Budget enforcement (spend is read from each response's usage at list price, written to an
append-only ledger, outputs/ledger.jsonl, so restarts keep the total):
- before each run: spent + PER_RUN_CAP + MARGIN <= BUDGET, else stop everything;
- before each API call: the call's worst case (current input at the input price + max_tokens of
  output) must fit the run's cap and the remaining budget minus MARGIN, else the run stops as
  "budget_stop".
No fallback model: a refusal is recorded as such (no other model is approved).
Tools: Wikidata search and entity reads only; no sitelinks, URLs or external identifiers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
LOGS = OUT / "logs"
PROMPTS = HERE / "prompts"

MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 16_000
MAX_TOOL_CALLS = 10
BUDGET = 40.00
MARGIN = 1.00
PER_RUN_CAP = 1.50
PRICE = {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20}  # $ per MTok, list prices
UA = "VisRevamp/0.1 (https://github.com/vmadhuuu; research prototype) pilot-runner"
API = "https://www.wikidata.org/w/api.php"
FROZEN = [PROMPTS / "system.txt", PROMPTS / "tools.json", PROMPTS / "user_table.txt", PROMPTS / "user_text.txt",
          PROMPTS / "policy_none.txt", *sorted((PROMPTS / "cards").glob("*.txt")), OUT / "runs.jsonl", OUT / "rubric.json",
          Path(__file__), HERE / "score.py", HERE / "validate.py", HERE / "expected.py"]


# ---- budget ---------------------------------------------------------------------------------------

def spent() -> float:
    ledger = OUT / "ledger.jsonl"
    return sum(json.loads(line)["cost"] for line in ledger.read_text().splitlines()) if ledger.exists() else 0.0


def charge(run: str, usage) -> float:
    u = usage.model_dump() if hasattr(usage, "model_dump") else dict(usage)
    cost = (u.get("input_tokens", 0) * PRICE["input"] + u.get("output_tokens", 0) * PRICE["output"]
            + (u.get("cache_creation_input_tokens") or 0) * PRICE["cache_write"]
            + (u.get("cache_read_input_tokens") or 0) * PRICE["cache_read"]) / 1e6
    with (OUT / "ledger.jsonl").open("a") as f:
        f.write(json.dumps({"run": run, "time": time.time(), "cost": cost, "usage": u}) + "\n")
    return cost


def worst_call(system: str, tools: list, messages: list) -> float:
    chars = len(system) + len(json.dumps(tools)) + len(json.dumps(messages, default=str))
    return (chars / 3) * PRICE["input"] / 1e6 + MAX_TOKENS * PRICE["output"] / 1e6  # ~3 chars per token: conservative


# ---- tools ----------------------------------------------------------------------------------------

def wikidata(params: dict) -> dict:
    url = f"{API}?{urllib.parse.urlencode({**params, 'format': 'json'})}"
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                time.sleep(0.2)
                return json.loads(r.read())
        except OSError:
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError("Wikidata unavailable")


def labels(ids: list[str]) -> dict[str, dict]:
    found = {}
    for i in range(0, len(ids), 50):
        data = wikidata({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "labels|descriptions", "languages": "en"})
        for k, e in data.get("entities", {}).items():
            found[k] = {"label": e.get("labels", {}).get("en", {}).get("value", k),
                        "description": e.get("descriptions", {}).get("en", {}).get("value", "")}
    return found


def wikidata_search(query: str) -> list[dict]:
    hits = wikidata({"action": "query", "list": "search", "srsearch": query, "srlimit": 10, "srnamespace": 0})
    ids = [h["title"] for h in hits.get("query", {}).get("search", [])]
    named = labels(ids) if ids else {}
    return [{"qid": q, **named.get(q, {"label": q, "description": ""})} for q in ids]


def value(snak: dict, names: dict) -> str | None:
    v = snak.get("datavalue", {}).get("value")
    kind = snak.get("datavalue", {}).get("type")
    if kind == "wikibase-entityid":
        q = v["id"]
        return f"{names.get(q, {}).get('label', q)} ({q})"
    if kind == "time":
        return v["time"].lstrip("+").split("T")[0]
    if kind == "quantity":
        return v["amount"].lstrip("+")
    if kind == "monolingualtext":
        return v["text"]
    if kind == "string" and not str(v).startswith("http"):
        return v
    return None


def wikidata_entity(qid: str) -> dict:
    data = wikidata({"action": "wbgetentities", "ids": qid, "props": "labels|descriptions|aliases|claims", "languages": "en"})
    e = data.get("entities", {}).get(qid)
    if not e or "missing" in e:
        return {"error": f"no item {qid}"}
    claims = {p: c for p, c in e.get("claims", {}).items()
              if c and c[0]["mainsnak"].get("datatype") not in ("external-id", "url", "commonsMedia", "globe-coordinate")}
    chosen = dict(list(claims.items())[:25])
    ids = sorted({s["mainsnak"]["datavalue"]["value"]["id"] for c in chosen.values() for s in c[:5]
                  if s["mainsnak"].get("datavalue", {}).get("type") == "wikibase-entityid"} | set(chosen))
    names = labels(ids) if ids else {}
    statements = {}
    for p, c in chosen.items():
        vals = [x for x in (value(s["mainsnak"], names) for s in c[:5]) if x]
        if vals:
            statements[f"{names.get(p, {}).get('label', p)} ({p})"] = vals
    return {"qid": qid, "label": e.get("labels", {}).get("en", {}).get("value", qid),
            "description": e.get("descriptions", {}).get("en", {}).get("value", ""),
            "aliases": [a["value"] for a in e.get("aliases", {}).get("en", [])][:5], "statements": statements}


def execute(name: str, args: dict):
    if name == "wikidata_search":
        return wikidata_search(args["query"])
    if name == "wikidata_entity":
        return wikidata_entity(args["qid"])
    return {"error": f"unknown tool {name}"}


# ---- one run --------------------------------------------------------------------------------------

def run_one(client, run: dict, tools: list) -> dict:
    messages = [{"role": "user", "content": run["user"]}]
    log = {"run": run["run"], "model": MODEL, "effort": EFFORT, "turns": [], "tool_calls": [], "answer": None,
           "status": None, "cost": 0.0, "usage": {"input_tokens": 0, "output_tokens": 0}}
    while True:
        risk = worst_call(run["system"], tools, messages)
        if log["cost"] + risk > PER_RUN_CAP or spent() + risk > BUDGET - MARGIN:
            log["status"] = "budget_stop"
            break
        response = client.messages.create(model=MODEL, max_tokens=MAX_TOKENS, system=run["system"], tools=tools,
                                          messages=messages, output_config={"effort": EFFORT})
        cost = charge(run["run"], response.usage)
        log["cost"] += cost
        log["usage"]["input_tokens"] += response.usage.input_tokens
        log["usage"]["output_tokens"] += response.usage.output_tokens
        log["turns"].append({"stop_reason": response.stop_reason, "content": [b.model_dump() for b in response.content],
                             "usage": response.usage.model_dump(), "cost": cost})
        if response.stop_reason == "refusal":
            log["status"] = "refusal"
            break
        calls = [b for b in response.content if b.type == "tool_use"]
        answer = next((b for b in calls if b.name == "answer"), None)
        if answer:
            log["answer"], log["status"] = answer.input, "answered"
            break
        if not calls:
            log["status"] = "no_answer" if response.stop_reason != "max_tokens" else "max_tokens"
            break
        if len(log["tool_calls"]) + len(calls) > MAX_TOOL_CALLS:
            log["status"] = "tool_limit"
            break
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for call in calls:
            try:
                output = execute(call.name, call.input)
                error = False
            except Exception as exc:  # noqa: BLE001 - recorded and returned to the model as an error result
                output, error = {"error": str(exc)}, True
            log["tool_calls"].append({"name": call.name, "input": call.input, "output": output})
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(output, ensure_ascii=False),
                            **({"is_error": True} if error else {})})
        messages.append({"role": "user", "content": results})
    return log


# ---- entry points ---------------------------------------------------------------------------------

def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--freeze", action="store_true")
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.freeze:
        (OUT / "freeze.json").write_text(json.dumps({str(p.relative_to(HERE)): digest(p) for p in FROZEN}, indent=1))
        print("frozen:", len(FROZEN), "files")
        return
    import anthropic

    client = anthropic.Anthropic()
    tools = json.loads((PROMPTS / "tools.json").read_text())
    LOGS.mkdir(parents=True, exist_ok=True)
    if args.dry_run:
        run = json.loads((OUT / "dry_run.json").read_text())
        log = run_one(client, run, tools)
        (LOGS / "dry-run.json").write_text(json.dumps(log, indent=1, ensure_ascii=False, default=str))
        print(json.dumps({k: log[k] for k in ("status", "answer", "cost", "usage")}, indent=1, default=str),
              "tool calls:", len(log["tool_calls"]), "| total spent:", round(spent(), 4))
        return
    frozen = json.loads((OUT / "freeze.json").read_text())
    changed = [p for p, h in frozen.items() if digest(HERE / p) != h]
    if changed:
        raise SystemExit(f"frozen files changed since --freeze: {changed}")
    runs = [json.loads(line) for line in (OUT / "runs.jsonl").read_text().splitlines()]
    for run in runs:
        path = LOGS / f"{run['run'].replace('|', '__')}.json"
        if path.exists():
            continue
        if spent() + PER_RUN_CAP > BUDGET - MARGIN:
            print("budget: stopping before", run["run"], "spent", round(spent(), 4))
            break
        log = run_one(client, run, tools)
        path.write_text(json.dumps(log, indent=1, ensure_ascii=False, default=str))
        print(run["run"], log["status"], (log["answer"] or {}).get("action"), (log["answer"] or {}).get("qid"),
              f"${log['cost']:.3f}", "total", f"${spent():.2f}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
