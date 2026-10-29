"""Exploratory, label-blind second-teaching-case choices for frozen HarmonyGNN.

The first correction, graph, encoder and two-judgment budget are frozen. Only the
second case to ask the simulated reviewer about changes. Gold supplies that
reviewer's answer after a policy has selected its case, then scores the outcome.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "reproduce"))

from harmony_gnn import HarmonyGNN
from visrevamp_repair import (
    build_inference,
    harmony_mask,
    load_adjacency,
    prototype_support,
    support_from_scores,
)

from data import build, load_cache, load_split

PHASE47 = ROOT / "docs/benchmarks/phase47-final/results.json"
QUEUE = ROOT / "docs/benchmarks/phase48-view1-budget/results.json"
ARTIFACTS = ROOT / "reproduce/artifacts"
POLICIES = ("recorded", "teach_next_like", "probe_proposal", "degree_disagreement")


def normalized(values: np.ndarray) -> np.ndarray:
    peak = float(values.max(initial=0))
    return values / peak if peak > 0 else np.zeros_like(values)


def select_probes(entry: dict, adjacency, embedding: torch.Tensor) -> dict[str, int]:
    seed = int(entry["seed_index"])
    n = len(entry["ids"])
    baseline_second = next(
        index for index in entry["positives"] + entry["negatives"] if index != seed
    )
    pos = [seed]
    temporary = {**entry, "positives": pos, "negatives": []}
    signed = prototype_support(embedding, pos, [])
    support = support_from_scores(signed, pos, [], n)
    preliminary = build_inference(adjacency, support, pos, [])
    proposal = harmony_mask(temporary, adjacency, signed, 0.9)
    untaught = np.ones(n, dtype=bool)
    untaught[seed] = False
    uncertainty = 1 - np.abs(2 * support[:, 0] - 1)
    impact = np.asarray(adjacency @ (uncertainty * untaught)).ravel()
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    influence = normalized(impact)
    representation = normalized(degree)
    diversity = np.maximum(0, 1 - preliminary.positive_connection)
    score = (
        0.35 * uncertainty + 0.35 * influence + 0.20 * representation + 0.10 * diversity
    ) * np.where(proposal, 0.90, 1.0)

    def best(values: np.ndarray, allowed: np.ndarray) -> int:
        indices = np.flatnonzero(allowed)
        if not len(indices):
            return baseline_second
        return int(min(indices, key=lambda i: (-float(values[i]), entry["ids"][i])))

    connected = preliminary.positive_connection > 0
    possible = untaught & connected & (impact >= 0.1)
    predicted_different = ~entry["already"]
    return {
        "recorded": baseline_second,
        "teach_next_like": best(score, possible),
        "probe_proposal": best(score, possible & proposal),
        "degree_disagreement": best(
            representation * influence, untaught & connected & predicted_different
        ),
    }


def evaluate(entry: dict, adjacency, embedding: torch.Tensor, second: int) -> dict:
    seed = int(entry["seed_index"])
    pos = [seed, second] if entry["after_ok"][second] else [seed]
    neg = [] if entry["after_ok"][second] else [second]
    temporary = {**entry, "positives": pos, "negatives": neg}
    signed = prototype_support(embedding, pos, neg)
    changed = harmony_mask(temporary, adjacency, signed, 0.9) & ~entry["already"]
    helped = int((changed & entry["after_ok"] & ~entry["before_ok"]).sum())
    hurt = int((changed & entry["before_ok"] & ~entry["after_ok"]).sum())
    return {
        "second_index": second,
        "second_case_id": entry["ids"][second],
        "second_supports": bool(entry["after_ok"][second]),
        "changed": int(changed.sum()),
        "helped": helped,
        "hurt": hurt,
        "net": helped - hurt,
    }


def totals(rows: list[dict]) -> dict:
    return {
        name: sum(row[name] for row in rows)
        for name in ("changed", "helped", "hurt", "net")
    }


def main() -> None:
    cache = load_cache(ARTIFACTS / "cache.pkl")
    split = load_split(ROOT / "reproduce/split.json")
    phase47 = json.loads(PHASE47.read_text())["per_population"]
    queue = json.loads(QUEUE.read_text())["queue"]
    queue_keys = [row["population_key"] for row in queue]
    stats = torch.load(ARTIFACTS / "standardiser.pt", weights_only=True)
    probe = build(next(iter(cache)), cache)
    model = HarmonyGNN(probe["x"].shape[1], channels=128)
    model.load_state_dict(torch.load(ARTIFACTS / "harmony.pt", weights_only=True))
    model.eval()

    results: dict[str, dict] = {}
    with torch.no_grad():
        for index, mention in enumerate(sorted(cache), 1):
            entry = cache[mention]
            adjacency = load_adjacency(entry)
            graph = build(mention, cache)
            x = (graph["x"] - stats["mean"]) / stats["std"]
            embedding = model.embed(
                x, graph["edge_index"], graph["edge_weight"], graph["degree"]
            )
            choices = select_probes(entry, adjacency, embedding)
            outputs = {
                name: evaluate(entry, adjacency, embedding, second)
                for name, second in choices.items()
            }
            recorded = phase47[mention]["harmony_r1"]
            if any(
                outputs["recorded"][key] != recorded[key]
                for key in ("changed", "helped", "hurt")
            ):
                raise AssertionError(f"Frozen result mismatch: {mention}")
            results[mention] = {
                "split": split.get(mention),
                "size": len(entry["ids"]),
                "policies": outputs,
            }
            if index % 200 == 0:
                print(f"{index}/{len(cache)}", flush=True)

    summary = {}
    for policy in POLICIES:
        summary[policy] = {
            group: totals(
                [
                    row["policies"][policy]
                    for row in results.values()
                    if group == "all" or row["split"] == group
                ]
            )
            for group in ("development", "held_out", "all")
        }
        summary[policy]["queue_top10"] = totals(
            [
                results[key]["policies"][policy]
                for key in queue_keys[:10]
                if key in results
            ]
        )
        summary[policy]["queue_all17"] = totals(
            [results[key]["policies"][policy] for key in queue_keys if key in results]
        )
    (HERE / "results.json").write_text(
        json.dumps({"summary": summary, "per_population": results}, indent=2) + "\n"
    )
    for policy, groups in summary.items():
        print(policy, groups)


if __name__ == "__main__":
    main()
