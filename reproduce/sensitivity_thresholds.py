#!/usr/bin/env python
"""Sensitivity of the two one-sided gates: connection (frozen 0.85) and model dominance tau (0.9).

Post-hoc analysis only: nothing here changes the frozen system. For every population the frozen
pipeline's inputs are computed once (HarmonyGNN prototype scores, path-product connection,
neighbour counts); the one-sided R1 decision is then re-evaluated on a grid of thresholds. The
rule is the same as visrevamp_repair.harmony_mask + r1_decision for one-sided evidence:

    change = untaught & reachable & connection >= c & dominance >= tau & has_neighbours

Two-sided populations do not use either gate, so their repairs are computed once with the frozen
system and added unchanged to every grid point. The frozen point (c=0.85, tau=0.9) must reproduce
the published result (net +2,969, 3,185 repairs) or the script stops.

Usage: ./.venv/bin/python sensitivity_thresholds.py --backend ../backend --out <dir>
"""
import argparse, json, os, sys
from pathlib import Path

import numpy as np
import torch

from data import build, load_cache, load_split
from harmony_gnn import HarmonyGNN
from visrevamp_repair import (build_inference, connections, harmony_mask, load_adjacency,
                              prototype_support, support_from_scores)

CONNECTIONS = [0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
TAUS = [0.0, 0.5, 0.7, 0.8, 0.85, 0.9, 0.95, 0.99]
FROZEN = (0.85, 0.9)


def main(args):
    sys.path.insert(0, str(args.backend))
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{args.backend}/data/visrevamp.db")
    cache, split = load_cache(args.cache), load_split(args.split)
    mentions = sorted(cache)
    stats = torch.load(args.artifacts / "standardiser.pt")
    model = HarmonyGNN(build(mentions[0], cache)["x"].shape[1], channels=128)
    model.load_state_dict(torch.load(args.artifacts / "harmony.pt"))
    model.eval()

    one_sided, fixed = [], {"development": [0, 0, 0], "held_out": [0, 0, 0]}
    for mention in mentions:
        entry = cache[mention]
        adjacency = load_adjacency(entry)
        pos, neg = list(entry["positives"]), list(entry["negatives"])
        graph = build(mention, cache)
        graph["x"] = (graph["x"] - stats["mean"]) / stats["std"]
        with torch.no_grad():
            embedding = model.embed(graph["x"], graph["edge_index"], graph["edge_weight"],
                                    graph["degree"])
        signed = prototype_support(embedding, pos, neg)
        part = split.get(mention, "development")
        changeable = ~entry["already"]
        helped_if = changeable & entry["after_ok"] & ~entry["before_ok"]
        hurt_if = changeable & entry["before_ok"] & ~entry["after_ok"]
        if pos and neg:  # two-sided: neither gate applies; frozen decision, counted once
            mask = harmony_mask(entry, adjacency, signed, FROZEN[1]) & changeable
            bucket = fixed[part]
            bucket[0] += int(mask.sum()); bucket[1] += int((mask & helped_if).sum())
            bucket[2] += int((mask & hurt_if).sum())
            continue
        n = len(entry["ids"])
        support = support_from_scores(signed, pos, neg, n)
        mass = support.sum(axis=1)
        dominance = np.divide(support[:, 0], mass, out=np.zeros(n), where=mass > 0)
        connection = connections(adjacency, pos, set(neg))
        taught = np.zeros(n, dtype=bool); taught[pos + neg] = True
        neighbours = np.diff(adjacency.indptr) > 0
        if adjacency.nnz:
            neighbours = np.array([bool((adjacency.data[adjacency.indptr[i]:adjacency.indptr[i + 1]] > 0).any())
                                   for i in range(n)])
        free = ~taught & (connection > 0) & neighbours & changeable
        seed = np.zeros(n, dtype=bool); seed[pos] = True; seed &= changeable  # teaching examples are always kept
        one_sided.append({"split": part, "free": free, "seed": seed, "connection": connection,
                          "dominance": dominance, "helped_if": helped_if, "hurt_if": hurt_if})
        # sanity: the frozen point must match the frozen pipeline for this population
        frozen = harmony_mask(entry, adjacency, signed, FROZEN[1]) & changeable
        mine = (free & (connection >= FROZEN[0]) & (dominance >= FROZEN[1])) | seed
        assert np.array_equal(frozen, mine), f"one-sided reimplementation differs on {mention}"

    def evaluate(c, tau, parts):
        changed = helped = hurt = 0
        for p in one_sided:
            if p["split"] not in parts:
                continue
            m = (p["free"] & (p["connection"] >= c) & (p["dominance"] >= tau)) | p["seed"]
            changed += int(m.sum()); helped += int((m & p["helped_if"]).sum()); hurt += int((m & p["hurt_if"]).sum())
        for part in parts:
            changed += fixed[part][0]; helped += fixed[part][1]; hurt += fixed[part][2]
        return {"repairs": changed, "fixed": helped, "broken": hurt, "net": helped - hurt,
                "harm_rate": hurt / changed if changed else 0.0}

    grid = {part_name: {f"{c:.2f}|{t:.2f}": evaluate(c, t, parts)
                        for c in CONNECTIONS for t in TAUS}
            for part_name, parts in {"all": ("development", "held_out"),
                                     "development": ("development",),
                                     "held_out": ("held_out",)}.items()}
    frozen_all = grid["all"][f"{FROZEN[0]:.2f}|{FROZEN[1]:.2f}"]
    assert frozen_all["net"] == 2969 and frozen_all["repairs"] == 3185, frozen_all
    print(f"one-sided populations: {len(one_sided)}  frozen point reproduces: {frozen_all}")
    for name in ("development", "held_out", "all"):
        print(f"\n{name}: net (broken) by connection gate c (rows) and tau (columns)")
        print("c\\tau " + "".join(f"{t:>12.2f}" for t in TAUS))
        for c in CONNECTIONS:
            row = "".join(f"{grid[name][f'{c:.2f}|{t:.2f}']['net']:>7d} ({grid[name][f'{c:.2f}|{t:.2f}']['broken']:>3d})" for t in TAUS)
            print(f"{c:5.2f} {row}")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "sensitivity.json").write_text(json.dumps(
        {"connections": CONNECTIONS, "taus": TAUS, "frozen": FROZEN,
         "one_sided_populations": len(one_sided), "grid": grid}, indent=1))
    print(f"\nsaved {out / 'sensitivity.json'}")


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser()
    p.add_argument("--backend", type=Path, required=True)
    p.add_argument("--cache", type=Path, default=here / "artifacts/cache.pkl")
    p.add_argument("--split", type=Path, default=here / "split.json")
    p.add_argument("--artifacts", type=Path, default=here / "artifacts")
    p.add_argument("--out", type=Path, default=here.parent / "docs/benchmarks/threshold-sensitivity")
    main(p.parse_args())
