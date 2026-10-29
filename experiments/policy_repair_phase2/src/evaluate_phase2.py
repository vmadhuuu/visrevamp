"""Evaluate conditions A-F on one task set. Reads gold (evaluation only).

Gold accuracy and policy compliance are separate:
  * gold metrics come from the AIDA references (redirects resolved);
  * compliance is labelled by hand in outputs/eval/<stem>.compliance_labels.csv for every outcome that
    disagrees with gold (agreeing outcomes are counted compliant; this is stated in the reports).
E+oracle is a POLICY-ORACLE DIAGNOSTIC: for populations where E raised a material policy question,
C's links (the explicit policy) are substituted, as if the question had been answered with it.

Usage: python -I src/evaluate_phase2.py <tasks.jsonl> <links.parquet>
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT.parent / "general_entity_link_repair"
sys.path.insert(0, str(P1 / "src"))
from adapters import TextAdapter  # noqa: E402
from common import CORPUS, read_jsonl  # noqa: E402
from evaluate import Gold, _repair_finals, canon  # noqa: E402

RUNS = ROOT / "outputs" / "runs"
EVAL = ROOT / "outputs" / "eval"
CONDS = ("A", "B", "C", "D", "E")


def latest(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in read_jsonl(path):
        if r.get("final") or r["task_id"] not in out:
            out[r["task_id"]] = r
    return out


def summarize(rows: list[dict], costs: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {}
    changed = [r for r in rows if r["changed"]]
    fixed = sum(1 for r in changed if not r["before"] and r["after"])
    broken = sum(1 for r in changed if r["before"] and not r["after"])
    out = {"occurrences": n, "initial_accuracy": round(sum(r["before"] for r in rows) / n, 4), "final_accuracy": round(sum(r["after"] for r in rows) / n, 4),
           "changed": len(changed), "fixed": fixed, "broken": broken, "wrong_to_wrong": len(changed) - fixed - broken, "net": fixed - broken,
           "harmful_change_rate": round(broken / len(changed), 4) if changed else None, "deferred_occurrences": sum(r.get("deferred", False) for r in rows)}
    if costs:
        cost = sum(c.get("cost_usd", 0) for c in costs)
        out |= {"cost_usd": round(cost, 4), "runs": len(costs), "errors": sum(1 for c in costs if not c.get("final")),
                "input_tokens": sum(c.get("usage", {}).get("input_tokens", 0) for c in costs), "output_tokens": sum(c.get("usage", {}).get("output_tokens", 0) for c in costs),
                "tool_calls": sum(c.get("tool_calls", 0) or 0 for c in costs), "mean_latency_s": round(sum(c.get("latency_s", 0) for c in costs) / len(costs), 1),
                "cost_per_net_repair_usd": round(cost / (fixed - broken), 4) if fixed > broken else None}
    return out


def main(tasks_path: str, links_path: str) -> None:
    stem = Path(tasks_path).stem
    tasks = read_jsonl(Path(tasks_path))
    frame = pd.read_parquet(links_path)
    links = {o: (q if isinstance(q, str) else None) for o, q in zip(frame.occ_id, frame.initial_qid, strict=True)}
    gold = Gold("aida")
    occ = pd.read_parquet(CORPUS / "aida" / "occurrences.parquet").set_index("occ_id", drop=False)
    train_keys = set(occ[occ.benchmark_split == "train"].cons_key)
    prompt_surfaces = {c: set() for c in CONDS}
    for c in CONDS:
        p = ROOT / "prompts" / f"repair_{c}_v1.txt"
        if p.exists():
            text = p.read_text().lower()
            prompt_surfaces[c] = {t["population_key"] for t in tasks if f" {t['population_key']} " in f" {text} " or f"'{t['population_key']}'" in text}
    runs = {c: latest(RUNS / f"{stem}.{c}.outputs.jsonl") for c in CONDS}
    rule = defaultdict(dict)
    for r in read_jsonl(RUNS / f"{stem}.F.outputs.jsonl"):
        rule[r["population_key"]][r["occ_id"]] = r["final"]
    per_occ = []
    questions = []
    finals: dict[str, dict[str, dict]] = {c: {} for c in (*CONDS, "F", "E+oracle")}
    deferred: dict[str, set] = {c: set() for c in CONDS}
    for t in tasks:
        key = t["population_key"]
        for c in CONDS:
            run = runs[c].get(f"{t['task_id']}|{c}")
            if run and run.get("final"):
                f, groups = _repair_finals(run, t["occ_ids"], links)
                deferred[c] |= {o for g in groups if g["action"] == "defer" for o in g["members"]}
                finals[c][key] = f
                if c == "E":
                    for q in run["final"].get("policy_questions", []):
                        questions.append({"population": key, "category": t.get("category"), **q})
        if key in rule:
            finals["F"][key] = {o: rule[key].get(o, links.get(o)) for o in t["occ_ids"]}
        material = any(q["population"] == key and q["material"] for q in questions)
        if key in finals["E"]:
            finals["E+oracle"][key] = finals["C"].get(key, finals["E"][key]) if material else finals["E"][key]
    for t in tasks:
        key = t["population_key"]
        for o in t["occ_ids"]:
            before = gold.correct(o, links.get(o))
            for c, by_pop in finals.items():
                if key not in by_pop:
                    continue
                f = by_pop[key][o]
                per_occ.append({"condition": c, "population": key, "category": t.get("category"), "occ_id": o, "mention": occ.loc[o].mention,
                                "initial": links.get(o), "final": f, "before": before, "after": gold.correct(o, f), "changed": canon(f) != canon(links.get(o)),
                                "deferred": o in deferred.get(c, set()), "surface_in_train": key in train_keys,
                                "surface_in_prompt": key in prompt_surfaces.get(c.split("+")[0], set()), "gold": sorted(gold.accept(o)[0]) or ["NIL"]})
    df = pd.DataFrame(per_occ)
    EVAL.mkdir(parents=True, exist_ok=True)
    df.to_csv(EVAL / f"{stem}.per_occurrence.csv", index=False)
    costs = {c: list(runs[c].values()) for c in CONDS}
    report: dict = {"by_condition": {}, "by_category": {}, "by_surface": {}}
    for c in finals:
        rows = df[df.condition == c].to_dict("records")
        report["by_condition"][c] = summarize(rows, costs.get(c, []))
        for cat, g in df[df.condition == c].groupby("category"):
            report["by_category"].setdefault(cat, {})[c] = summarize(g.to_dict("records"), [])
        for flag, g in df[df.condition == c].groupby("surface_in_train"):
            report["by_surface"].setdefault("surface_in_train" if flag else "surface_not_in_train", {})[c] = summarize(g.to_dict("records"), [])
    # E analysis: material questions vs whether the policy changed anything / whether A was already right
    a = df[df.condition == "A"].set_index("occ_id")
    cdf = df[df.condition == "C"].set_index("occ_id")
    qa = []
    for q in questions:
        ids = [o for o in q["affected_occurrence_ids"] if o in a.index]
        a_wrong = int((~a.loc[ids].after).sum()) if ids else 0
        c_diff = int(sum(canon(a.loc[o].final) != canon(cdf.loc[o].final) for o in ids if o in cdf.index))
        qa.append({**q, "n_affected": len(ids), "A_wrong_on_affected": a_wrong, "C_differs_from_A_on_affected": c_diff,
                   "diagnostic": "useful" if (a_wrong and q["material"]) else ("unnecessary" if q["material"] and not a_wrong else "non-material")})
    flagged = {o for q in questions for o in q["affected_occurrence_ids"]}
    convention_errors = [o for o in a.index if not a.loc[o].after and o in cdf.index and cdf.loc[o].after]
    report["clarification"] = {"questions": len(questions), "material": sum(q["material"] for q in questions),
                               "populations_with_material_question": len({q["population"] for q in questions if q["material"]}),
                               "diagnostic_counts": dict(Counter(x["diagnostic"] for x in qa)),
                               "A_errors_fixed_by_C": len(convention_errors), "of_which_flagged_by_E": sum(o in flagged for o in convention_errors),
                               "missed_clarification_opportunities": sum(o not in flagged for o in convention_errors)}
    (EVAL / f"{stem}.clarification_questions.json").write_text(json.dumps(qa, indent=1, ensure_ascii=False))
    # compliance worksheet: every gold-disagreeing outcome under policy-bearing conditions
    ta = TextAdapter("aida")
    sheet = df[(df.condition.isin(["A", "B", "C", "D", "E", "E+oracle", "F"])) & ~df.after].copy()
    sheet["sentence"] = [ta.render(occ.loc[o], "compact")["sentence_with_mention_marked"][:300] for o in sheet.occ_id]
    sheet.to_csv(EVAL / f"{stem}.compliance_worksheet.csv", index=False)
    labels_path = EVAL / f"{stem}.compliance_labels.csv"
    if labels_path.exists():
        labels = pd.read_csv(labels_path)
        lab = {(r.condition, r.occ_id): r.compliant for r in labels.itertuples()}
        comp = {}
        for c in ("A", "B", "C", "D", "E", "E+oracle", "F"):
            sub = df[df.condition == c]
            dis = sub[~sub.after]
            noncomp = sum(1 for o in dis.occ_id if lab.get((c, o)) == "no")
            policy_right_gold_wrong = sum(1 for o in dis.occ_id if lab.get((c, o)) == "yes")
            comp[c] = {"occurrences": len(sub), "gold_disagreements": len(dis), "labelled": sum((c, o) in lab for o in dis.occ_id),
                       "non_compliant": noncomp, "deferred_against_policy": sum(1 for o in dis.occ_id if lab.get((c, o)) == "deferred"), "compliant_but_gold_disagrees": policy_right_gold_wrong,
                       "compliance_rate_vs_explicit_policy": round(1 - noncomp / len(sub), 4) if len(sub) else None}
        report["policy_compliance"] = comp
    (EVAL / f"{stem}.summary.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(report["by_condition"], indent=1))
    print(json.dumps(report["clarification"], indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
