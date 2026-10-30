"""MAmmoTab25: can one context-conditioned decision with several authorized targets beat
single-target rules? (Labor / Liberal and every population like them.)

Populations are cells sharing a normalised value. The split is the frozen Phase 40 population split
(sha1 of the mention, 60/40, with Phase 35 assignments forced), reproduced and checked against
docs/research-log/benchmarks/phase40-selector/heldout-ranked.csv. Labor and Liberal fall in
development; they motivated the rule, and every reported held-out number comes from populations
nobody looked at.

Eligible populations (label-free): at least 5 cells over at least 2 tables, and GRASP proposes at
least 2 distinct entities for them, i.e. a single-target answer is in doubt.

Rules (no rule reads a reference label; the simulated reviewer answers from the gold only for the
cells it is asked about, and each answer is counted as an action):
- grasp: the published GRASP links, unchanged.
- single_consensus: one target per population, GRASP's majority proposal (0 actions).
- single_reviewed: one target per population, the reviewer's answer for one label-free seed (the
  cell carrying GRASP's majority proposal, first by sha1 order), applied to every cell (1 action).
- table_resolver: one context-conditioned decision per population (1 authorisation): within each
  table, every cell takes the table's resolved target, the *most specific* GRASP proposal in that
  table (a proposal titled "<P> (<qualifier>)" is more specific than "<P>"), else the table's
  majority. Several targets result, one per table.
- table_resolver+preview: the same, but the reviewer first checks 5 sampled changes (label-free
  sample; 5 actions) and authorises only if at least 4 are right.
- table_resolver+arm_checks: the planner flow for a partitioned decision. The resolver proposes one
  target per table (an "arm"); each arm that would change something is approved or rejected by
  checking one of its changed cells (one action per such table). Approved arms apply.
- table_reviewed: a partitioned decision with reviewer-supplied targets: one label-free seed per
  table is judged (one action per table) and its answer applies to the whole table.
- petal_reviewed: the same, partitioned by View 4's layout petals instead of tables (the cell's
  column position and the table width, as `contextRows` groups anonymous-header tables), so one
  answer covers every table with that layout.
- llm_rules: NOT RUN. It needs paid calls; see the cost estimate in the output.

Run: python -I src/gf_multitarget.py -> outputs/multitarget.json, outputs/multitarget_populations.csv
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import DERIVED, M25_BENCH, M25_GRASP, NIL, OUT, REPO, pct, write_json

PHASE35 = REPO / "docs/research-log/benchmarks/phase35/split.json"
HELDOUT_CHECK = REPO / "docs/research-log/benchmarks/phase40-selector/heldout-ranked.csv"
PREVIEW_K, PREVIEW_ACCEPT = 5, 4


def split_of(mention: str, forced: dict[str, str]) -> str:
    if mention in forced:
        return forced[mention]
    bucket = int(hashlib.sha1(f"selector-v1::{mention}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "held_out" if bucket < 0.40 else "development"


def _order(ids) -> list[str]:
    return sorted(ids, key=lambda i: hashlib.sha1(i.encode()).hexdigest())


def load() -> pd.DataFrame:
    t = pq.read_table(M25_BENCH / "targets.parquet", columns=["target_id", "table_id", "normalized_value", "column_index"]).to_pandas()
    width = pq.read_table(M25_BENCH / "tables.parquet", columns=["table_id", "column_count"]).to_pandas().set_index("table_id").column_count
    t["petal"] = t.column_index.astype(str) + "/" + t.table_id.map(width).astype(str)
    g = pq.read_table(M25_BENCH / "ground_truth/cea.parquet", columns=["target_id", "accepted_uris", "label_state"]).to_pandas()
    p = pq.read_table(M25_GRASP, columns=["target_id", "predicted_entity_uri"]).to_pandas()
    m = t.merge(g, on="target_id").merge(p, on="target_id")
    q = lambda u: NIL if not u or u == NIL else u.rsplit("/", 1)[-1]
    m["grasp"] = m.predicted_entity_uri.map(q)
    m["gold"] = [NIL if s == "NIL" else q(a[0]) for s, a in zip(m.label_state, m.accepted_uris, strict=True)]
    forced = {r["mention"]: ("held_out" if r["split"] == "held_out" else "development")
              for r in json.loads(PHASE35.read_text())["manifest"]}
    m["split"] = m.normalized_value.map(lambda k: split_of(k, forced))
    return m.rename(columns={"target_id": "id", "table_id": "table", "normalized_value": "key"})


def more_specific(titles: dict[str, str]):
    """child is more specific than parent when its title is "<parent title> (<qualifier>)"."""
    def child_of(child: str, parent: str) -> bool:
        a, b = titles.get(child, ""), titles.get(parent, "")
        return bool(a and b) and a != b and a.startswith(b + " (")
    return child_of


def resolve_table(proposals: list[str], child_of) -> str:
    counts = Counter(x for x in proposals if x != NIL)
    if not counts:
        return NIL
    specific = [c for c in counts if any(child_of(c, other) for other in counts if other != c)]
    if len(specific) == 1:
        return specific[0]
    return min(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]


def evaluate(pop: pd.DataFrame, new: dict[str, str]) -> dict:
    fixed = damaged = w2w = 0
    for r in pop.itertuples():
        b = new.get(r.id, r.grasp)
        if b == r.grasp:
            continue
        if r.grasp != r.gold and b == r.gold:
            fixed += 1
        elif r.grasp == r.gold:
            damaged += 1
        else:
            w2w += 1
    return {"fixed": fixed, "damaged": damaged, "wrong_to_wrong": w2w, "net": fixed - damaged}


def run_population(pop: pd.DataFrame, child_of) -> dict[str, dict]:
    gold = dict(zip(pop.id, pop.gold, strict=True))
    majority = min(Counter(x for x in pop.grasp if x != NIL).items(), key=lambda kv: (-kv[1], kv[0]))[0]
    out = {"grasp": {**evaluate(pop, {}), "actions": 0}}
    out["single_consensus"] = {**evaluate(pop, dict.fromkeys(pop.id, majority)), "actions": 0}
    seed = _order(pop[pop.grasp == majority].id)[0]
    out["single_reviewed"] = {**evaluate(pop, dict.fromkeys(pop.id, gold[seed])), "actions": 1}
    resolved = {}
    for _, g in pop.groupby("table"):
        target = resolve_table(list(g.grasp), child_of)
        resolved.update(dict.fromkeys(g.id, target))
    out["table_resolver"] = {**evaluate(pop, resolved), "actions": 1}
    changes = _order([i for i, b in resolved.items() if b != pop.set_index("id").grasp[i]])
    sample = changes[:PREVIEW_K]
    right = sum(gold[i] == resolved[i] for i in sample)
    accepted = bool(sample) and right >= PREVIEW_ACCEPT * len(sample) / PREVIEW_K
    # Checked items are fixed directly whatever the verdict (the reviewer saw them).
    previewed = {**({i: resolved[i] for i in changes} if accepted else {}), **{i: gold[i] for i in sample}}
    out["table_resolver+preview"] = {**evaluate(pop, previewed), "actions": 1 + len(sample), "authorised": accepted}
    grasp = dict(zip(pop.id, pop.grasp, strict=True))
    armed, arm_actions = {}, 0
    for _, g in pop.groupby("table"):
        arm = {i: resolved[i] for i in g.id if resolved[i] != grasp[i]}
        if not arm:
            continue
        arm_actions += 1
        check = _order(arm)[0]
        armed[check] = gold[check]  # the checked cell is set by the reviewer either way
        if gold[check] == arm[check]:
            armed.update(arm)
    out["table_resolver+arm_checks"] = {**evaluate(pop, armed), "actions": 1 + arm_actions}
    per_table = {}
    for _, g in pop.groupby("table"):
        s = _order(g[g.grasp == Counter(g.grasp).most_common(1)[0][0]].id)[0]
        per_table.update(dict.fromkeys(g.id, gold[s]))
    out["table_reviewed"] = {**evaluate(pop, per_table), "actions": int(pop.table.nunique())}
    per_petal = {}
    for _, g in pop.groupby("petal"):
        s = _order(g[g.grasp == Counter(g.grasp).most_common(1)[0][0]].id)[0]
        per_petal.update(dict.fromkeys(g.id, gold[s]))
    out["petal_reviewed"] = {**evaluate(pop, per_petal), "actions": int(pop.petal.nunique())}
    return out


def main() -> None:
    m = load()
    held = set(pd.read_csv(HELDOUT_CHECK).mention)
    sizes = m.groupby("key").size()
    check = {k for k in held if k in sizes.index}
    mismatched = sorted(k for k in check if m[m.key == k].split.iat[0] != "held_out")
    types = pd.read_parquet(DERIVED / "m25_types.parquet").set_index("qid")
    child_of = more_specific(types.title.to_dict())
    stats = m.groupby("key").agg(n=("id", "size"), tables=("table", "nunique"),
                                 grasp_targets=("grasp", lambda s: s[s != NIL].nunique()), split=("split", "first"))
    eligible = stats[(stats.n >= 5) & (stats.tables >= 2) & (stats.grasp_targets >= 2)].index
    gold_targets = m[m.key.isin(eligible)].groupby("key").gold.agg(lambda s: s[s != NIL].nunique())
    rows = []
    for key in eligible:
        pop = m[m.key == key]
        for method, res in run_population(pop, child_of).items():
            rows.append({"key": key, "split": stats.split[key], "n": int(stats.n[key]), "tables": int(stats.tables[key]),
                         "gold_multi_target": bool(gold_targets[key] >= 2), "method": method, **res})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "multitarget_populations.csv", index=False)
    summary = {}
    for (split, subset), part in [((s, "all eligible"), df[df.split == s]) for s in ("development", "held_out")] + \
            [((s, "gold multi-target (analysis only)"), df[(df.split == s) & df.gold_multi_target]) for s in ("development", "held_out")]:
        agg = part.groupby("method")[["fixed", "damaged", "wrong_to_wrong", "net", "actions"]].sum()
        agg["net_per_action"] = (agg.net / agg.actions.where(agg.actions > 0)).round(2)
        summary.setdefault(split, {})[subset] = {"populations": int(part.key.nunique()), "cells": int(part.drop_duplicates("key").n.sum()),
                                                 "methods": json.loads(agg.reset_index().to_json(orient="records"))}
    focus = df[df.key.isin(["labor", "liberal"])].to_dict("records")
    prev = df[df.method == "table_resolver+preview"]
    result = {
        "split_check": {"heldout_csv_populations_found": len(check), "assigned_differently": mismatched[:20], "n_mismatched": len(mismatched)},
        "eligible_populations": {s: int((stats.loc[eligible].split == s).sum()) for s in ("development", "held_out")},
        "preview_authorised": {s: f"{int(prev[prev.split == s].authorised.sum())} of {int((prev.split == s).sum())}" for s in ("development", "held_out")},
        "summary": summary, "labor_liberal": focus,
        "llm_rules": {"status": "not run (paid calls need approval)",
                      "estimate": "held-out eligible populations x 1 call; at Track A / research_decision E-arm rates "
                                  "($0.01-0.02 per judgment-equivalent, $0.18-0.43 per 20-population run) this is roughly "
                                  "$0.01-0.03 per population before table context; see report"},
        "share_of_eligible_cells_held_out_gold_multi_target": pct(int(df[(df.split == "held_out") & df.gold_multi_target].drop_duplicates("key").n.sum()),
                                                                 int(df[df.split == "held_out"].drop_duplicates("key").n.sum())),
    }
    write_json(OUT / "multitarget.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "labor_liberal"}, indent=1)[:7000])
    print(pd.DataFrame(focus)[["key", "method", "fixed", "damaged", "net", "actions"]].to_string())


if __name__ == "__main__":
    main()
