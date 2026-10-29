"""Stream AD Freiburg's published GRASP MammoTab traces into a compact, per-record index.

The baseline run (Qwen3-Next-80B-A3B, wikidata-semtab2025-multilingual) published one JSONL trace
per input record. A trace's ``id`` is the 0-based line of ``target_mammotab_2025.jsonl``. We keep
the final annotations, each tool call with the QIDs its result listed (in rank order), the
assistant's free-text reasoning, and token usage. Raw shards are streamed and never stored.

Usage (from repo root; curl streams each shard because sandboxed Python may lack DNS):
    for s in start-6k 6k-12k 12k-18k 18k-24k 24k-30k 30k-end; do
      curl -s "$BASE/target_mammotab_2025.qwen3-next-80B-A3B-semtab2025.$s.jsonl" \
        | backend/.venv/bin/python docs/benchmarks/grasp-header-comparison/scripts/extract_grasp_traces.py $s
    done
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

# Source of the curl loop above ($BASE); shard names are as published.
BASE = "https://ad-publications.cs.uni-freiburg.de/grasp/semtab-2025/mammotab-cea/"
SHARDS = ["start-6k", "6k-12k", "12k-18k", "18k-24k", "24k-30k", "30k-end"]
OUT = Path("backend/data/mammotab25/analysis/grasp-header-comparison-v1/traces")
RANKED = re.compile(r"^\s*(\d+)\.\s+(.*?)\s+\((wd:Q\d+)", re.MULTILINE)
QID = re.compile(r"wd:(Q\d+)|entity/(Q\d+)")


def compact(record: dict) -> dict:
    calls, texts = [], []
    prompt_tokens = completion_tokens = steps = 0
    for message in record.get("messages") or []:
        content = message.get("content")
        if message.get("role") != "assistant" or not isinstance(content, dict):
            continue
        steps += 1
        usage = content.get("usage") or {}
        prompt_tokens += int(usage.get("prompt_tokens") or 0)
        completion_tokens += int(usage.get("completion_tokens") or 0)
        if content.get("message"):
            texts.append(content["message"])
        for call in content.get("tool_calls") or []:
            result = str(call.get("result") or "")
            ranked = [
                {"rank": int(rank), "label": label[:120], "qid": qid[3:]}
                for rank, label, qid in RANKED.findall(result)
            ]
            mentioned = list(dict.fromkeys(a or b for a, b in QID.findall(result)))
            calls.append(
                {
                    "name": call.get("name"),
                    "args": json.dumps(call.get("args"), ensure_ascii=False)[:400],
                    "ranked": ranked,
                    "result_qids": mentioned[:60],
                    "result_head": result[:300],
                }
            )
    output = record.get("output") or {}
    annotations = [
        {
            "row": int(a["row"]),
            "column": int(a["column"]),
            "qid": str(a.get("identifier") or "").rsplit("/", 1)[-1].strip("<>"),
            "label": a.get("label"),
        }
        for a in (output.get("annotations") or [])
        if isinstance(a, dict)
    ]
    return {
        "record_id": int(record["id"]),
        "error": json.dumps(record.get("error")) if record.get("error") else None,
        "elapsed": float(record.get("elapsed") or 0.0),
        "steps": steps,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "annotations_json": json.dumps(annotations, ensure_ascii=False),
        "tool_calls_json": json.dumps(calls, ensure_ascii=False),
        "reasoning": "\n---\n".join(texts)[:6000],
    }


def main(shard: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [compact(json.loads(line)) for line in sys.stdin if line.strip()]
    pq.write_table(pa.Table.from_pylist(rows), OUT / f"{shard}.parquet", compression="zstd")
    print(shard, len(rows), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
