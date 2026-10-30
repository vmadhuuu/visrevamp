"""Paths and shared helpers for the governance feasibility assessment.

The frozen experiments are imported read-only: `annotation_repair_feasibility/src` is put on the
path so its corpora, simulated reviewer, D1n propagator and Track A classifier are reused exactly.
Nothing here writes into another experiment's folders.

Reference labels are read for *analysis and scoring only*. No method input built here reads a
test-split reference label; the one policy rule that reads labels (gf_interventions.nil_inventory)
reads train/dev labels only, which stand in for a documented KB inventory.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parents[1]
OUT = ROOT / "outputs"
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"
ARF = REPO / "experiments" / "annotation_repair_feasibility"
GELR = REPO / "experiments" / "general_entity_link_repair"
M25 = REPO / "backend" / "data" / "mammotab25"
M25_BENCH = M25 / "benchmark" / "semtab-2025-round-1"
M25_GRASP = M25 / "external_baselines" / "adfr_grasp_published" / "predictions.parquet"

sys.path.insert(0, str(ARF / "src"))

NIL = "NIL"

# The five needs of the brief, in the order used to pick one primary need per disagreement.
NEEDS = ("contested reference", "policy / authority", "missing target", "scope / counterexample", "ordinary correction")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, default=_default) + "\n")


def _default(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, set | frozenset | tuple):
        return sorted(value)
    raise TypeError(type(value))


def norm(surface: str) -> str:
    """Conservative population key: case-folded, whitespace collapsed, outer punctuation stripped."""
    s = re.sub(r"\s+", " ", str(surface).casefold()).strip()
    return s.strip(" \"'`.,;:()[]{}")


def pct(n: float, d: float) -> float | None:
    return round(100 * n / d, 1) if d else None
