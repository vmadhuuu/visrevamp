"""Evaluation gold of the reference-planner cases, for offline evaluation only.

The review cases (app/reference_planner/fixtures) never contain a dataset's evaluation gold: the
fixture builders write it here instead (gold/reference_planner/<case>.json). Nothing reviewer-
visible and nothing the planner reads may import this module or open that directory; a test
(tests/test_gold_isolation.py) checks every module under app/ outside app/evaluation.

A gold file holds, per occurrence id, the withheld reference labels by source and, where a
dataset's gold is derived from an annotator panel, that panel.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.reference_planner.schemas import AnnotatorPanel, Label

GOLD_DIR = Path(__file__).parent / "gold" / "reference_planner"


def gold_case_ids() -> list[str]:
    return sorted(path.stem for path in GOLD_DIR.glob("*.json"))


def load_gold(case_id: str) -> dict:
    """{"sources": {name: label}, "labels": {occurrence id: {source: Label}}, "panels": {occurrence id: panel}}."""
    path = GOLD_DIR / f"{case_id}.json"
    if not re.fullmatch(r"[a-z0-9-]+", case_id) or not path.is_file():
        raise KeyError(case_id)
    raw = json.loads(path.read_text())
    return {"sources": raw["sources"],
            "labels": {oid: {s: Label.model_validate(label) for s, label in item.get("references", {}).items()}
                       for oid, item in raw["occurrences"].items()},
            "panels": {oid: AnnotatorPanel.model_validate(item["panel"])
                       for oid, item in raw["occurrences"].items() if "panel" in item}}
