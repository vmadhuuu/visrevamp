"""Join reviews, detectors, Method C and baselines; write candidates.csv, verified_cases.csv,
baseline_results.csv and outputs/evaluation.json. No model calls.

Review sources
  reviews/experimenter_claude.csv   experimenter review by Claude (an LLM; NOT blind to detectors)
  outputs/runs/method_c.*.jsonl     Method C (gpt-6-astra)
  reviews/human_*.csv               human reviewers (none yet; adjudication pending)

"Genuine inconsistency" = inconsistency_present == "yes" in a review (T2 without a coherent policy,
T3, T4, T5). Precision figures below are against the experimenter review unless stated, and are
therefore LLM-judged, not human-verified.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fcommon import OUT, ROOT, read_jsonl, write_json

DETECTORS = ("A1_same_container", "A2_identical_context", "A3_convention_split", "B_context_similar")
GENUINE = {"T2", "T3", "T4", "T5"}


def method_c() -> pd.DataFrame:
    rows = []
    for path in sorted((OUT / "runs").glob("method_c.*.jsonl")):
        for r in read_jsonl(path):
            if r.get("final"):
                f = r["final"]
                cat = f["category"].split("_")[0]
                genuine = cat in GENUINE and not (cat == "T2" and f["coherent_policy_explains"] == "yes")
                rows.append({"case_id": r["case_id"], "c_category": cat, "c_subtype": f["subtype"], "c_genuine": "yes" if genuine else "no",
                             "c_abstain": f["abstain"], "c_strength": f["self_reported_strength"], "c_coherent": f["coherent_policy_explains"],
                             "c_questionable": len(f["questionable_units"]), "c_cost": r["cost_usd"], "c_tools": r["tool_calls"],
                             "c_explanation": f["explanation"][:400]})
    return pd.DataFrame(rows).drop_duplicates("case_id", keep="last")


def kappa(a: pd.Series, b: pd.Series) -> float | None:
    if len(a) == 0:
        return None
    labels = sorted(set(a) | set(b))
    po = float((a.values == b.values).mean())
    pe = sum(float((a == lab).mean()) * float((b == lab).mean()) for lab in labels)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def tiers(row: Any) -> str:
    if row.A2_identical_context and row.claude_present == "yes" and row.claude_category == "T5":
        return "V0_deterministic"
    if row.claude_present == "yes" and row.get("c_genuine") == "yes":
        return "V2_llm_concordant"
    if row.claude_present == "yes" or row.get("c_genuine") == "yes":
        return "V3_single_llm"
    return "not_inconsistent_or_unsure"


def precision(frame: pd.DataFrame) -> dict[str, Any]:
    labelled = frame[frame.claude_present.isin(["yes", "no", "unsure"])]
    yes = int((labelled.claude_present == "yes").sum())
    return {"n": len(labelled), "yes": yes, "unsure": int((labelled.claude_present == "unsure").sum()),
            "precision": round(yes / len(labelled), 3) if len(labelled) else None}


def main() -> None:
    sample = pd.read_csv(OUT / "verification_sample.csv")
    review = pd.read_csv(ROOT / "reviews" / "experimenter_claude.csv").rename(columns={
        "primary_category": "claude_category", "inconsistency_present": "claude_present", "coherent_policy_explains": "claude_coherent",
        "confidence": "claude_confidence", "notes": "claude_notes"})
    mc = method_c()
    ranks = pd.read_parquet(OUT / "rankings_heldout.parquet")[["dataset", "key", "rank_composite", "rank_sql_size", "units", "minority_units", "min_side_families"]]
    ev = {e["case_id"]: e for e in read_jsonl(OUT / "case_evidence.jsonl")}
    cases = sample.merge(review, on="case_id", how="left").merge(mc, on="case_id", how="left").merge(ranks, on=["dataset", "key"], how="left")
    cases["relation_top2"] = cases.case_id.map(lambda c: ev[c]["relation_top2"]["relation"] if c in ev else None)
    cases["answer_counts"] = cases.case_id.map(lambda c: json.dumps(ev[c]["answer_counts"]) if c in ev else None)
    cases["families_per_answer"] = cases.case_id.map(lambda c: json.dumps(ev[c]["families_per_answer"]) if c in ev else None)
    cases["tier"] = cases.apply(tiers, axis=1)
    cases["human_verification"] = "pending"
    cols = ["case_id", "dataset", "key", "mention", "strata", *DETECTORS, "rank_composite", "rank_sql_size", "units", "minority_units",
            "min_side_families", "relation_top2", "answer_counts", "families_per_answer", "claude_category", "claude_present", "claude_coherent",
            "claude_confidence", "claude_notes", "c_category", "c_subtype", "c_genuine", "c_coherent", "c_abstain", "c_strength", "c_explanation",
            "tier", "human_verification", "unit_ids"]
    cases[cols].to_csv(ROOT / "verified_cases.csv", index=False)

    out: dict[str, Any] = {"per_dataset": {}}
    for dataset, g in cases[cases.claude_present.notna()].groupby("dataset"):
        d: dict[str, Any] = {"reviewed_cases": len(g),
                             "claude_category": g.claude_category.value_counts().to_dict(),
                             "claude_present": g.claude_present.value_counts().to_dict(),
                             "tiers": g.tier.value_counts().to_dict(),
                             "genuine_by_category": g[g.claude_present == "yes"].claude_category.value_counts().to_dict(),
                             "genuine_relation_top2": g[g.claude_present == "yes"].relation_top2.value_counts().to_dict()}
        d["random_hetero_prevalence"] = precision(g[g.strata.str.contains("random_hetero")])
        d["detector_negative_yes_rate"] = precision(g[g.strata.str.contains("detector_negative")])
        for det in DETECTORS:
            d[f"precision_{det}"] = precision(g[g[det]])
            d[f"precision_top_{det}"] = precision(g[g.strata.str.contains(f"top_{det}")])
        d["precision_any_detector"] = precision(g[g[list(DETECTORS)].any(axis=1)])
        d["precision_top_sql_size"] = precision(g[g.strata.str.contains("top_sql_size")])
        d["precision_top_composite"] = precision(g[g.strata.str.contains("top_composite")])
        both = g[g.c_genuine.notna() & g.claude_present.isin(["yes", "no"])]
        d["method_c_vs_claude"] = {
            "n": len(both), "genuine_agreement": round(float((both.c_genuine == both.claude_present).mean()), 3) if len(both) else None,
            "genuine_kappa": kappa(both.c_genuine, both.claude_present),
            "category_agreement": round(float((both.c_category == both.claude_category).mean()), 3) if len(both) else None,
            "category_kappa": kappa(both.c_category, both.claude_category),
            "c_says_genuine": int((both.c_genuine == "yes").sum()), "claude_says_genuine": int((both.claude_present == "yes").sum()),
            "c_precision_vs_claude": round(float((both[both.c_genuine == "yes"].claude_present == "yes").mean()), 3) if (both.c_genuine == "yes").any() else None,
            "c_recall_vs_claude": round(float((both[both.claude_present == "yes"].c_genuine == "yes").mean()), 3) if (both.claude_present == "yes").any() else None,
            "c_category_counts": both.c_category.value_counts().to_dict(),
            "c_abstain": int(both.c_abstain.fillna(False).astype(bool).sum())}
        out["per_dataset"][dataset] = d
    dev = cases.iloc[0:0]
    mc_dev = mc[mc.case_id.str.startswith("dev-")]
    out["dev_sanity_method_c"] = mc_dev[["case_id", "c_category", "c_subtype", "c_genuine", "c_explanation"]].to_dict("records")
    del dev
    out["llm_cost_usd"] = {"method_c": round(float(mc.c_cost.sum()), 4)}
    write_json(OUT / "evaluation.json", out)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("reviewed_cases", "claude_present", "tiers", "method_c_vs_claude")} for k, v in out["per_dataset"].items()}, indent=1))


if __name__ == "__main__":
    main()
