"""Score Baselines 1-4 and the detectors on the reviewed sample; writes baseline_results.csv.

Objective quantities only (no user-time claims):
- precision of each ranked listing / detector against the experimenter review (LLM-judged);
- for LLM baselines: population-judgement agreement on CHECK_KEYS, cited unit_ids/keys that do not
  exist or do not belong to the cited key (unsupported citations), tool calls and cost;
- recurring-pattern coverage against the pattern catalog in configs/pattern_catalog.json, which was
  written from the experimenter review *before* the baseline outputs were scored, matched by keys.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cases
from fcommon import CONFIGS, OUT, ROOT, read_jsonl, write_json

DETECTORS = ("A1_same_container", "A2_identical_context", "A3_convention_split", "B_context_similar")


def prec(frame: pd.DataFrame) -> tuple[int, int, float | None]:
    n = len(frame)
    yes = int((frame.claude_present == "yes").sum())
    return n, yes, round(yes / n, 3) if n else None


def llm_rows(path: Path, name: str, review: pd.DataFrame, catalog: dict) -> list[dict]:
    rows = []
    for r in read_jsonl(path):
        f, dataset = r.get("final"), r["dataset"]
        if not f:
            rows.append({"baseline": name, "dataset": dataset, "error": r.get("error")})
            continue
        units = cases.units(dataset)
        rv = review[review.dataset == dataset].set_index("key")
        judged = [j for j in f["population_judgments"] if j["key"] in rv.index]
        agree = [j for j in judged if j["inconsistency_present"] == rv.loc[j["key"]].claude_present]
        cited_units = [(u, p["keys"]) for p in f["patterns"] for u in p["example_unit_ids"]]
        missing = [u for u, _ in cited_units if u not in units.index]
        wrong_key = [u for u, ks in cited_units if u in units.index and units.loc[u].key not in ks]
        cited_keys = {k for p in f["patterns"] for k in p["keys"]}
        bad_keys = [k for k in cited_keys if not (units.key == k).any()]
        pattern_keys = {k for p in f["patterns"] for k in p["keys"]}
        covered = [c["id"] for c in catalog.get(dataset, []) if len(set(c["keys"]) & pattern_keys) >= 2]
        rows.append({
            "baseline": name, "dataset": dataset, "tool_calls": r.get("tool_calls"), "cost_usd": r.get("cost_usd"),
            "patterns_reported": len(f["patterns"]),
            "patterns_with_ge2_sources_claimed": sum(1 for p in f["patterns"] if (p["independent_sources"] or 0) >= 2),
            "check_keys_judged": len(judged), "check_keys_agree_with_review": len(agree),
            "check_agreement": round(len(agree) / len(judged), 3) if judged else None,
            "cited_unit_ids": len(cited_units), "cited_units_missing": len(missing), "cited_units_not_in_cited_keys": len(wrong_key),
            "cited_keys_missing": len(bad_keys), "catalog_patterns_covered": len(covered), "catalog_patterns_total": len(catalog.get(dataset, [])),
            "covered_ids": "|".join(covered)})
    return rows


def main() -> None:
    v = pd.read_csv(ROOT / "verified_cases.csv")
    review = v[v.claude_present.notna()]
    catalog = json.loads((CONFIGS / "pattern_catalog.json").read_text())
    rows = []
    for dataset, g in review.groupby("dataset"):
        for det in DETECTORS:
            n, y, p = prec(g[g[det]])
            rows.append({"baseline": f"detector:{det}", "dataset": dataset, "reviewed": n, "genuine": y, "precision": p})
            n, y, p = prec(g[g.strata.str.contains(f"top_{det}")])
            rows.append({"baseline": f"detector_top:{det}", "dataset": dataset, "reviewed": n, "genuine": y, "precision": p})
        for name, stratum in (("B1_sql_largest_heterogeneous", "top_sql_size"), ("B2_composite_ranking", "top_composite"),
                              ("random_heterogeneous_population", "random_hetero"), ("detector_negative", "detector_negative")):
            n, y, p = prec(g[g.strata.str.contains(stratum)])
            rows.append({"baseline": name, "dataset": dataset, "reviewed": n, "genuine": y, "precision": p})
        mc = g[g.c_genuine.notna()]
        n, y, p = prec(mc[mc.c_genuine == "yes"])
        rows.append({"baseline": "method_C_flags", "dataset": dataset, "reviewed": n, "genuine": y, "precision": p,
                     "recall_vs_review": round(float((mc[mc.claude_present == "yes"].c_genuine == "yes").mean()), 3) if (mc.claude_present == "yes").any() else None})
    rows += llm_rows(OUT / "runs" / "baseline3.jsonl", "B3_llm_sql_analyst", review, catalog)
    rows += llm_rows(OUT / "runs" / "baseline4.jsonl", "B4_llm_ranked_report", review, catalog)
    pd.DataFrame(rows).to_csv(ROOT / "baseline_results.csv", index=False)
    write_json(OUT / "baseline_scores.json", rows)
    print(pd.DataFrame(rows).to_string(max_colwidth=40))


if __name__ == "__main__":
    main()
