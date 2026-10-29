"""Evaluation pools, label-blind seed ordering, and the SIMULATED reviewer.

The simulated reviewer answers each selected seed with the benchmark reference label. It is an
oracle simulation of expert feedback, not a human study, and it inherits every reference-label
error. A reference that cannot be trusted (AIDA titles with no Wikidata mapping) is answered
"defer".

Seed order is fixed per trial and nested across budgets (budget N uses the first N seeds), so
larger budgets only add judgments. Selection never reads gold.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GOLD, NIL
from features import mentions

LLM_POOL_POPULATIONS = 20
LLM_POOL_SIZE_RANGE = (3, 15)
POOL_SEED = 2026


def population_table(ds: str, split: str) -> pd.DataFrame:
    m = mentions(ds)
    m = m[m.split == split].copy()
    m["pop_size"] = m.groupby("key").mention_id.transform("size")
    return m


def pool(ds: str, split: str, kind: str) -> pd.DataFrame:
    """'full': every mention in a population of size >= 2.
    'llm': 20 label-blind randomly sampled populations of size 3-15 (the paid-arm pool)."""
    m = population_table(ds, split)
    m = m[m.pop_size >= 2]
    if kind == "full":
        return m.reset_index(drop=True)
    keys = sorted(m[(m.pop_size >= LLM_POOL_SIZE_RANGE[0]) & (m.pop_size <= LLM_POOL_SIZE_RANGE[1])].key.unique())
    chosen = random.Random(POOL_SEED).sample(keys, min(LLM_POOL_POPULATIONS, len(keys)))
    return m[m.key.isin(chosen)].reset_index(drop=True)


def seed_order(frame: pd.DataFrame, seed: int) -> list[str]:
    """Populations drawn without replacement with probability proportional to size (Efraimidis-
    Spirakis keys), then round-robin: one random member per population per round."""
    rng = random.Random(seed)
    members = {k: sorted(g.mention_id) for k, g in frame.groupby("key")}
    for ids in members.values():
        rng.shuffle(ids)
    order_keys = sorted(members, key=lambda k: -(rng.random() ** (1.0 / len(members[k]))))
    order: list[str] = []
    for round_ in range(max(len(v) for v in members.values())):
        order += [members[k][round_] for k in order_keys if round_ < len(members[k])]
    return order


@dataclass
class Judgment:
    mention_id: str
    verdict: str  # "confirm" (current label right) | "correct" (label given) | "defer"
    label: str | None


@dataclass
class Reviewer:
    """Simulated expert: answers from reference labels. Counts every question it is asked."""

    ds: str
    asked: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        gold = pd.read_parquet(GOLD / self.ds / "gold.parquet")
        self._gold = dict(zip(gold.mention_id, gold.gold, strict=True))

    def judge(self, mention_id: str, current: str) -> Judgment:
        self.asked.append(mention_id)
        label = self._gold[mention_id]
        if label == "UNMAPPED":
            return Judgment(mention_id, "defer", None)
        return Judgment(mention_id, "confirm" if label == current else "correct", label)


def gold_labels(ds: str) -> dict[str, str]:
    """Evaluation only."""
    gold = pd.read_parquet(GOLD / ds / "gold.parquet")
    return dict(zip(gold.mention_id, gold.gold, strict=True))


__all__ = ["NIL", "Judgment", "Reviewer", "gold_labels", "pool", "seed_order"]
