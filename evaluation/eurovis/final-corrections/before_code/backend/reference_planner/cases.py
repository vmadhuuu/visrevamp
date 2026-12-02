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


def provider_policy(case_id: str) -> tuple[bool, str]:
    """Whether this case's source text may be sent to an external model provider (contextual inference),
    with the reason. The dataset manifest states its licensing policy; a restricted dataset is sent only
    when the project authorizes it explicitly (REFERENCE_PROVIDER_AUTHORIZED_DATASETS)."""
    from app.core.config import get_settings

    manifest = dataset_manifest(case_id)
    if manifest is None:
        return False, "no dataset manifest states whether this source text may be sent to a provider"
    policy = manifest.get("provider_inference") or {}
    authorized = {d.strip() for d in get_settings().reference_provider_authorized_datasets.split(",") if d.strip()}
    if policy.get("allowed"):
        return True, policy.get("reason", "")
    if manifest["id"] in authorized:
        return True, f"explicitly authorized by the project (REFERENCE_PROVIDER_AUTHORIZED_DATASETS); manifest: {policy.get('reason', '')}"
    return False, policy.get("reason", "the dataset manifest does not allow sending its source text to a provider")
