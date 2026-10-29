"""Versioned semantic-policy representation (backend-only, mirrors policy_schema.json).

A policy governs repairs across populations and targets; it is never keyed by one surface
string or one QID. Versions are immutable: `revise()` returns a new version whose provenance
points at its parent. `PolicyStore` keeps every version on disk as JSON.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["historical_entity", "metonymy", "granularity", "compound_mention", "nil_convention", "reference_inconsistency", "other"]
Source = Literal["inferred", "explicit", "example_derived", "reviewer_supplied"]
Approval = Literal["draft", "proposed", "approved", "rejected", "superseded", "unresolved"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Example(Strict):
    occ_id: str
    mention: str
    context: str
    target: str
    target_label: str | None = None
    rejected_alternative: str | None = None
    split: str = "train"


class TargetRelation(Strict):
    from_kind: str = ""
    to_kind: str = ""
    relation: str = ""


class Evidence(Strict):
    derived_from_split: str = ""
    statistics: dict = Field(default_factory=dict)
    strength: Literal["strong", "moderate", "weak", "none"] = "none"


class Consequence(Strict):
    populations_affected: int = 0
    occurrences_changed: int = 0
    fixed_vs_reference: int = 0
    broken_vs_reference: int = 0
    wrong_to_wrong: int = 0
    computed_on: str = ""


class Provenance(Strict):
    created_at: str
    author: str
    parent_version: int | None = None
    note: str = ""


class Policy(Strict):
    policy_id: str = Field(pattern=r"^[a-z0-9_.-]+$")
    version: int = Field(ge=1)
    category: Category
    statement: str = Field(min_length=10)
    target_relation: TargetRelation = TargetRelation()
    applicable_context: list[str] = Field(min_length=1)
    exceptions: list[str] = Field(default_factory=list)
    conflict_resolution: str
    unresolved_choices: list[str] = Field(default_factory=list)
    source: Source
    rule_type: Literal["factual_linking_rule", "dataset_convention", "unresolved", "insufficient_reference"] = "dataset_convention"
    evidence: Evidence = Evidence()
    supporting_examples: list[Example] = Field(default_factory=list)
    contradicting_examples: list[Example] = Field(default_factory=list)
    approval_state: Approval
    affected_occurrence_ids: list[str] = Field(default_factory=list)
    consequence_summary: Consequence = Consequence()
    provenance: Provenance

    def revise(self, author: str, note: str, **changes) -> Policy:
        data = self.model_dump()
        data.update(changes)
        data["version"] = self.version + 1
        data["provenance"] = {"created_at": datetime.now(UTC).isoformat(), "author": author, "parent_version": self.version, "note": note}
        return Policy.model_validate(data)

    def with_consequences(self, affected: list[str], summary: dict) -> Policy:
        """Attach measured consequences; this records results and does not create a new rule version."""
        return self.model_copy(update={"affected_occurrence_ids": sorted(affected), "consequence_summary": Consequence(**summary)})

    def prompt_text(self) -> str:
        """Plain text given to an agent: rule, scope, exceptions, conflict handling (no examples)."""
        lines = [f"[{self.policy_id} v{self.version}] {self.statement}", "Applies when: " + "; ".join(self.applicable_context)]
        if self.exceptions:
            lines.append("Exceptions: " + "; ".join(self.exceptions))
        if self.unresolved_choices:
            lines.append("Not settled by the evidence: " + "; ".join(self.unresolved_choices))
        lines.append("If in conflict or unsure: " + self.conflict_resolution)
        return "\n".join(lines).replace("{", "(").replace("}", ")")


class PolicyStore:
    """All versions on disk: <root>/<policy_id>/v<version>.json."""

    def __init__(self, root: Path):
        self.root = root

    def save(self, policy: Policy) -> Path:
        path = self.root / policy.policy_id / f"v{policy.version}.json"
        if path.exists() and json.loads(path.read_text()) != json.loads(policy.model_dump_json()):
            raise FileExistsError(f"{path} exists with different content; create a new version instead")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(policy.model_dump_json(indent=1))
        return path

    def latest(self, policy_id: str) -> Policy:
        versions = sorted(self.root.joinpath(policy_id).glob("v*.json"), key=lambda p: int(p.stem[1:]))
        return Policy.model_validate_json(versions[-1].read_text())

    def all_latest(self) -> list[Policy]:
        return [self.latest(p.name) for p in sorted(self.root.iterdir()) if p.is_dir()]
