"""EVALUATION ONLY: which of the two independent conventions does each benchmark annotation follow?

Reads the expected outcomes (expected.py, gold-free) and the withheld answer key, and reports the
match. Never an agent input. Benchmark sources: the pilot key (MAmmoTab CEA, Reddit majority), the
Los Angeles evaluation gold, and AIDA's own annotation for the England mention.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
expected = json.loads((HERE / "outputs" / "expected.json").read_text())
key = json.loads((HERE / "outputs" / "pilot_key.json").read_text())
benchmark = {case: {g.split(":", 1)[1] for g in k["accepted"] if g.startswith("entity:")} for case, k in key.items()}
england = next(o for o in json.loads((ROOT / "backend/app/reference_planner/fixtures/england.json").read_text())["occurrences"]
               if o["id"] == "aida:1078:16")
benchmark["england"] = {england["references"]["aida"]["id"]}
la = json.loads((ROOT / "backend/app/evaluation/gold/reference_planner/mammotab-los-angeles.json").read_text())["occurrences"]
benchmark["la-city"] = {u.rsplit("/", 1)[-1] for u in la["mammotab:2YJWEWJG:30:1"]["accepted_uris"]}

lines = ["| context | convention matching the benchmark |", "|---|---|"]
for context in dict.fromkeys(e["context"] for e in expected):
    rows = [e for e in expected if e["context"] == context]
    gold = benchmark.get(context, set())
    matches = [e["convention"] for e in rows if set(e["expected_qids"]) & gold]
    lines.append(f"| {context} | {', '.join(matches) if matches else 'neither' if gold else 'no benchmark label'} |")
(HERE / "outputs" / "alignment.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
