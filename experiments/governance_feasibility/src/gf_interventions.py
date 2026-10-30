"""Task 4-6: incremental effect of each intervention over direct correction and stop-aware propagation.

Baselines (W1b, unchanged code): the label-free boundary selector (linker-confidence prior) orders
what the SIMULATED reviewer verifies; B = direct correction of the judged items only; D1n = B plus
stop-aware nearest-seed propagation within a population. Budgets 20 and 50, 10 trial seeds, full
ReFinED test pools. The reviewer answers from the reference; nobody was asked anything.

Interventions measured here (free):
- decompose: which needs D1n's repairs come from. A simulated reviewer supplies *any* target,
  including ones absent from the evidence, so "missing-target provision" is already inside B and
  D1n; this shows how much of their value depends on it.
- authority: the same D1n run scored against the other expert reference (AIDA <-> CleanCoNLL).
  This is what is at stake in a reference-authority decision; neither reference is ground truth.
- nil_inventory: one policy decision on AIDA, "NIL means not in the annotators' KB", made
  operational with the reference's own train+dev inventory (no test labels): a link to an entity
  named like the mention that the reference never links outside test reverts to NIL. Scored
  against both references, alone and on top of D1n.
- m25_drift: descriptive only. MAmmoTab25 cells the gold marks NIL that GRASP links to an entity
  newer than every entity the gold uses (Wikidata ids grow with creation time).
- preview_breakeven: from Track A's convention_constraints.csv (lift with a 5-item preview).

Run: python -I src/gf_interventions.py all   (about 10-20 minutes)
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import ARF, M25_BENCH, M25_GRASP, NEEDS, NIL, OUT, write_json

# gf_common puts annotation_repair_feasibility/src on the path; its modules are imported read-only.
# isort: split
from evaluate import CALIBRATION, score
from methods import blanket, direct, emb_nn_posneg
from protocol import Reviewer, gold_labels, pool
from selection import SEEDS, boundary_order

BUDGETS = (20, 50)
OTHER = {"aida_rf": "aidaclean_rf", "aidaclean_rf": "aida_rf"}


def _needs(ds: str) -> dict[str, str]:
    from gf_opportunities import mention_needs

    m = pd.read_parquet(OUT / f"mentions_{ds}.parquet")
    o = pd.read_parquet(OUT / f"opportunities_{ds}.parquet")
    e = mention_needs(m[m.split == "test"], o[o.split == "test"])
    return dict(zip(e.mention_id, e.need, strict=True))


def _outcome_rows(ds, frame, o, gold, need, judged, budget, arm, seed, extra=0) -> list[dict]:
    """Per-need benefit, and damage, of one outcome; plus its score row."""
    before = dict(zip(frame.mention_id, frame.initial, strict=True))
    by = defaultdict(int)
    damage = 0
    for m, new in o.changes.items():
        if m not in before or new == before[m] or gold.get(m) == "UNMAPPED":
            continue
        if before[m] != gold[m] and new == gold[m]:
            by[need.get(m, "?")] += 1
        elif before[m] == gold[m]:
            damage += 1
    s = score(frame, o, gold, judged + extra)
    return [{"dataset": ds, "arm": arm, "budget": budget, "trial_seed": seed, "actions": judged + extra,
             "net": s["net_gain"], "benefit": s["benefit"], "damage": s["damage"], "wrong_to_wrong": s["wrong_to_wrong"],
             **{f"benefit[{n}]": by.get(n, 0) for n in NEEDS}, "damage_check": damage}]


def simulate(ds: str, seeds: list[int]) -> tuple[pd.DataFrame, dict]:
    taus = {k: v["tau"] for k, v in json.loads(CALIBRATION.read_text())[ds].items()}
    frame = pool(ds, "test", "full")
    gold = gold_labels(ds)
    other = gold_labels(OTHER[ds]) if ds in OTHER else None
    need = _needs(ds)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    linker_q = np.clip(1 - frame.initial_margin.to_numpy(float), 0.01, 0.99)
    rows, kept = [], {}
    for seed in seeds:
        order = boundary_order(ds, frame, taus["D1p"], linker_q, random.Random(f"{seed}-b-l"), Reviewer(ds))
        reviewer = Reviewer(ds)
        answers = [reviewer.judge(m, initial[m]) for m in order]
        for budget in BUDGETS:
            j = answers[:budget]
            arms = {"B_direct": direct(j), "D0_blanket": blanket(frame, j), "D1n": emb_nn_posneg(ds, frame, j, taus["D1p"])}
            for arm, o in arms.items():
                rows += _outcome_rows(ds, frame, o, gold, need, budget, budget, arm, seed)
                if other is not None:
                    s = score(frame, o, other, budget)
                    rows[-1].update({"net_vs_other_reference": s["net_gain"], "damage_vs_other_reference": s["damage"]})
            kept[(seed, budget)] = (arms["D1n"], {x.mention_id for x in j})
        print(ds, seed, flush=True)
    return pd.DataFrame(rows), kept


def nil_inventory(kept: dict) -> list[dict]:
    """One policy decision on AIDA test, alone and on top of D1n (same seeds, both budgets)."""
    from human_knowledge import Lookups, name_match

    lk = Lookups()
    m = pd.read_parquet(ARF / "data/corpus/aida_rf/mentions.parquet")
    test = m[m.split == "test"]
    aida, clean = gold_labels("aida_rf"), gold_labels("aidaclean_rf")
    test_ids = set(test.mention_id)
    inventory = {g for mid, g in aida.items() if mid not in test_ids and g not in (NIL, "UNMAPPED")}
    fires = {r.mention_id for r in test.itertuples()
             if r.initial != NIL and r.initial not in inventory and name_match(r.mention, lk.info(r.initial)[1])}
    fires_any = {r.mention_id for r in test.itertuples() if r.initial != NIL and r.initial not in inventory}
    initial = dict(zip(test.mention_id, test.initial, strict=True))

    def evaluate(changes: dict[str, str], ref: dict[str, str]) -> dict:
        fixed = sum(1 for mid, b in changes.items() if ref[mid] != "UNMAPPED" and initial[mid] != ref[mid] and b == ref[mid])
        broken = sum(1 for mid, b in changes.items() if ref[mid] != "UNMAPPED" and initial[mid] == ref[mid] and b != ref[mid])
        return {"fixed": fixed, "damaged": broken, "net": fixed - broken}

    rows = []
    for name, ids in (("named-like-mention", fires), ("any entity outside the inventory", fires_any)):
        changes = {mid: NIL for mid in ids}
        for refname, ref in (("AIDA", aida), ("CleanCoNLL", clean)):
            rows.append({"rule": name, "combined_with": "nothing (1 decision)", "reach": len(ids), "scored_against": refname,
                         **evaluate(changes, ref)})
    # On top of D1n: the policy applies to mentions D1n did not change and the reviewer did not judge.
    test_frame = pool("aida_rf", "test", "full")
    for budget in BUDGETS:
        for refname, ref in (("AIDA", aida), ("CleanCoNLL", clean)):
            nets = []
            for (_, b), (o, judged) in kept.items():
                if b != budget:
                    continue
                base = score(test_frame, o, ref, budget)["net_gain"]
                policy = {mid: NIL for mid in fires if mid not in o.changes and mid not in judged}
                nets.append((base, evaluate({**o.changes, **policy}, ref)["net"] - evaluate(o.changes, ref)["net"]))
            rows.append({"rule": "named-like-mention", "combined_with": f"D1n @{budget}", "reach": len(fires), "scored_against": refname,
                         "D1n_net_mean": round(float(np.mean([a for a, _ in nets])), 1),
                         "policy_increment_mean": round(float(np.mean([d for _, d in nets])), 1)})
    return rows


def m25_drift() -> dict:
    g = pq.read_table(M25_BENCH / "ground_truth/cea.parquet", columns=["target_id", "accepted_uris", "label_state"]).to_pandas()
    p = pq.read_table(M25_GRASP, columns=["target_id", "predicted_entity_uri"]).to_pandas()
    m = g.merge(p, on="target_id")

    def num(uri: str | None) -> int | None:
        q = (uri or "").rsplit("/", 1)[-1]
        return int(q[1:]) if q.startswith("Q") and q[1:].isdigit() else None

    gold_max = max(num(u) for us in m.accepted_uris for u in us)
    nil_disputes = m[(m.label_state == "NIL") & m.predicted_entity_uri.str.startswith("http")]
    nums = nil_disputes.predicted_entity_uri.map(num).dropna()
    labeled = m[m.label_state != "NIL"]
    gold_nums = pd.Series([num(us[0]) for us in labeled.accepted_uris])
    return {"gold_max_qid": gold_max, "gold_qid_p99": int(gold_nums.quantile(0.99)), "nil_cells": int((m.label_state == "NIL").sum()),
            "nil_cells_grasp_links": len(nil_disputes), "of_which_newer_than_every_gold_entity": int((nums > gold_max).sum()),
            "of_which_above_gold_p99": int((nums > gold_nums.quantile(0.99)).sum()),
            "grasp_links_newer_than_every_gold_entity_overall": int(m.predicted_entity_uri.map(num).dropna().gt(gold_max).sum())}


def preview_breakeven() -> list[dict]:
    c = pd.read_csv(ARF / "outputs/human_knowledge/convention_constraints.csv")
    c = c[c.strategy == "boundary-linker_q"]
    g = c.groupby(["dataset", "budget", "arm"])[["net_gain", "damage", "authorisations"]].mean()
    rows = []
    for ds in sorted(c.dataset.unique()):
        d50, d20 = g.loc[(ds, 50, "D1n")], g.loc[(ds, 20, "D1n")]
        marginal = (d50.net_gain - d20.net_gain) / 30
        pv = g.loc[(ds, 50, "D1n+lift+preview")]
        lift = g.loc[(ds, 50, "D1n+lift")]
        gain = pv.net_gain - d50.net_gain
        rows.append({"dataset": ds, "D1n@50": round(d50.net_gain, 1), "marginal_net_per_judgment_20_to_50": round(marginal, 2),
                     "lift_without_preview_net": round(lift.net_gain, 1), "lift_without_preview_damage": round(lift.damage, 1),
                     "lift_with_preview_net": round(pv.net_gain, 1), "preview_increment": round(gain, 1),
                     "extra_actions": round(pv.authorisations, 1),
                     "breakeven_cost_of_one_check_in_judgments": round(gain / (pv.authorisations * marginal), 2) if marginal > 0 else None,
                     "D1n+context@50": round(g.loc[(ds, 50, "D1n+context")].net_gain, 1),
                     "D1n+context_damage": round(g.loc[(ds, 50, "D1n+context")].damage, 1), "D1n_damage": round(d50.damage, 1),
                     "D1n+document@50": round(g.loc[(ds, 50, "D1n+document")].net_gain, 1)})
    return rows


def main(what: str) -> None:
    result = json.loads((OUT / "interventions.json").read_text()) if (OUT / "interventions.json").exists() else {}
    if what in ("all", "simulate"):
        frames, kept_aida = [], None
        for ds in ("aida_rf", "aidaclean_rf", "cweb_rf", "wnedwiki_rf"):
            df, kept = simulate(ds, SEEDS)
            frames.append(df)
            if ds == "aida_rf":
                kept_aida = kept
        runs = pd.concat(frames)
        runs.to_csv(OUT / "interventions_runs.csv", index=False)
        cols = ["net", "benefit", "damage", "wrong_to_wrong", *[f"benefit[{n}]" for n in NEEDS], "net_vs_other_reference", "damage_vs_other_reference"]
        result["decompose"] = json.loads(runs.groupby(["dataset", "arm", "budget"])[cols].mean().round(1).reset_index().to_json(orient="records"))
        result["nil_inventory"] = nil_inventory(kept_aida)
    if what in ("all", "m25"):
        result["m25_drift"] = m25_drift()
    if what in ("all", "preview"):
        result["preview_breakeven"] = preview_breakeven()
    write_json(OUT / "interventions.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "decompose"}, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
