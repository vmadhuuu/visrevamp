"""Quantify failure categories on the test split (reads gold; no API calls).

Every count is relative to the benchmark reference labels; nothing here is human-verified.

Run: python -I src/taxonomy.py s2abel aida aidaclean cweb wnedwiki
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import load
from common import NIL, OUT, write_json
from evaluate import judgments_for
from llm_arms import LLM_OUT, outcomes_A
from methods import emb_threshold
from protocol import gold_labels, pool


def _stem(entity: str) -> str:
    return re.sub(r"[-_ ]?(v?\d+([.-]\d+)*|large|base|small)$", "", entity.rsplit("/", 1)[-1].lower())


def granularity(initial: str, gold: str) -> bool:
    """Same family at a different granularity (pascal-voc vs pascal-voc-2007, deeplab vs deeplabv2)."""
    if NIL in (initial, gold) or initial == gold:
        return False
    if re.fullmatch(r"Q\d+", initial) or re.fullmatch(r"Q\d+", gold):
        raise ValueError("granularity is only measurable from slug IDs (S2abEL), not Wikidata QIDs")
    a, b = initial.rsplit("/", 1)[-1].lower(), gold.rsplit("/", 1)[-1].lower()
    return a.startswith(b) or b.startswith(a) or _stem(initial) == _stem(gold)


def taxonomy(ds: str) -> dict:
    df = load(ds)
    test = df[(df.split == "test") & (df.gold != "UNMAPPED")].copy()
    wrong = test[test.initial != test.gold].copy()
    pop_gold = test.groupby("key").gold.nunique()
    pop_right = test[test.initial == test.gold].groupby("key").size()
    wrong["heterogeneous_population"] = wrong.key.map(pop_gold).fillna(1) >= 2
    wrong["mixed_population"] = wrong.key.map(pop_right).fillna(0) > 0
    wrong["granularity"] = [granularity(a, b) for a, b in zip(wrong.initial, wrong.gold, strict=True)] if ds == "s2abel" else False
    wrong["gold_in_candidates"] = [g in set(c) for g, c in zip(wrong.gold, wrong.candidates, strict=True)]
    pattern = wrong.groupby(["key", "initial", "gold"]).mention_id.transform("size")
    wrong["pattern_size"] = pattern
    cats = {
        "all_initial_errors": len(wrong),
        "missed_link (NIL->entity)": int(((wrong.initial == NIL) & (wrong.gold != NIL)).sum()),
        "spurious_link (entity->NIL/outKB)": int(((wrong.initial != NIL) & (wrong.gold == NIL)).sum()),
        "wrong_entity": int(((wrong.initial != NIL) & (wrong.gold != NIL)).sum()),
        "  of which granularity/version family": int(wrong.granularity.sum()) if ds == "s2abel" else "not measured (opaque QID / Wikipedia page-id targets carry no name structure)",
        "in_contextually_heterogeneous_population (homonym/metonymy)": int(wrong.heterogeneous_population.sum()),
        "in_population_that_also_has_correct_links (fix valid for one subpopulation only)": int(wrong.mixed_population.sum()),
        "reference_target_not_retrieved (missing evidence)": int((~wrong.gold_in_candidates).sum()),
    }
    if ds == "s2abel":
        from features import kb

        cats["reference_target_missing_from_KB_snapshot (outdated KB)"] = int((wrong.gold.ne(NIL) & ~wrong.gold.isin(set(kb(ds)))).sum())
    recurrence = {
        "errors_in_patterns_n>=2": int((wrong.pattern_size >= 2).sum()),
        "errors_in_patterns_n>=5": int((wrong.pattern_size >= 5).sum()),
        "distinct_patterns_n>=2": int(wrong[wrong.pattern_size >= 2].groupby(["key", "initial", "gold"]).ngroups),
        "mean_errors_per_repeated_pattern": round(float(wrong[wrong.pattern_size >= 2].groupby(["key", "initial", "gold"]).size().mean()), 2),
        "upper_bound_errors_fixed_per_judgment_if_one_judgment_per_pattern": round(
            float((wrong.pattern_size >= 2).sum() / max(1, wrong[wrong.pattern_size >= 2].groupby(["key", "initial", "gold"]).ngroups)), 2),
    }
    by_cat_recurrence = {}
    for name, mask in [("missed_link", (wrong.initial == NIL)), ("wrong_entity", (wrong.initial != NIL) & (wrong.gold != NIL)),
                       ("spurious_link", (wrong.gold == NIL)), ("mixed_population", wrong.mixed_population)]:
        sub = wrong[mask]
        by_cat_recurrence[name] = {"n": len(sub), "share_in_repeated_patterns": round(float((sub.pattern_size >= 2).mean()), 3) if len(sub) else None}
    out = {"dataset": ds, "categories": cats, "recurrence": recurrence, "recurrence_by_category": by_cat_recurrence}
    out.update(_llm_and_similarity(ds))
    return out


def _llm_and_similarity(ds: str) -> dict:
    frame = pool(ds, "test", "llm")
    gold = gold_labels(ds)
    res: dict = {}
    if (LLM_OUT / f"A_{ds}.jsonl").exists():
        conf = Counter()
        from qualitative import _agent_reasons

        reasons = _agent_reasons(ds)
        init = dict(zip(frame.mention_id, frame.initial, strict=True))
        for m, a in reasons.items():
            g = gold[m]
            final = a["label"] if a["action"] == "change" else init[m]
            if a["action"] == "abstain":
                conf["abstain"] += 1
                continue
            agree = final == g
            conf[f"{a['confidence']}_{'agrees' if agree else 'DISAGREES'}_with_reference"] += 1
        res["agent_A_confidence_vs_reference (llm pool)"] = dict(sorted(conf.items()))
        agg = outcomes_A(ds)["A_agent_aggressive"]
        res["agent_A_changes_that_damaged_correct_reference"] = sum(init[m] == gold[m] and v != gold[m] for m, v in agg.changes.items())
    # Plausible-by-similarity damage: cross-surface embedding propagation (D1g) at budget 20, seed 11
    taus = json.loads((OUT / "calibration_frozen.json").read_text())[ds]
    f = pool(ds, "test", "full")
    j = judgments_for(ds, f, 11, 20)
    o = emb_threshold(ds, f, j, taus["D1g"]["tau"], "global")
    fi = f.set_index("mention_id")
    seeds = {x.mention_id for x in j}
    seed_keys = {fi.key[s] for s in seeds}
    prop = [m for m in o.changes if m not in o.direct]
    cross = [m for m in prop if fi.key[m] not in seed_keys]
    res["similarity_propagation_D1g_budget20_seed11 (full pool)"] = {
        "tau": taus["D1g"]["tau"], "propagated": len(prop), "to_other_surfaces": len(cross),
        "other_surface_correct": sum(o.changes[m] == gold[m] for m in cross),
        "other_surface_damaged_correct": sum(fi.initial[m] == gold[m] for m in cross),
        "examples_damaged": [{"mention": fi.mention[m], "initial": fi.initial[m], "propagated": o.changes[m], "reference": gold[m]}
                             for m in cross if fi.initial[m] == gold[m]][:6],
    }
    return res


if __name__ == "__main__":
    result = {ds: taxonomy(ds) for ds in sys.argv[1:]}
    write_json(OUT / "taxonomy.json", result)
    print(json.dumps(result, indent=1, default=str))
