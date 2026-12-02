"""Final study: every REFERENCE-INDEPENDENT 6.1 measurement (no gold, no human reference), from the replayed predictions.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/summarize_fs.py

Per modality: actions, coverage (resolved = set_entity + set_nil + keep; outside_scope and withhold apart), abstention
sources, change rate, NIL proposals, evidence grounding of proposals, contextual statuses, recovery; B1 vs B2 on nouns;
the intent-fidelity check's verdicts on the frozen readings; runtime and tokens of the live run; the thread-disjoint
subset. Writes summary/reference_independent.json.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import RAW, RECORDINGS, SUMMARY, cases, modality, read_jsonl, selection  # noqa: E402


def wilson(k: int, n: int) -> list[float] | None:
    if n < 5:
        return None
    z, p = 1.96, k / n
    centre, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5 / (1 + z * z / n)
    return [round(centre - half, 3), round(centre + half, 3)]


def is_nil(label: str | None) -> bool:
    return bool(label) and label.startswith("nil")


def describe(rows: list[dict]) -> dict:
    n = len(rows)
    actions = Counter(r["action"] for r in rows)
    resolved = actions["set_entity"] + actions["set_nil"] + actions["keep"]
    proposals = [r for r in rows if r["action"] in ("set_entity", "set_nil")]
    entity_proposals = [r for r in rows if r["action"] == "set_entity"]
    grounded = sum(1 for r in entity_proposals if r.get("grounded"))
    statuses = Counter((r.get("contextual") or {}).get("status") or "no contextual stage" for r in rows)
    return {
        "occurrences": n, "conventions": len({r["case"] for r in rows}), "actions": dict(actions),
        "coverage_resolved": {"k": resolved, "n": n, "rate": resolved / n if n else None, "ci95": wilson(resolved, n)},
        "outside_scope": {"k": actions["outside_scope"], "rate": actions["outside_scope"] / n if n else None},
        "withhold": {"k": actions["withhold"], "rate": actions["withhold"] / n if n else None, "ci95": wilson(actions["withhold"], n)},
        "abstention_sources": dict(Counter(r.get("abstention") for r in rows if r["action"] == "withhold")),
        "changes": {"k": len(proposals), "rate": len(proposals) / n if n else None, "ci95": wilson(len(proposals), n)},
        "nil_proposals": actions["set_nil"],
        "evidence_grounding_of_entity_proposals": {"k": grounded, "n": len(entity_proposals), "ci95": wilson(grounded, len(entity_proposals)),
                                                   "definition": "cited quotations verify against the source and the target has a label in the recorded Wikidata facts"},
        "contextual_status": dict(statuses),
        "recovery": {"runs": sum(1 for r in rows if (r.get("contextual") or {}).get("recovery")), "re_selected": sum(1 for r in rows if (r.get("contextual") or {}).get("recovered"))},
        "baseline_nil": sum(1 for r in rows if is_nil(r["baseline"])),
    }


def fidelity() -> dict:
    verdicts: Counter[str] = Counter()
    flagged_cases = {}
    for case_id in cases():
        reading = json.loads((RECORDINGS / "readings" / f"{case_id}.json").read_text())
        intent = reading.get("intent") or {}
        items = [("principle", intent.get("principle_fidelity"))] + [(k["id"], k.get("fidelity")) for k in intent.get("kinds", [])]
        flagged = []
        for name, f in items:
            verdict = (f or {}).get("verdict") or "not checked"
            verdicts[verdict] += 1
            if verdict not in ("consistent", "not checked"):
                flagged.append({"item": name, "verdict": verdict, "explanation": (f or {}).get("explanation", "")[:200]})
        if flagged:
            flagged_cases[case_id] = flagged
        if reading.get("fidelity_note") or reading.get("intent_note"):
            flagged_cases.setdefault(case_id, []).append({"note": reading.get("fidelity_note") or reading.get("intent_note")})
    return {"verdicts": dict(verdicts), "flagged": flagged_cases,
            "status": "the check's own verdicts on the frozen readings; NOT independently validated (no human has judged these items)"}


def runtime() -> dict:
    log = json.loads((RECORDINGS / "usage" / "infer-log.json").read_text())
    calls = log.get("calls", [])
    by_stage: dict[str, dict[str, float]] = {}
    for c in calls:
        s = by_stage.setdefault(c["stage"], {"calls": 0, "seconds": 0.0, "input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0})
        s["calls"] += 1
        for k in ("seconds", "input_tokens", "output_tokens", "reasoning_tokens"):
            s[k] += c.get(k, 0)
    wall = {cid: sum(v for k, v in c["timing_seconds"].items() if isinstance(v, (int, float))) for cid, c in log["cases"].items()}
    return {"model": log.get("model"), "reasoning_effort": log.get("reasoning_effort"), "started_at": log.get("started_at"), "finished_at": log.get("finished_at"),
            "cases": len(log["cases"]), "errors": log.get("errors"), "calls_by_stage": by_stage,
            "total": {k: sum(s[k] for s in by_stage.values()) for k in ("calls", "input_tokens", "output_tokens", "reasoning_tokens")},
            "per_case_stage_seconds_sum": {"text": sum(v for c, v in wall.items() if modality(c) == "text"), "table": sum(v for c, v in wall.items() if modality(c) == "table")},
            "host": log.get("host"), "call_errors": sum(1 for c in calls if c.get("error"))}


def main() -> None:
    b2 = read_jsonl(RAW / "predictions_B2.jsonl")
    b1 = read_jsonl(RAW / "predictions_B1.jsonl")
    shared = {o for row in selection()["cases"] for o in row.get("thread_shared_with_earlier_case", [])}
    b2_by = {r["occurrence_id"]: r for r in b2}
    nouns = [b2_by[r["occurrence_id"]] for r in b1]
    agree = sum(1 for r in b1 if (r["resulting"] or "") == (b2_by[r["occurrence_id"]]["resulting"] or "") or (is_nil(r["resulting"]) and is_nil(b2_by[r["occurrence_id"]]["resulting"])))
    report = {
        "B2": {"text": describe([r for r in b2 if r["modality"] == "text"]), "text_thread_disjoint": describe([r for r in b2 if r["modality"] == "text" and r["occurrence_id"] not in shared]),
               "table": describe([r for r in b2 if r["modality"] == "table"]), "text_nouns": describe(nouns)},
        "B1_nouns": {"occurrences": len(b1), "actions": dict(Counter(r["action"] for r in b1)),
                     "proposes_named_concept": sum(1 for r in b1 if r["action"] == "set_entity"), "already_named_concept": sum(1 for r in b1 if r["action"] == "keep"),
                     "resulting_equals_B2": {"k": agree, "n": len(b1)}},
        "fidelity_B2_readings": fidelity(),
        "runtime_live_run": runtime(),
        "replay": json.loads((Path(SUMMARY) / "replay.json").read_text()),
    }
    (SUMMARY / "reference_independent.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: {m: report["B2"][k][m] for m in ("occurrences", "actions", "coverage_resolved", "evidence_grounding_of_entity_proposals")} for k in report["B2"]}, indent=1))
    print(json.dumps(report["B1_nouns"]), json.dumps(report["fidelity_B2_readings"]["verdicts"]))
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
