"""Scores the FILLED independent-adjudication sheets (evaluation/eurovis/final-corrections/adjudication-package/).

Reads reviewer_A/ and reviewer_B/ (as the reviewers filled them) and, after the agreement step, optional resolution
sheets (resolution/<sheet>.csv: the same columns, one row per disagreement, both originals kept in the reviewers'
files). It never fills a judgment. It reports, per sheet:
  S1  referents (155 Reddit, first-evaluation held-out = Revision 1 development): Cohen's kappa on the referent; per
      condition (O = first evaluation B run 1, R = Revision 1, A_named), convention-relative: proposals correct, erroneous
      current links corrected, correct current links broken;
  S2  Revision 1 held-out X/Y (unblinded only here, with keys/KEY_S2): per condition correct / incorrect / cannot_tell,
      harmful; kappa on each judgment;
  S3  NIL correctness, from S3 where judged, else from the S1 referent of the same occurrence (keys/overlaps.json);
  S4  refinement ratings: tallies, kappa on "faithful";
  S5  intent fidelity: kappa; each reviewer vs the assistant's sealed label; the fidelity detector's recall and
      precision against the reviewers' labels (departure = any verdict other than consistent);
  S6  failure sources: kappa; the router (Revision 1 routing on the first evaluation's traces) and the assistant's sealed
      label against the reviewers' labels (F14 flagged).
Status is "complete" only when both reviewers filled every row of a sheet and every disagreement has a resolution.
Output: evaluation/eurovis/final-corrections/summary/adjudication_scores.json.

    cd backend && .venv/bin/python -I scripts/eurovis/final_corrections/score_adjudication.py
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parents[2].parent / "evaluation" / "eurovis"
REVISION = EVAL / "revision1"
PACKAGE = EVAL / "final-corrections" / "adjudication-package"
OUT = EVAL / "final-corrections" / "summary" / "adjudication_scores.json"
REVIEWERS = ("reviewer_A", "reviewer_B")
JUDGED = {"S1_referents_reddit": ("referent_qid", "referent_is_none", "cannot_tell"), "S2_r1_heldout_XY": ("X_under_convention", "Y_under_convention", "harmful"),
          "S3_r1_nil": ("correct_under_convention",), "S4_refinements_6_2_ratings": ("faithful", "supported", "meaningful", "overgeneralized"),
          "S5_intent_fidelity": ("verdict",), "S6_failure_sources": ("true_source",)}
ITEM = {"S4_refinements_6_2_ratings": "scenario"}


def read(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def filled(row: dict, sheet: str) -> bool:
    return any((row.get(field) or "").strip() for field in JUDGED[sheet])


def kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa for two raters over the same items (categorical)."""
    if not a or len(a) != len(b):
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if expected == 1 else round((observed - expected) / (1 - expected), 3)


def referent(row: dict) -> str | None:
    if (row.get("cannot_tell") or "").strip():
        return "cannot_tell"
    if (row.get("referent_is_none") or "").strip():
        return "nil:"
    q = (row.get("referent_qid") or "").strip()
    return f"entity:{q}" if q else None


def sheet_rows(sheet: str) -> dict[str, dict[str, dict]]:
    key = ITEM.get(sheet, "item")
    return {reviewer: {r[key]: r for r in read(PACKAGE / reviewer / f"{sheet}.csv")} for reviewer in REVIEWERS}


def agreement(sheet: str, value) -> dict:
    """Both reviewers' values per item, kappa, the disagreements, and the resolved value where resolution exists."""
    rows = sheet_rows(sheet)
    a, b = rows["reviewer_A"], rows["reviewer_B"]
    items = sorted(a)
    done = {r: sum(filled(rows[r][i], sheet) for i in items if i in rows[r]) for r in REVIEWERS}
    both = [i for i in items if i in b and filled(a[i], sheet) and filled(b[i], sheet)]
    va, vb = [value(a[i]) for i in both], [value(b[i]) for i in both]
    disagreements = [i for i, x, y in zip(both, va, vb, strict=True) if x != y]
    resolution = {r[ITEM.get(sheet, "item")]: r for r in read(PACKAGE / "resolution" / f"{sheet}.csv")}
    final = {i: (value(resolution[i]) if i in resolution else (x if x == y else None)) for i, x, y in zip(both, va, vb, strict=True)}
    complete = bool(items) and all(done[r] == len(items) for r in REVIEWERS) and all(i in resolution for i in disagreements)
    return {"items": len(items), "filled": done, "both_filled": len(both), "kappa": kappa([str(x) for x in va], [str(y) for y in vb]),
            "percent_agreement": round(sum(x == y for x, y in zip(va, vb, strict=True)) / len(both), 3) if both else None,
            "disagreements": disagreements, "resolved": sum(1 for i in disagreements if i in resolution),
            "status": "complete" if complete else "not started" if not any(done.values()) else "in progress",
            "_final": final, "_by_reviewer": {"reviewer_A": {i: value(a[i]) for i in items if filled(a[i], sheet)},
                                              "reviewer_B": {i: value(b[i]) for i in items if i in b and filled(b[i], sheet)}}}


