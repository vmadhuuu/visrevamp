"""Shared paths, partitioning, answer-set logic, Wikidata access and the cost ledger.

This study audits *reference annotations*, so gold labels are the object of analysis and every
detector reads them. Experiment hygiene is enforced differently from Phases 1-2:

- Populations (conservative mention keys) are split by a hash into ``dev`` (detector development,
  threshold choice, sanity cases) and ``heldout`` (discovery claims). Every population examined in
  earlier VisRevamp work is forced into ``dev`` so it cannot be counted as a new discovery.
- Detector configurations are frozen in ``configs/detectors.json`` (hash recorded) before the
  held-out run.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
P1 = REPO / "experiments" / "general_entity_link_repair"
P2 = REPO / "experiments" / "policy_repair_phase2"
MAMMOTAB_DB = REPO / "backend" / "data" / "mammotab25" / "mammotab.duckdb"
DATA = ROOT / "data"
OUT = ROOT / "outputs"
CONFIGS = ROOT / "configs"
PROMPTS = ROOT / "prompts"
DATASETS = ("aida", "mammotab", "biodivtab", "toughtables")

sys.path.insert(0, str(P1 / "src"))
from common import (
    Wikidata,
    append_jsonl,
    conservative_key,
    qid,
    read_jsonl,
    stable_hash,
    write_json,
    write_jsonl,
)

__all__ = ["Wikidata", "append_jsonl", "conservative_key", "qid", "read_jsonl", "stable_hash", "write_json", "write_jsonl"]

# --------------------------------------------------------------------------------------------
# Partition
# --------------------------------------------------------------------------------------------

DEV_SHARE = 4  # 1 in 4 populations is dev


def previously_examined_keys() -> set[str]:
    """Population keys examined in Phase 1/2 or cited as VisRevamp failure examples (forced dev)."""
    keys = {
        "yugoslavia", "zairean", "zaire", "england", "tunbridge wells", "costa", "moscow", "panamanian", "turkish",
        "czech republic", "haitai", "nagorno-karabakh", "sweden", "bulgaria", "benin", "el salvador", "libyan",
        "rwandan", "hong kong", "oakland", "boston", "portugal", "dc-9-30", "russia", "washington",
    }
    for dataset in ("aida", "biodivtab", "toughtables"):
        path = P1 / "outputs" / "samples" / f"{dataset}.json"
        if path.exists():
            sample = json.loads(path.read_text())
            for name in ("populations_dev", "populations_heldout"):
                keys.update(p["population_key"] for p in sample.get(name, []))
    path = P2 / "outputs" / "eval" / "populations.json"
    if path.exists():
        keys.update(p["population_key"] for p in json.loads(path.read_text())["populations"])
    return keys


def partition(key: str, forced_dev: set[str]) -> str:
    if key in forced_dev:
        return "dev"
    digest = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    return "dev" if digest % DEV_SHARE == 0 else "heldout"


# --------------------------------------------------------------------------------------------
# Answers and keys
# --------------------------------------------------------------------------------------------

GENERIC_KEY = re.compile(r"^[\W\d_]*$|^(n/?a|tba|tbd|none|unknown|other|others|total|yes|no|[a-z])$")


def is_generic(key: str) -> bool:
    """Numbers, dates, punctuation, one-letter and placeholder strings are excluded from detection."""
    return bool(GENERIC_KEY.match(key)) or len(key) < 2


def answer_of(qids: list[str], nil: bool) -> str:
    """Canonical answer string: sorted acceptable QIDs, plus NIL if NIL is acceptable."""
    items = sorted(set(qids)) + (["NIL"] if nil else [])
    return "|".join(items) if items else "NIL"


def answer_set(answer: str) -> frozenset[str]:
    return frozenset(answer.split("|"))


def compatible(a: str, b: str) -> bool:
    return bool(answer_set(a) & answer_set(b))


def components(answers: list[str]) -> list[int]:
    """Union-find over answer strings: answers sharing any acceptable value form one target."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for answer in answers:
        items = sorted(answer_set(answer))
        for item in items[1:]:
            parent[find(item)] = find(items[0])
    roots = [find(min(answer_set(a))) for a in answers]
    ids = {r: i for i, r in enumerate(dict.fromkeys(roots))}
    return [ids[r] for r in roots]


# --------------------------------------------------------------------------------------------
# Cost ledger (this study only)
# --------------------------------------------------------------------------------------------

MODEL_CONFIG = json.loads((CONFIGS / "model.json").read_text())
LEDGER = OUT / "cost_ledger.jsonl"


def price_usd(usage: dict[str, int]) -> float:
    """Conservative: uncached input billed at the cache-write rate."""
    prices = MODEL_CONFIG["prices_per_million_usd"]
    cached = usage.get("cached_input_tokens", 0)
    uncached = max(0, usage.get("input_tokens", 0) - cached)
    return (uncached * prices["cache_write_input"] + cached * prices["cached_input"] + usage.get("output_tokens", 0) * prices["output"]) / 1e6


def total_spent() -> float:
    return round(sum(r.get("cost_usd", 0.0) for r in read_jsonl(LEDGER)), 6)


def openai_client() -> Any:
    from openai import OpenAI

    sys.path.insert(0, str(REPO / "backend"))
    from app.core.config import get_settings

    key = get_settings().openai_api_key or type(get_settings())(_env_file=str(REPO / "backend" / ".env")).openai_api_key
    if not key:
        raise SystemExit("Blocked: no OpenAI API key configured")
    return OpenAI(api_key=key, timeout=300, max_retries=2)


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text())
