"""Phase 46: evaluate poisson_hybrid+R1 vs HarmonyGNN+R1 vs HeroFilter+R1.

Everything outside the graph inference / representation stage is identical: population
construction, graph edges, reviewer evidence, repair semantics, the R1 authorization policy and
the evaluation accounting.

ONE DESIGN POINT. In the reference mechanism, one-sided (clamped) evidence is decided by the
path-product connection measure alone -- the support array is not consulted. Left as is, the
backbone could only ever matter on the ~40% of populations with two-sided evidence. The phase
specification asks explicitly that one-sided evidence be scored "relative to the corrected
positive seed/prototype", so for the two modern backbones we additionally require the model's
own dominance to clear a threshold, selected on development. tau = 0 reproduces the reference
behaviour exactly, and is in the grid.
"""
import json, pickle, sys, time
from pathlib import Path

import numpy as np
import torch

from phase42_methods import load_adjacency, outcome, run_inference
from phase44_acquire import r1_mask
from phase46_data import apply_standardiser, build, eigen, load_all
from phase46_infer import build_inference, prototype_support, r1_decision, support_from_scores
from phase46_models import HarmonyGNN, HeroFilter
from phase46_train import evidence_features

HERE = Path(__file__).parent
BASELINE_CORRECT, TOTAL = 64272, 84907


def reference(entry, adjacency):
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    inference = run_inference(adjacency, pos, neg)
    return r1_mask(adjacency, inference, pos, neg), inference.one_sided


def model_mask(entry, adjacency, signed, tau):
    """Shared conversion: model score -> support -> suggestions -> R1."""
    n = len(entry["ids"])
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    support = support_from_scores(signed, pos, neg, n)
    inference = build_inference(adjacency, support, pos, neg)
    if inference.one_sided and tau > 0:
        mass = support.sum(axis=1)
        dominance = np.divide(support[:, 0], mass, out=np.zeros(n), where=mass > 0)
        taught = np.zeros(n, dtype=bool); taught[pos + neg] = True
        inference.base_include &= (dominance >= tau) | taught
    return r1_decision(adjacency, inference, pos, neg), inference.one_sided


def evaluate(mentions, cache, feats, harmony, hero, mean, std, tau_harmony, tau_hero):
    results = {k: [] for k in ("poisson_hybrid", "harmony_gnn", "hero_filter")}
    meta, runtime = [], {k: 0.0 for k in results}
    for mention in mentions:
        entry = cache[mention]
        adjacency = load_adjacency(entry)
        graph = build(mention, cache, feats)
        graph["x"] = (graph["x"] - mean) / std

        t = time.perf_counter()
        mask, one_sided = reference(entry, adjacency)
        runtime["poisson_hybrid"] += time.perf_counter() - t
        results["poisson_hybrid"].append(outcome(entry, mask))

        t = time.perf_counter()
        with torch.no_grad():
            embedding = harmony.embed(graph["x"], graph["edge_index"],
                                      graph["edge_weight"], graph["degree"])
        signed = prototype_support(embedding, graph["positives"], graph["negatives"])
        mask_h, _ = model_mask(entry, adjacency, signed, tau_harmony)
        runtime["harmony_gnn"] += time.perf_counter() - t
        results["harmony_gnn"].append(outcome(entry, mask_h))

        t = time.perf_counter()
        values, vectors = eigen(graph)
        with torch.no_grad():
            _, logits = hero(evidence_features(graph), values, vectors)
        signed_hero = torch.tanh(logits).numpy()
        mask_f, _ = model_mask(entry, adjacency, signed_hero, tau_hero)
        runtime["hero_filter"] += time.perf_counter() - t
        results["hero_filter"].append(outcome(entry, mask_f))

        meta.append({"mention": mention, "one_sided": bool(one_sided),
                     "heterogeneous": entry["n_gold_entities"] > 1,
                     "recoverable": entry["recoverable"]})
    return results, meta, {k: 1000 * v / len(mentions) for k, v in runtime.items()}


def summarise(rows, meta, subset=None):
    keep = range(len(rows)) if subset is None else subset
    helped = sum(rows[i]["helped"] for i in keep)
    hurt = sum(rows[i]["hurt"] for i in keep)
    changed = sum(rows[i]["changed"] for i in keep)
    recoverable = sum(meta[i]["recoverable"] for i in keep)
    return {"populations": len(list(keep)), "newly_correct": helped, "broken": hurt,
            "net": helped - hurt, "changed": changed,
            "harm_rate": hurt / changed if changed else 0.0,
            "precision": helped / changed if changed else 0.0,
            "recall_recoverable": helped / recoverable if recoverable else 0.0,
            "f1": (BASELINE_CORRECT + helped - hurt) / TOTAL}
