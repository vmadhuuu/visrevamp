"""Final study: SECONDARY, post-hoc agreement with the benchmarks' own references (NOT convention-relative correctness).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/benchmark_fs.py

Run only after every prediction is replayed. Reddit EL: the 2-of-3 annotator majority (sparse; its policy links what
annotators judged an entity mention). MAmmoTab: the CEA ground truth (each cell's denoted entity, often at a finer
granularity than the convention asks). The same definitions as Table 1, labelled "benchmark agreement", plus candidate
recall@k and selection accuracy when the benchmark entity is among the verified candidates (the supporting analysis).
These numbers are never Table 1 and never references for the human reviewers or the simulation.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import RAW, SUMMARY, cases, read_jsonl, selection  # noqa: E402
from score import references  # noqa: E402  (imports gold: post hoc only)
from score_fs import ratios  # noqa: E402
from summarize_fs import wilson  # noqa: E402


def same(a: str | None, b: str | None) -> bool:
    return (bool(a) and bool(b) and a.startswith("nil") and b.startswith("nil")) or (a is not None and a == b)


def agreement(rows: list[dict], refs: dict[str, dict]) -> dict:
    c: Counter[str] = Counter()
    for r in rows:
        ref = (refs.get(r["occurrence_id"]) or {}).get("reference")
        if not ref:
            c["no_reference"] += 1
            continue
        ok, base_ok, changed = same(r["resulting"], ref), same(r["baseline"], ref), not same(r["resulting"], r["baseline"])
        c.update({"decidable": 1, "correct": ok, "changed": changed, "changed_correct": changed and ok, "baseline_wrong": not base_ok,
                  "corrected": (not base_ok) and ok, "harmful": base_ok and not ok})
    out = {k: int(v) for k, v in c.items()}
    for k, v in ratios(dict(c)).items():
        out[k] = v
    out["ci95"] = {"final_accuracy": wilson(c["correct"], c["decidable"]), "repair_precision": wilson(c["changed_correct"], c["changed"]),
                   "error_correction_recall": wilson(c["corrected"], c["baseline_wrong"])}
    return out


def candidate_recall(rows: list[dict], refs: dict[str, dict]) -> dict:
    applies = [r for r in rows if (r.get("contextual") or {}).get("status") == "applies"]
    scored = [r for r in applies if ((refs.get(r["occurrence_id"]) or {}).get("reference") or "").startswith("entity:")]
    out: dict = {"applies_with_entity_reference": len(scored)}
    for k in (1, 3, 5, None):
        hit = [r for r in scored if refs[r["occurrence_id"]]["reference"][7:] in (r["contextual"].get("candidates") or [])[:k]]
        out[f"recall@{k or 'all'}"] = {"k": len(hit), "n": len(scored), "ci95": wilson(len(hit), len(scored))}
    present = [r for r in scored if refs[r["occurrence_id"]]["reference"][7:] in (r["contextual"].get("candidates") or [])]
    right = [r for r in present if r["contextual"].get("selection") == "selected" and r["contextual"].get("selected") == refs[r["occurrence_id"]]["reference"][7:]]
    abstained = [r for r in present if r["contextual"].get("selection") != "selected"]
    out["selection_when_present"] = {"selected_reference": len(right), "abstained": len(abstained), "n": len(present), "ci95": wilson(len(right), len(present))}
    return out


def main() -> None:
    conditions = {c: read_jsonl(RAW / f"predictions_{c}.jsonl") for c in ("B0", "B1", "B2")}
    refs = references(cases())
    shared = {o for row in selection()["cases"] for o in row.get("thread_shared_with_earlier_case", [])}
    nouns = {r["occurrence_id"] for r in conditions["B1"]}
    report = {"_note": "Agreement with the BENCHMARK references, computed post hoc; not convention-relative correctness (protocol.json references._principle).",
              "coverage_of_benchmark_reference": {m: {"with_reference": sum(1 for r in conditions["B0"] if r["modality"] == m and (refs.get(r["occurrence_id"]) or {}).get("reference")),
                                                      "n": sum(1 for r in conditions["B0"] if r["modality"] == m)} for m in ("text", "table")},
              "text_all": {c: agreement([r for r in rows if r.get("modality") == "text"], refs) for c, rows in conditions.items() if c != "B1"},
              "text_nouns_matched": {c: agreement([r for r in rows if r["occurrence_id"] in nouns], refs) for c, rows in conditions.items()},
              "text_thread_disjoint": {c: agreement([r for r in rows if r.get("modality") == "text" and r["occurrence_id"] not in shared], refs) for c, rows in conditions.items() if c != "B1"},
              "tables_all": {c: agreement([r for r in rows if r.get("modality") == "table"], refs) for c, rows in conditions.items() if c != "B1"},
              "candidate_recall_B2": {m: candidate_recall([r for r in conditions["B2"] if r["modality"] == m], refs) for m in ("text", "table")}}
    (RAW / "benchmark_references.json").write_text(json.dumps({"note": "written by benchmark_fs.py after inference", "references": refs}, indent=1, ensure_ascii=False) + "\n")
    (SUMMARY / "benchmark_agreement.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k in ("coverage_of_benchmark_reference",)}, indent=1))
    for block in ("text_all", "text_nouns_matched", "tables_all"):
        print(block, {c: {k: v.get(k) for k in ("decidable", "changed", "changed_correct", "baseline_wrong", "corrected", "harmful", "final_accuracy")} for c, v in report[block].items()})
    print(json.dumps(report["candidate_recall_B2"], indent=1))


if __name__ == "__main__":
    main()
