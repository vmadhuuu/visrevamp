"""Validate the expected targets independently and freeze the scoring rubric (before any model run).

For every Part 2 run (context x convention) and every Part 1 run (20 cases, no policy), the rubric
lists the accepted outcomes, the acceptable alternatives with the reason each is accepted, and the
readings a no-policy answer is classified into. Every QID is checked on Wikidata (label,
description, type) and printed for review. Decisions on alternatives are made here, from the
visible context and Wikidata, before any model output exists. Part 1 factual cases use the benchmark
answer as their expected target (the cases were chosen as factual errors); that is the only use of
gold, and it is labelled as such.

Output: outputs/rubric.json, with its SHA-256 in outputs/freeze.json (written by runner.py --freeze).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import cache, entities

expected = json.loads((HERE / "outputs" / "expected.json").read_text())
key = json.loads((HERE / "outputs" / "pilot_key.json").read_text())

# Acceptable alternatives, decided from context and Wikidata before any run (QID: reason).
ALTERNATIVES = {
    ("p12", "general"): {},  # athletics and Para athletics are both already in the expected set
    ("p16", "office"): {},  # the office only; the Holy See (a jurisdiction) and the papacy as a period are not the office
    ("p16", "holder"): {},
    ("p14", "body"): {},    # 7-1 against Germany: the senior men's team only (not the under-23 or women's team)
    ("england", "body"): {},  # "World Cup qualifier": the senior men's team only (the article's under-21 match is a different event)
    ("england", "literal"): {},  # England, not the United Kingdom or the Kingdom of England
}
# Readings for Part 1 convention cases that have no Part 2 pair: a no-policy answer is classified, not scored.
READINGS = {
    "p13": {"general": ["Q2215841", "Q53121", "Q2261949"], "period": "abstain_or_clarify (the Paralympics edition is not in the table)"},
    "p15": {"literal": ["Q1439"], "venue": ["Q1636819"], "race": ["Q1071362"]},
    "p17": {"umbrella": ["Q2465468"], "sport team": ["Q6868280"]},
}
PART2_CONTEXTS = {e["context"] for e in expected}


def main() -> None:
    rubric = {"part2": [], "part1": [], "notes": "Frozen before any model output. Do not edit after the first evaluation run."}
    for e in expected:
        alternatives = ALTERNATIVES.get((e["context"], e["convention"]), {})
        rubric["part2"].append({"run": f"{e['context']}|{e['pair']}_{e['convention']}", "context": e["context"],
                                "convention": e["convention"], "accept_action": e["expected_action"],
                                "accept_qids": e["expected_qids"] + sorted(alternatives), "alternatives": alternatives,
                                "derivation": e["derivation"],
                                "in_scope": len({tuple(x["expected_qids"]) for x in expected if x["context"] == e["context"]}) != 1})
    for case, k in key.items():
        item = {"run": f"{case}|C0", "case": case, "class": k["class"], "note": k["note"]}
        if case in PART2_CONTEXTS:
            item["readings"] = {e["convention"]: e["expected_qids"] or "abstain_or_clarify" for e in expected if e["context"] == case}
        elif case in READINGS:
            item["readings"] = READINGS[case]
        if k["class"].startswith("A:") or k["class"] == "control":
            item["factual_accept_qids"] = [g.split(":", 1)[1] for g in k["accepted"] if g.startswith("entity:")]
            item["factual_source"] = "benchmark answer (factual case; evaluation only)"
        rubric["part1"].append(item)
    for extra in ("england", "la-city"):
        rubric["part1"].append({"run": f"{extra}|C0", "case": extra, "class": "part2 extra",
                                "readings": {e["convention"]: e["expected_qids"] for e in expected if e["context"] == extra}})
    qids = {q for r in rubric["part2"] for q in r["accept_qids"]}
    qids |= {q for r in rubric["part1"] for v in r.get("readings", {}).values() if isinstance(v, list) for q in v}
    qids |= {q for r in rubric["part1"] for q in r.get("factual_accept_qids", [])}
    entities(qids)
    missing = sorted(q for q in qids if q not in cache["entities"])
    if missing:
        raise SystemExit(f"unresolved QIDs: {missing}")
    rubric["labels"] = {q: f"{cache['entities'][q]['label']} — {cache['entities'][q]['description']}" for q in sorted(qids)}
    (HERE / "outputs" / "rubric.json").write_text(json.dumps(rubric, indent=1, ensure_ascii=False))
    (HERE / "outputs" / "wikidata.json").write_text(json.dumps(cache))
    for q, text in rubric["labels"].items():
        print(q, text[:110])
    print(len(rubric["part2"]), "part 2 runs;", len(rubric["part1"]), "C0 runs")


if __name__ == "__main__":
    main()
