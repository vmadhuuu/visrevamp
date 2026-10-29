"""Scoring (reads gold; runs only after outputs exist).

Correctness: a link L is correct iff L is in the occurrence's acceptable gold QIDs (after resolving
Wikidata redirects on both sides), and NIL is correct iff NIL is acceptable.

Boundary truth for a seed correction (target T) over the other occurrences of the population:
INCLUDE iff T is acceptable for that occurrence. Methods compared on identical seeds:
  llm_judge (B3), blanket (every same-key occurrence, B4), context_filter (adapter.context_group
  equal to the seed's, B5), and for agent-proposed seeds the B2 agent's own affected set.

Usage: python -I src/evaluate.py <ds> [<ds> ...]
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters import adapter_for  # noqa: E402
from common import CORPUS, GOLD, OUT, Wikidata, qid, read_jsonl, write_json  # noqa: E402

EVAL = OUT / "eval"
_wd: Wikidata | None = None
_canon: dict[str, str] = {}


def canon(entity: str | None) -> str | None:
    """Follow Wikidata redirects (merged items) so identical entities compare equal."""
    global _wd
    q = qid(entity)
    if not q:
        return None
    if q not in _canon:
        _wd = _wd or Wikidata()
        record = _wd.inspect(q)
        _canon[q] = record["id"] if record.get("exists") else q
    return _canon[q]


class Gold:
    def __init__(self, dataset: str):
        frame = pd.read_parquet(GOLD / dataset / "gold.parquet").set_index("occ_id")
        self.frame = frame

    def accept(self, occ_id: str) -> tuple[set[str], bool]:
        row = self.frame.loc[occ_id]
        return {c for q in row.gold_qids if (c := canon(q))}, bool(row.gold_nil)

    def correct(self, occ_id: str, link: str | None) -> bool:
        qids, nil = self.accept(occ_id)
        c = canon(link)
        return nil if c is None else c in qids


def _runs(name: str) -> list[dict[str, Any]]:
    rows = read_jsonl(OUT / "runs" / f"{name}.outputs.jsonl")
    latest: dict[str, dict[str, Any]] = {}
    for r in rows:  # keep the last completed attempt per task
        if r.get("final") or r["task_id"] not in latest:
            latest[r["task_id"]] = r
    return list(latest.values())


def _efficiency(runs: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [r for r in runs if r.get("usage")]
    if not ok:
        return {}
    return {"runs": len(ok), "cost_usd": round(sum(r["cost_usd"] for r in ok), 4), "mean_cost_usd": round(sum(r["cost_usd"] for r in ok) / len(ok), 4),
            "input_tokens": sum(r["usage"]["input_tokens"] for r in ok), "cached_input_tokens": sum(r["usage"]["cached_input_tokens"] for r in ok),
            "output_tokens": sum(r["usage"]["output_tokens"] for r in ok), "reasoning_tokens": sum(r["usage"].get("reasoning_tokens", 0) for r in ok),
            "tool_calls": sum(r.get("tool_calls", 0) for r in ok), "mean_tool_calls": round(sum(r.get("tool_calls", 0) for r in ok) / len(ok), 2),
            "mean_latency_s": round(sum(r.get("latency_s", 0) for r in ok) / len(ok), 1), "errors": sum(1 for r in runs if not r.get("final")),
            "models": dict(Counter(r.get("resolved_model") for r in ok))}


def _links(dataset: str, linker: str) -> dict[str, str | None]:
    frame = pd.read_parquet(CORPUS / dataset / f"initial_links_{linker}.parquet")
    return dict(zip(frame.occ_id, frame.initial_qid, strict=True))


def _validated(final_qid: str | None, run: dict[str, Any]) -> bool:
    return final_qid is None or final_qid in set(run.get("allowed_qids", []))


# --------------------------------------------------------------------------------------------
# B1 linking (+ B2a: replace initial links with B1 decisions)
# --------------------------------------------------------------------------------------------

def eval_linking(dataset: str, split: str, linker: str) -> dict[str, Any]:
    runs = _runs(f"{dataset}_link_{split}")
    if not runs:
        return {}
    gold, links = Gold(dataset), _links(dataset, linker)
    rows = []
    for r in runs:
        occ_id = r["task_id"].split(f":link:{split}:", 1)[1]
        final = r.get("final") or {}
        decision = final.get("decision", "error")
        pred = qid(final.get("entity_id")) if decision == "link" else None
        valid = decision != "link" or _validated(pred, r)
        qids, nil = gold.accept(occ_id)
        initial = links.get(occ_id)
        initial_ok = gold.correct(occ_id, initial)
        if decision in ("link", "nil") and valid:
            answered, ok = True, gold.correct(occ_id, pred)
        else:
            answered, ok = False, False
        repaired = pred if (decision in ("link", "nil") and valid) else initial  # B2a: relink-by-B1
        rows.append({"occ_id": occ_id, "decision": decision, "pred": pred, "valid": valid, "answered": answered, "correct": ok,
                     "gold": sorted(qids), "gold_nil": nil, "gold_linked": bool(qids), "initial": initial, "initial_correct": initial_ok,
                     "retrieved_gold": bool(qids & {canon(a) for a in r.get("allowed_qids", [])}),
                     "repaired_correct": gold.correct(occ_id, repaired), "confidence": final.get("self_reported_confidence"),
                     "evidence": final.get("evidence"), "what_would_resolve": final.get("what_would_resolve")})
    df = pd.DataFrame(rows)
    EVAL.mkdir(parents=True, exist_ok=True)
    df.to_csv(EVAL / f"{dataset}_link_{split}.csv", index=False)
    n, answered, correct = len(df), int(df.answered.sum()), int(df.correct.sum())
    precision = correct / answered if answered else 0.0
    recall = correct / n if n else 0.0

    def cat(r: Any) -> str:
        if r.correct:
            return "correct"
        if r.decision == "defer":
            return "defer"
        if not r.valid:
            return "invalid_qid"
        if r.decision == "nil" and r.gold_linked:
            return "nil_for_linked"
        if r.decision == "link" and not r.gold_linked:
            return "linked_for_nil"
        return "wrong_entity"

    df["category"] = df.apply(cat, axis=1)
    linked, nils = df[df.gold_linked], df[~df.gold_linked]
    fixed = int(((~df.initial_correct) & df.repaired_correct).sum())
    broken = int((df.initial_correct & ~df.repaired_correct).sum())
    return {
        "n": n, "accuracy_defer_as_wrong": round(recall, 4), "answered": answered, "precision_answered": round(precision, 4),
        "semtab_f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "gold_linked_n": len(linked), "gold_linked_accuracy": round(float(linked.correct.mean()), 4) if len(linked) else None,
        "gold_nil_n": len(nils), "gold_nil_accuracy": round(float(nils.correct.mean()), 4) if len(nils) else None,
        "candidate_retrieval_coverage_linked": round(float(linked.retrieved_gold.mean()), 4) if len(linked) else None,
        "categories": dict(Counter(df.category)), "confidence_vs_correct": {k: dict(Counter(g.correct)) for k, g in df.groupby("confidence")},
        "initial_linker_accuracy": round(float(df.initial_correct.mean()), 4),
        "b2a_relink_by_b1": {"fixed": fixed, "broken": broken, "net": fixed - broken, "final_accuracy": round(float(df.repaired_correct.mean()), 4)},
        "efficiency": _efficiency(runs),
    }


# --------------------------------------------------------------------------------------------
# B2 population repair
# --------------------------------------------------------------------------------------------

def _repair_finals(run: dict[str, Any], occ_ids: list[str], links: dict[str, str | None]) -> tuple[dict[str, str | None], list[dict[str, Any]]]:
    final_links = {o: links.get(o) for o in occ_ids}
    groups = []
    seen: set[str] = set()
    for g in (run.get("final") or {}).get("groups", []):
        members = [o for o in g["occurrence_ids"] if o in final_links and o not in seen]
        seen.update(members)
        target = qid(g.get("entity_id")) if g["action"] == "relink" else None
        valid = g["action"] != "relink" or (target is not None and _validated(target, run))
        if g["action"] == "relink" and valid:
            for o in members:
                final_links[o] = target
        elif g["action"] == "nil":
            for o in members:
                final_links[o] = None
        groups.append({**g, "members": members, "target": target, "valid": valid})
    return final_links, groups


def eval_repair(dataset: str, split: str, linker: str, tasks: list[dict[str, Any]]) -> dict[str, Any]:
    runs = {r["task_id"]: r for r in _runs(f"{dataset}_repair_{split}")}
    if not runs:
        return {}
    gold, links = Gold(dataset), _links(dataset, linker)
    adapter = adapter_for(dataset)
    occ = pd.read_parquet(CORPUS / dataset / "occurrences.parquet").set_index("occ_id", drop=False)
    rows, per_pop, agent_seeds = [], [], []
    for t in tasks:
        run = runs.get(t["task_id"])
        if not run or not run.get("final"):
            continue
        finals, groups = _repair_finals(run, t["occ_ids"], links)
        before = {o: gold.correct(o, links.get(o)) for o in t["occ_ids"]}
        after = {o: gold.correct(o, finals[o]) for o in t["occ_ids"]}
        changed = [o for o in t["occ_ids"] if canon(finals[o]) != canon(links.get(o))]
        for o in t["occ_ids"]:
            rows.append({"population": t["population_key"], "stratum": t["stratum"], "occ_id": o, "initial": links.get(o), "final": finals[o],
                         "before": before[o], "after": after[o], "changed": o in changed, "gold": sorted(gold.accept(o)[0]), "gold_nil": gold.accept(o)[1]})
        fixed = sum(1 for o in changed if not before[o] and after[o])
        broken = sum(1 for o in changed if before[o] and not after[o])
        per_pop.append({"population": t["population_key"], "stratum": t["stratum"], "n": len(t["occ_ids"]), "correct_before": sum(before.values()),
                        "correct_after": sum(after.values()), "changed": len(changed), "fixed": fixed, "broken": broken, "wrong_to_wrong": len(changed) - fixed - broken,
                        "groups": len(groups), "proposals": sum(1 for g in groups if g["action"] in ("relink", "nil")),
                        "applied": sum(1 for g in groups if g["action"] in ("relink", "nil") and g["valid"]),
                        "deferred_occurrences": sum(len(g["members"]) for g in groups if g["action"] == "defer"),
                        "cost_usd": run["cost_usd"], "tool_calls": run.get("tool_calls")})
        by_target: dict[str, list[str]] = {}  # agent-proposed seeds: one affected set per proposed target
        for g in groups:
            if g["action"] == "relink" and g["valid"] and g["members"]:
                by_target.setdefault(canon(g["target"]), []).extend(g["members"])
        for target, members in by_target.items():
            changed_members = sorted(o for o in members if canon(links.get(o)) != target)
            if not changed_members:
                continue
            seed = changed_members[0]
            agent_seeds.append({"population": t["population_key"], "stratum": t["stratum"], "seed_occ_id": seed, "target": target,
                                "agent_set": [o for o in members if o != seed], "occ_ids": t["occ_ids"]})
    df = pd.DataFrame(rows)
    df.to_csv(EVAL / f"{dataset}_repair_{split}.csv", index=False)
    pops = pd.DataFrame(per_pop)
    pops.to_csv(EVAL / f"{dataset}_repair_{split}_populations.csv", index=False)
    summary: dict[str, Any] = {}
    for stratum, g in [("all", pops)] + list(pops.groupby("stratum")):
        d = df[df.stratum == stratum] if stratum != "all" else df
        changed = int(g.changed.sum())
        summary[stratum] = {"populations": len(g), "occurrences": int(g.n.sum()), "correct_before": int(g.correct_before.sum()), "correct_after": int(g.correct_after.sum()),
                            "accuracy_before": round(float(d.before.mean()), 4), "accuracy_after": round(float(d.after.mean()), 4),
                            "fixed": int(g.fixed.sum()), "broken": int(g.broken.sum()), "net": int(g.fixed.sum() - g.broken.sum()), "changed": changed,
                            "harmful_change_rate": round(float(g.broken.sum()) / changed, 4) if changed else None,
                            "proposals": int(g.proposals.sum()), "applied": int(g.applied.sum()), "deferred_occurrences": int(g.deferred_occurrences.sum()),
                            "cost_usd": round(float(g.cost_usd.sum()), 4),
                            "cost_per_net_repair_usd": round(float(g.cost_usd.sum()) / (g.fixed.sum() - g.broken.sum()), 4) if g.fixed.sum() > g.broken.sum() else None}
    summary["efficiency"] = _efficiency(list(runs.values()))
    boundary = eval_boundary_seeds(dataset, agent_seeds, gold, links, adapter, occ, llm=None, label="agent_seed")
    return {"summary": summary, "agent_seed_boundaries": boundary}


# --------------------------------------------------------------------------------------------
# Boundary comparison (B3 LLM judge, B4 blanket, B5 contextual filter)
# --------------------------------------------------------------------------------------------

def _set_metrics(pred: set[str], truth: set[str], universe: list[str], deferred: set[str], before: dict[str, bool]) -> dict[str, Any]:
    tp, fp, fn = len(pred & truth), len(pred - truth), len(truth - pred)
    p = tp / len(pred) if pred else None
    r = tp / len(truth) if truth else None
    return {"tp": tp, "fp_incorrect_inclusions": fp, "fn_incorrect_exclusions": fn, "tn": len(universe) - tp - fp - fn, "deferred": len(deferred),
            "precision": p, "recall": r, "f1": (2 * p * r / (p + r)) if p and r else (0.0 if (p == 0 or r == 0) else None),
            "fixed": sum(1 for o in pred & truth if not before[o]), "broken": sum(1 for o in pred - truth if before[o]),
            "wrong_to_wrong": sum(1 for o in pred - truth if not before[o])}


def eval_boundary_seeds(dataset: str, seeds: list[dict[str, Any]], gold: Gold, links: dict, adapter: Any, occ: pd.DataFrame,
                        llm: dict[str, dict[str, Any]] | None, label: str) -> dict[str, Any]:
    per_seed, totals = [], {}
    for s in seeds:
        missing_ids = 0
        target = canon(s["target"])
        # Only occurrences whose current link differs from the target can be changed by the correction.
        others = [o for o in s["occ_ids"] if o != s["seed_occ_id"] and canon(links.get(o)) != target]
        truth = {o for o in others if target in gold.accept(o)[0]}
        before = {o: gold.correct(o, links.get(o)) for o in others}
        seed_group = adapter.context_group(occ.loc[s["seed_occ_id"]])
        methods = {"blanket": (set(others), set()),
                   "context_filter": ({o for o in others if adapter.context_group(occ.loc[o]) == seed_group}, set())}
        if "agent_set" in s:
            methods["agent_repair_boundary"] = (set(s["agent_set"]), set())
        if llm is not None:
            run = llm.get(s["population"])
            if run and run.get("final"):
                decisions = {d["occurrence_id"]: d["decision"] for d in run["final"]["decisions"]}
                # An occurrence the judge omitted is treated as not included (its link is preserved).
                methods["llm_judge"] = ({o for o in others if decisions.get(o) == "INCLUDE"}, {o for o in others if decisions.get(o) == "DEFER"})
                missing_ids = sum(1 for o in others if o not in decisions)
        row = {"population": s["population"], "stratum": s.get("stratum"), "seed": s["seed_occ_id"], "target": s["target"], "others": len(others),
               "truth_include": len(truth), "initial_correct_others": sum(before.values()), "llm_judge_missing_ids": missing_ids if llm is not None else None}
        for name, (pred, deferred) in methods.items():
            m = _set_metrics(pred, truth, others, deferred, before)
            row[name] = m
            t = totals.setdefault(name, Counter())
            t.update({k: v for k, v in m.items() if isinstance(v, int)})
        per_seed.append(row)
    pooled = {}
    for name, t in totals.items():
        p = t["tp"] / (t["tp"] + t["fp_incorrect_inclusions"]) if t["tp"] + t["fp_incorrect_inclusions"] else None
        r = t["tp"] / (t["tp"] + t["fn_incorrect_exclusions"]) if t["tp"] + t["fn_incorrect_exclusions"] else None
        pooled[name] = {**t, "micro_precision": p, "micro_recall": r, "micro_f1": (2 * p * r / (p + r)) if p and r else None, "net": t["fixed"] - t["broken"]}
    write_json(EVAL / f"{dataset}_boundary_{label}.json", {"per_seed": per_seed, "pooled_within_dataset": pooled})
    return {"seeds": len(per_seed), "pooled_within_dataset": pooled}


def eval_oracle_boundary(dataset: str, split: str, linker: str) -> dict[str, Any]:
    tasks = read_jsonl(OUT / "tasks" / f"{dataset}_boundary_oracle_{split}.jsonl")
    if not tasks:
        return {}
    runs = {r["task_id"]: r for r in _runs(f"{dataset}_boundary_oracle_{split}")}
    llm = {t["population_key"]: runs.get(t["task_id"]) for t in tasks}
    seeds = [{"population": t["population_key"], "stratum": t["stratum"], "seed_occ_id": t["seed_occ_id"], "target": t["proposed_target"], "occ_ids": t["occ_ids"]} for t in tasks]
    occ = pd.read_parquet(CORPUS / dataset / "occurrences.parquet").set_index("occ_id", drop=False)
    result = eval_boundary_seeds(dataset, seeds, Gold(dataset), _links(dataset, linker), adapter_for(dataset), occ, llm, label=f"oracle_seed_{split}")
    result["efficiency"] = _efficiency([r for r in runs.values()])
    return result


LINKER = {"aida": "rel", "toughtables": "lookup", "biodivtab": "lookup"}


def main(datasets: list[str], split: str = "heldout") -> None:
    EVAL.mkdir(parents=True, exist_ok=True)
    report = {}
    for dataset in datasets:
        linker = LINKER[dataset]
        repair_tasks = read_jsonl(OUT / "tasks" / f"{dataset}_repair_{split}.jsonl")
        report[dataset] = {"linking_b1": eval_linking(dataset, split, linker),
                           "repair_b2": eval_repair(dataset, split, linker, repair_tasks),
                           "boundary_oracle_seed": eval_oracle_boundary(dataset, split, linker)}
    write_json(EVAL / f"summary_{split}.json", report)
    print(json.dumps(report, indent=1, default=str)[:6000])


if __name__ == "__main__":
    args = sys.argv[1:]
    split = "heldout"
    if args and args[0] in ("--dev", "--heldout"):
        split = args.pop(0).removeprefix("--")
    main(args or ["aida", "toughtables", "biodivtab"], split)