def predictions() -> dict[str, dict[str, dict]]:
    def jsonl(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []
    return {"O": {r["occurrence_id"]: r for r in jsonl(EVAL / "raw" / "predictions_B.jsonl")},
            "R": {r["occurrence_id"]: r for r in jsonl(REVISION / "raw" / "predictions_R.jsonl")},
            "A_named": {r["occurrence_id"]: r for r in jsonl(EVAL / "raw" / "predictions_A_named.jsonl")}}


def final_label(row: dict) -> str:
    return row["proposal"] if row["outcome"] == "proposed_repair" else row["baseline"]


def condition_scores(referents: dict[str, str | None], preds: dict[str, dict]) -> dict:
    out = {"proposals_correct": [0, 0], "erroneous_current_corrected": [0, 0], "correct_current_broken": [0, 0], "cannot_tell": 0}
    for oid, ref in referents.items():
        row = preds.get(oid)
        if row is None or ref is None:
            continue
        if ref == "cannot_tell":
            out["cannot_tell"] += 1
            continue
        proposed = row["outcome"] == "proposed_repair"
        if proposed:
            out["proposals_correct"][1] += 1
            out["proposals_correct"][0] += final_label(row) == ref
        if row["baseline"] != ref:
            out["erroneous_current_corrected"][1] += 1
            out["erroneous_current_corrected"][0] += final_label(row) == ref
        else:
            out["correct_current_broken"][1] += 1
            out["correct_current_broken"][0] += final_label(row) != ref
    return {k: (f"{v[0]}/{v[1]}" if isinstance(v, list) else v) for k, v in out.items()}


def main() -> None:
    keys = {name: json.loads((PACKAGE / "keys" / name).read_text()) for name in ("KEY_S2_r1_heldout.json", "KEY_S5_intent_fidelity.json", "KEY_S6_failure_sources.json", "overlaps.json")}
    preds = predictions()
    report: dict = {"note": "Convention-relative judgments by independent human reviewers. Nothing here is filled by a model or by the authors' assistant."}
    # S1
    s1 = agreement("S1_referents_reddit", referent)
    oid_of = {r["item"]: r["occurrence_id"] for r in read(PACKAGE / "reviewer_A" / "S1_referents_reddit.csv")}
    s1["conditions"] = {reviewer: {c: condition_scores({oid_of[i]: v for i, v in values.items()}, preds[c]) for c in preds}
                        for reviewer, values in [*s1["_by_reviewer"].items(), ("resolved", s1["_final"])]}
    report["S1_referents_reddit"] = s1
    # S2
    s2x = agreement("S2_r1_heldout_XY", lambda r: (r.get("X_under_convention") or "").strip())
    s2y = agreement("S2_r1_heldout_XY", lambda r: (r.get("Y_under_convention") or "").strip())
    s2h = agreement("S2_r1_heldout_XY", lambda r: (r.get("harmful") or "").strip())
    per_condition: dict = {}
    for reviewer in (*REVIEWERS, "resolved"):
        xs = s2x["_final"] if reviewer == "resolved" else s2x["_by_reviewer"][reviewer]
        ys = s2y["_final"] if reviewer == "resolved" else s2y["_by_reviewer"][reviewer]
        hs = s2h["_final"] if reviewer == "resolved" else s2h["_by_reviewer"][reviewer]
        tally: dict = {"O": Counter(), "R": Counter()}
        for item, key in keys["KEY_S2_r1_heldout.json"].items():
            for side, values in (("X", xs), ("Y", ys)):
                if values.get(item):
                    tally[key[side]][values[item]] += 1
            harmful = hs.get(item)
            if harmful in ("X", "Y"):
                tally[key[harmful]]["harmful"] += 1
            elif harmful == "both":
                tally["O"]["harmful"] += 1
                tally["R"]["harmful"] += 1
        per_condition[reviewer] = {c: dict(v) for c, v in tally.items()}
    report["S2_r1_heldout_XY"] = {"X": {k: v for k, v in s2x.items() if not k.startswith("_")}, "Y": {k: v for k, v in s2y.items() if not k.startswith("_")},
                                  "harmful": {k: v for k, v in s2h.items() if not k.startswith("_")}, "per_condition": per_condition}
    # S3 (from S3 where judged, else from S1's referent of the same occurrence)
    s3 = agreement("S3_r1_nil", lambda r: (r.get("correct_under_convention") or "").strip())
    derived = {}
    s1_item_of_oid = {v: k for k, v in oid_of.items()}
    for nil_item, overlap in keys["overlaps.json"]["S3_answered_by_S1"].items():
        for reviewer in (*REVIEWERS, "resolved"):
            judged = (s3["_final"] if reviewer == "resolved" else s3["_by_reviewer"][reviewer]).get(nil_item)
            ref = (s1["_final"] if reviewer == "resolved" else s1["_by_reviewer"].get(reviewer, {})).get(s1_item_of_oid.get(overlap["occurrence_id"], ""))
            from_s1 = None if ref is None else "cannot_tell" if ref == "cannot_tell" else "correct" if ref == "nil:" else "incorrect"
            derived.setdefault(nil_item, {})[reviewer] = {"S3": judged or None, "from_S1": from_s1, "used": judged or from_s1}
    report["S3_r1_nil"] = {**{k: v for k, v in s3.items() if not k.startswith("_")}, "per_item": derived}
    # S4
    s4 = agreement("S4_refinements_6_2_ratings", lambda r: (r.get("faithful") or "").strip())
    report["S4_refinements_6_2_ratings"] = {k: v for k, v in s4.items() if not k.startswith("_")}
    # S5
    s5 = agreement("S5_intent_fidelity", lambda r: (r.get("verdict") or "").strip())
    detector = {f"{x['case']}:{x['id']}:{x['set']}": x.get("predicted") for x in json.loads((REVISION / "raw" / "fidelity_items.json").read_text())}
    k5 = keys["KEY_S5_intent_fidelity.json"]
    s5_vs: dict = {}
    for reviewer in (*REVIEWERS, "resolved"):
        labels = s5["_final"] if reviewer == "resolved" else s5["_by_reviewer"][reviewer]
        labels = {i: v for i, v in labels.items() if v and v != "cannot_tell"}
        departures = {i for i, v in labels.items() if v != "consistent"}
        flagged = {i for i in labels if (detector.get(f"{k5[i]['case']}:{k5[i]['id']}:{k5[i]['set']}") or "consistent") != "consistent"}
        s5_vs[reviewer] = {"judged": len(labels), "agrees_with_assistant_label": sum(v == k5[i]["assistant_label"] for i, v in labels.items()),
                           "detector_recall": f"{len(departures & flagged)}/{len(departures)}", "detector_precision": f"{len(departures & flagged)}/{len(flagged)}",
                           "by_set": {s: f"{sum(1 for i in departures & flagged if k5[i]['set'] == s)}/{sum(1 for i in departures if k5[i]['set'] == s)}" for s in ("authentic", "constructed")}}
    report["S5_intent_fidelity"] = {**{k: v for k, v in s5.items() if not k.startswith("_")}, "against_reviewers": s5_vs}
    # S6
    s6 = agreement("S6_failure_sources", lambda r: (r.get("true_source") or "").strip())
    routed = {x["id"]: x["routed_source"] for x in json.loads((REVISION / "raw" / "routing.json").read_text())}
    k6 = keys["KEY_S6_failure_sources.json"]
    s6_vs = {}
    for reviewer in (*REVIEWERS, "resolved"):
        labels = s6["_final"] if reviewer == "resolved" else s6["_by_reviewer"][reviewer]
        labels = {i: v for i, v in labels.items() if v and v != "cannot_tell"}
        s6_vs[reviewer] = {"judged": len(labels), "router_correct": f"{sum(routed[k6[i]['id']] == v for i, v in labels.items())}/{len(labels)}",
                           "assistant_label_agrees": f"{sum(k6[i]['assistant_true_source'] == v for i, v in labels.items())}/{len(labels)}",
                           "F14": next(({"reviewer": v, "assistant": k6[i]["assistant_true_source"], "router": routed["F14"]} for i, v in labels.items() if k6[i]["id"] == "F14"), None)}
    report["S6_failure_sources"] = {**{k: v for k, v in s6.items() if not k.startswith("_")}, "against_reviewers": s6_vs}
    for sheet in ("S1_referents_reddit",):
        report[sheet] = {k: v for k, v in report[sheet].items() if not k.startswith("_")}
    statuses = {k: (v.get("status") or v.get("X", {}).get("status")) for k, v in report.items() if isinstance(v, dict) and k.startswith("S")}
    report["status"] = statuses
    report["adjudication_complete"] = all(s == "complete" for s in statuses.values())
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"status": statuses, "adjudication_complete": report["adjudication_complete"]}, indent=1))


if __name__ == "__main__":
    main()
