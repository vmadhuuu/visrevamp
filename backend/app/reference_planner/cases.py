"""Read-only example cases built from recorded experiment data (see fixtures/*.json provenance)."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from .schemas import Case

FIXTURES = Path(__file__).parent / "fixtures"


@cache
def load_case(case_id: str) -> Case:
    path = FIXTURES / f"{case_id}.json"
    if not path.is_file() or path.parent != FIXTURES:
        raise KeyError(case_id)
    return Case.model_validate(json.loads(path.read_text()))


def case_ids() -> list[str]:
    return sorted(path.stem for path in FIXTURES.glob("*.json"))
