"""EuroVis evaluation, 6.1 scoring: the ONLY step that reads gold, after inference and replay.

Writes the references to their own file (raw/references.jsonl), joins them with the replayed predictions,
and computes per-case and per-dataset counts with full numerators/denominators (summary/6_1_*.json/.md).
Naming follows the protocol's policy compatibility: tables report precision/recall; Reddit nouns and
pronouns report AGREEMENT with the majority reference (the convention differs from the benchmark's policy
in ways the benchmark does not resolve), never precision of the convention.

Run: cd backend && .venv/bin/python -I scripts/eurovis/score.py
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PROTOCOL, RAW, SUMMARY, dump  # noqa: E402

from app.evaluation.reference_gold import load_gold  # noqa: E402  (post hoc only)

OUTCOMES = ["proposed_repair", "retained_already_target", "does_not_apply_in_context", "abstain_context_uncertain",
            "abstain_no_candidate_selected", "abstain_no_target_resolved", "abstain_obligation", "abstain_other",
            "needs_review", "human_governed", "scope_indeterminate", "out_of_scope"]


def wilson(k: int, n: int) -> list[float] | None:
    if n < 5:
        return None
    z, p = 1.96, k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def references(case_ids: list[str]) -> dict[str, dict]:
    refs: dict[str, dict] = {}
    for case_id in case_ids:
        try:
            gold = load_gold(case_id)
        except KeyError:
            continue
        ids = set(gold["labels"]) | set(gold["panels"])
        for oid in ids:
            labels = gold["labels"].get(oid, {})
            panel = gold["panels"].get(oid)
            top = max(panel.votes, key=lambda v: v.annotators) if panel and panel.votes else None
            refs[oid] = {"case": case_id, "occurrence_id": oid,
                         "reference": next(iter(labels.values())).key() if labels else None,
                         "reference_source": next(iter(labels)) if labels else None,
                         "single_vote": top.label.key() if (top and not labels) else None,
                         "single_vote_annotators": top.annotators if top else 0, "panel_size": panel.size if panel else 0}
    return refs


def template_of(case_id: str) -> str:
    inputs = PROTOCOL["case_inputs"].get(case_id)
    if inputs:
        return inputs["template"]
    return "table" if case_id.startswith(("mammotab", "biodivtab")) else "development"


def score_rows(rows: list[dict], refs: dict[str, dict]) -> dict:
    n = len(rows)
    outcomes = Counter(r["outcome"] for r in rows)
    proposed = [r for r in rows if r["outcome"] == "proposed_repair"]
    with_ref = [r for r in rows if refs.get(r["occurrence_id"], {}).get("reference")]
    prop_ref = [r for r in proposed if refs.get(r["occurrence_id"], {}).get("reference")]
    correct = [r for r in prop_ref if r["proposal"] == refs[r["occurrence_id"]]["reference"]]
    erroneous = [r for r in with_ref if r["baseline"] != refs[r["occurrence_id"]]["reference"]]
    correct_base = [r for r in with_ref if r["baseline"] == refs[r["occurrence_id"]]["reference"]]

    def final(r: dict) -> str:
        return r["proposal"] if r["outcome"] == "proposed_repair" else r["baseline"]

    corrected = [r for r in erroneous if final(r) == refs[r["occurrence_id"]]["reference"]]
    broken = [r for r in correct_base if final(r) != refs[r["occurrence_id"]]["reference"]]
    changed_still_wrong = [r for r in erroneous if r["outcome"] == "proposed_repair" and final(r) != refs[r["occurrence_id"]]["reference"]]
    grounded = [r for r in proposed if r.get("grounded")]
    single = Counter()
    for r in proposed:
        ref = refs.get(r["occurrence_id"], {})
        if not ref.get("reference") and ref.get("single_vote"):
            single["agrees" if r["proposal"] == ref["single_vote"] else "differs"] += 1
    return {
        "n": n, "outcomes": {k: outcomes.get(k, 0) for k in OUTCOMES if outcomes.get(k, 0)},
        "proposed": len(proposed), "proposed_rate": round(len(proposed) / n, 3) if n else None,
        "abstained": sum(v for k, v in outcomes.items() if k.startswith("abstain")),
        "reference_coverage": {"k": len(with_ref), "n": n},
        "proposals_with_reference": len(prop_ref),
        "proposal_matches_reference": {"k": len(correct), "n": len(prop_ref), "ci95": wilson(len(correct), len(prop_ref))},
        "baseline_erroneous_with_reference": len(erroneous),
        "erroneous_corrected": {"k": len(corrected), "n": len(erroneous), "ci95": wilson(len(corrected), len(erroneous))},
        "previously_correct_broken": {"k": len(broken), "n": len(correct_base)},
        "changed_but_still_wrong": len(changed_still_wrong),
        "net_beneficial": len(corrected) - len(broken),
        "evidence_grounded": {"k": len(grounded), "n": len(proposed)},
        "proposals_without_majority_vs_single_vote": dict(single),
    }


def error_examples(rows: list[dict], refs: dict[str, dict], limit: int = 50) -> list[dict]:
    """Every scored disagreement, for the failure taxonomy (reference shown here, after inference)."""
    out = []
    for r in rows:
        ref = refs.get(r["occurrence_id"], {}).get("reference")
        if ref is None:
            continue
        fin = r["proposal"] if r["outcome"] == "proposed_repair" else r["baseline"]
        if fin != ref or (r["outcome"] != "proposed_repair" and r["baseline"] != ref):
            out.append({"case": r["case"], "condition": r["condition"], "occurrence_id": r["occurrence_id"], "outcome": r["outcome"],
                        "baseline": r["baseline"], "proposal": r["proposal"], "reference": ref,
                        "contextual_status": (r.get("contextual") or {}).get("status"), "selection": (r.get("contextual") or {}).get("selection"),
                        "meaning": ((r.get("contextual") or {}).get("meaning") or "")[:240]})
    return out[:limit] if limit else out


def variance(b1: list[dict], b2: list[dict]) -> dict:
    by = {r["occurrence_id"]: r for r in b2}
    out: dict = defaultdict(Counter)
    for r in b1:
        s = by.get(r["occurrence_id"])
        if s is None or r.get("contextual") is None or s.get("contextual") is None:
            continue
        case = r["case"]
        out[case]["compared"] += 1
        out[case]["applicability_flip"] += r["contextual"]["status"] != s["contextual"]["status"]
        both = r["contextual"]["selection"] == s["contextual"]["selection"] == "selected"
        out[case]["both_selected"] += both
        out[case]["selected_target_differs"] += both and r["contextual"]["selected"] != s["contextual"]["selected"]
        out[case]["outcome_flip"] += r["outcome"] != s["outcome"]
        out[case]["final_label_differs"] += (r["proposal"] or r["baseline"]) != (s["proposal"] or s["baseline"])
    total = Counter()
    for c in out.values():
        total.update(c)
    return {"per_case": {k: dict(v) for k, v in out.items()}, "total": dict(total)}


def table_md(title: str, per_case: dict[str, dict[str, dict]], conditions: list[str]) -> list[str]:
    lines = [f"### {title}", "", "| Case | Cond. | n | Proposed | Retained | Does not apply | Abstain | Ref. coverage | Proposal = ref. | Erroneous corrected | Correct broken | Net | Grounded |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for case, conds in per_case.items():
        for c in conditions:
            s = conds.get(c)
            if not s:
                continue
            o = s["outcomes"]
            m, e, b, g = s["proposal_matches_reference"], s["erroneous_corrected"], s["previously_correct_broken"], s["evidence_grounded"]
            lines.append(f"| {case} | {c} | {s['n']} | {s['proposed']} | {o.get('retained_already_target', 0)} | {o.get('does_not_apply_in_context', 0)} | "
                         f"{s['abstained']} | {s['reference_coverage']['k']}/{s['n']} | {m['k']}/{m['n']}{' ' + str(m['ci95']) if m['ci95'] else ''} | "
                         f"{e['k']}/{e['n']} | {b['k']}/{b['n']} | {s['net_beneficial']:+d} | {g['k']}/{g['n']} |")
    return lines + [""]


def main() -> None:
    held = {k: read_jsonl(RAW / f"predictions_{k}.jsonl") for k in ("A", "A_named", "B", "B_run2")}
    dev = {k: read_jsonl(RAW / f"dev_predictions_{k}.jsonl") for k in ("A", "B")}
    case_ids = sorted({r["case"] for rows in [*held.values(), *dev.values()] for r in rows})
    refs = references(case_ids)
    (RAW / "references.jsonl").write_text("".join(json.dumps(v, sort_keys=True) + "\n" for v in refs.values()), encoding="utf-8")

    report: dict = {"note": "post hoc; gold read only here, after inference and replay", "held_out": {}, "development": {}, "pooled": {}}
    for split, tables, conds in (("held_out", held, ["A", "A_named", "B", "B_run2"]), ("development", dev, ["A", "B"])):
        per_case: dict[str, dict] = defaultdict(dict)
        for c in conds:
            for case in sorted({r["case"] for r in tables[c]}):
                per_case[case][c] = score_rows([r for r in tables[c] if r["case"] == case], refs)
        report[split] = dict(per_case)
    # Pooled only within a dataset and template family, where aggregation is meaningful (same convention template).
    for family in ("noun", "pronoun", "table"):
        cases = [c for c in report["held_out"] if template_of(c) == family]
        report["pooled"][family] = {"cases": cases, **{c: score_rows([r for r in held[c] if r["case"] in cases], refs)
                                                        for c in ("A", "A_named", "B") if any(r["case"] in cases for r in held[c])}}
    report["variance_B_run1_vs_run2"] = variance(held["B"], held["B_run2"])
    report["disagreements_B"] = error_examples(held["B"], refs, limit=0)
    report["disagreements_A_named"] = error_examples(held["A_named"], refs, limit=0)
    dump(SUMMARY / "6_1_repair_quality.json", report)

    md = ["# 6.1 Intent-grounded repair quality: summary tables", "",
          "Generated by `backend/scripts/eurovis/score.py` from `raw/predictions_*.jsonl` and `raw/references.jsonl`.",
          "Reddit: the reference is the 2-of-3 annotator majority; 'Proposal = ref.' is AGREEMENT with it, not precision of the convention",
          "(see protocol policy_compatibility). MAmmoTab: CEA ground truth. Intervals: Wilson 95%, only for n >= 5, ignoring clustering by case.", ""]
    md += table_md("Held-out cases (A = deterministic on P1's reading; A_named = deterministic named general-sense target, nouns only; B = contextual run 1; B_run2 = variance replicate)", report["held_out"], ["A", "A_named", "B", "B_run2"])
    pooled = {f"{fam} ({len(v['cases'])} cases)": {c: v[c] for c in ("A", "A_named", "B") if c in v} for fam, v in report["pooled"].items() if v["cases"]}
    md += table_md("Pooled within template family (held-out only)", pooled, ["A", "A_named", "B"])
    md += table_md("Development cases (replay of earlier recordings; not evaluation evidence)", report["development"], ["A", "B"])
    v = report["variance_B_run1_vs_run2"]["total"]
    md += ["### P2 run-to-run variance (held-out)", "",
           f"Compared {v.get('compared', 0)} occurrences: applicability flips {v.get('applicability_flip', 0)}, outcome flips {v.get('outcome_flip', 0)}, "
           f"final label differs {v.get('final_label_differs', 0)}, selected target differs {v.get('selected_target_differs', 0)} of {v.get('both_selected', 0)} selected in both runs.", ""]
    (SUMMARY / "6_1_repair_quality.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
