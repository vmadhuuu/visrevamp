"""Extract inspectable qualitative cases from the logged runs (reads gold; no API calls).

Collections (all on the 'llm' pool, trial seed 11, so every arm saw the same judgments):
  human_guided_beyond_agent   error left by the conservative agent (A) but fixed by *propagation*
                              from a reviewer seed (C3 or E), not by the seed itself
  boundary_protects           correct reference label damaged by an unrestricted arm (D0/D1g/D2n)
                              but left untouched by VisRevamp C3
  agent_sufficient            population in which A alone fixed every error without damage
Explanations are generated from logged fields only.

Run: python -I src/qualitative.py s2abel aida
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, TEXT_DATASETS, read_jsonl, write_jsonl
from evaluate import judgments_for
from evaluate_llm import outcome_E
from features import entity_card
from llm_arms import LLM_OUT, outcomes_A
from methods import blanket, emb_threshold, knn_lp, visrevamp
from protocol import gold_labels, pool

SEED, BUDGETS = 11, (10, 20)


def _agent_reasons(ds: str) -> dict[str, dict]:
    out = {}
    for rec in read_jsonl(LLM_OUT / f"A_{ds}.jsonl"):
        verdicts = {v["id"]: v for v in (((rec.get("verify") or {}).get("output") or {}).get("verdicts") or [])}
        for d in ((rec["audit"].get("output") or {}).get("decisions") or []):
            mid = rec["ids"].get(d["id"])
            if mid:
                out[mid] = {"action": d["action"], "label": rec["codebook"].get(d["label"], d["label"]), "confidence": d["confidence"],
                            "reason": d["reason"], "verifier": verdicts.get(d["id"], {}).get("verdict")}
    return out


def _context(ds: str, r) -> dict:
    if ds in TEXT_DATASETS:
        return {"document": r.doc_title, "ner": r.type_tag, "text": f"...{r.left_context[-200:]}[[{r.mention}]]{r.right_context[:200]}..."}
    return {"paper": r.doc_title, "table": r.container_id, "column_header": r.column_header, "row": list(r.row_values)[:10], "cell_type": r.type_tag}


def _label(ds: str, e: str | None) -> dict | None:
    return None if e is None else entity_card(ds, e)


def cases(ds: str) -> list[dict]:
    frame = pool(ds, "test", "llm")
    gold = gold_labels(ds)
    taus = json.loads((ROOT / "outputs" / "calibration_frozen.json").read_text())[ds]
    agents = outcomes_A(ds)
    con = agents["A_agent_conservative_verified"]
    reasons = _agent_reasons(ds)
    fi = frame.set_index("mention_id")
    out: list[dict] = []
    seen = set()
    for budget in BUDGETS:
        j = judgments_for(ds, frame, SEED, budget)
        seeds = {x.mention_id: x for x in j}
        arms = {
            "C3_harmony_posneg_scope": visrevamp(ds, frame, j, negatives=True, scope=True),
            "E_llm_inferred_rules": outcome_E(ds, frame, SEED, budget, j),
            "D0_blanket_same_surface": blanket(frame, j),
            "D1g_emb_threshold_global": emb_threshold(ds, frame, j, taus["D1g"]["tau"], "global"),
            "D2n_knn_lp_posneg": knn_lp(ds, frame, j, taus["D2n"]["tau"], True),
        }
        arms = {k: v for k, v in arms.items() if v is not None}

        def record(collection, mid, explanation, seeds=seeds, budget=budget, arms=arms):
            r = fi.loc[mid]
            same_pop_seeds = [{"mention_id": s, "mention": fi.mention[s], "verdict": x.verdict, "label": _label(ds, x.label),
                               "context": _context(ds, frame[frame.mention_id == s].iloc[0])}
                              for s, x in seeds.items() if fi.key[s] == r.key]
            return {"collection": collection, "dataset": ds, "budget": budget, "trial_seed": SEED, "mention_id": mid, "mention": r.mention,
                    "context": _context(ds, frame[frame.mention_id == mid].iloc[0]),
                    "initial_label": _label(ds, r.initial), "reference_label": _label(ds, gold[mid]),
                    "candidates": [_label(ds, c) for c in r.candidates],
                    "reviewer_seeds_in_population": same_pop_seeds,
                    "agent_A": reasons.get(mid),
                    "decisions": {k: v.changes.get(mid, "unchanged") if mid not in v.abstained else "abstain" for k, v in arms.items()} | {"A_conservative": con.changes.get(mid, "unchanged")},
                    "explanation": explanation,
                    "caveat": "Reference labels are the benchmark's; 'correct'/'damage' are relative to them, and the reviewer is simulated from them."}

        for mid in frame.mention_id:
            if mid in seeds or (mid, budget) in seen:
                continue
            g, init = gold[mid], fi.initial[mid]
            if init != g and con.changes.get(mid, init) != g:
                fixers = [k for k in ("C3_harmony_posneg_scope", "E_llm_inferred_rules") if k in arms and arms[k].changes.get(mid) == g]
                if fixers:
                    a = reasons.get(mid) or {}
                    out.append(record("human_guided_beyond_agent", mid,
                                      f"Agent A: {a.get('action', 'n/a')} ({a.get('reason', '')}); verifier={a.get('verifier')}. "
                                      f"Reference target in retrieved candidates: {g in set(fi.candidates[mid])}. Fixed by propagation from a reviewer seed in {', '.join(fixers)}."))
                    seen.add((mid, budget))
            if init == g:
                damagers = [k for k in ("D0_blanket_same_surface", "D1g_emb_threshold_global", "D2n_knn_lp_posneg") if k in arms and arms[k].changes.get(mid, g) != g]
                c3 = arms["C3_harmony_posneg_scope"].changes.get(mid, g)
                if damagers and c3 == g:
                    out.append(record("boundary_protects", mid,
                                      f"Correct reference label overwritten by {', '.join(damagers)}; VisRevamp C3 left it unchanged "
                                      f"(E decision: {arms.get('E_llm_inferred_rules').changes.get(mid, 'unchanged') if 'E_llm_inferred_rules' in arms else 'n/a'})."))
                    seen.add((mid, budget))
    # agent-sufficient populations
    for key, members in frame.groupby("key"):
        errs = [m for m in members.mention_id if fi.initial[m] != gold[m]]
        if errs and all(con.changes.get(m) == gold[m] for m in errs) and not any(
                fi.initial[m] == gold[m] and con.changes.get(m, gold[m]) != gold[m] for m in members.mention_id):
            for m in errs[:2]:
                a = reasons.get(m) or {}
                out.append({"collection": "agent_sufficient", "dataset": ds, "budget": 0, "trial_seed": None, "mention_id": m, "mention": fi.mention[m],
                            "context": _context(ds, frame[frame.mention_id == m].iloc[0]), "initial_label": _label(ds, fi.initial[m]),
                            "reference_label": _label(ds, gold[m]), "candidates": [_label(ds, c) for c in fi.candidates[m]], "agent_A": a,
                            "population": {"surface": key, "size": len(members), "errors": len(errs), "fixed_by_agent": len(errs)},
                            "explanation": f"Autonomous agent fixed all {len(errs)} errors in this population with no damage and no human input ({a.get('reason', '')}).",
                            "caveat": "Relative to benchmark reference labels."})
    return out


if __name__ == "__main__":
    rows = []
    for ds in sys.argv[1:]:
        rows += cases(ds)
    write_jsonl(ROOT / "qualitative_cases.jsonl", rows)
    print(pd.Series([(r["dataset"], r["collection"]) for r in rows]).value_counts())
