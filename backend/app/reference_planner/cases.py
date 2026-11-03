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


DATASETS = FIXTURES / "datasets"


@cache
def load_datasets() -> list[dict]:
    """Dataset manifests (fixtures/datasets/*.json, written by the fixture builder): which corpus
    each case comes from, its modality and split, its status, and its annotation versions
    (references) and AI prediction sources. Kept outside the case files, so case digests and
    bridged regions are unaffected."""
    return [json.loads(path.read_text()) for path in sorted(DATASETS.glob("*.json"))]


def dataset_manifest(case_id: str) -> dict | None:
    return next((d for d in load_datasets() if case_id in d.get("cases", [])), None)


def dataset_of(case_id: str) -> str | None:
    manifest = dataset_manifest(case_id)
    return manifest["id"] if manifest else None
