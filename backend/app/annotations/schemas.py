from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KGLabel(StrictModel):
    uri: str
    label: str
    kg_source: Literal["wikidata", "dbpedia"]


class ScoredKGLabel(KGLabel):
    model_score: float = Field(ge=0, le=1)


class CTAEvidence(StrictModel):
    kind: Literal["header", "sampled_value", "row_context", "kg_type"]
    reference: str
    explanation: str


class CEAEvidence(StrictModel):
    kind: Literal[
        "surface_form",
        "column_context",
        "row_context",
        "entity_type",
        "entity_description",
    ]
    reference: str
    explanation: str


class CTAResponse(StrictModel):
    task_type: Literal["CTA"]
    target_column_id: str
    predicted_type: KGLabel
    alternative_types: list[ScoredKGLabel] = Field(default_factory=list)
    model_score: float = Field(ge=0, le=1)
    uncertainty: Literal["low", "medium", "high"]
    evidence: list[CTAEvidence] = Field(default_factory=list)
    conflicting_evidence: list[CTAEvidence] = Field(default_factory=list)
    requires_review: bool
    rationale: str


class CEAResponse(StrictModel):
    task_type: Literal["CEA"]
    annotation_task_id: str
    selected_candidate: KGLabel | None
    decision: Literal["selected", "ambiguous", "no_valid_candidate"]
    alternative_candidates: list[ScoredKGLabel] = Field(default_factory=list)
    model_score: float = Field(ge=0, le=1)
    uncertainty: Literal["low", "medium", "high"]
    evidence: list[CEAEvidence] = Field(default_factory=list)
    conflicting_evidence: list[CEAEvidence] = Field(default_factory=list)
    requires_review: bool
    rationale: str


class MammoCEAGroupPrediction(StrictModel):
    group_id: str
    selected_candidate: KGLabel | None
    decision: Literal["selected", "ambiguous", "no_valid_candidate"]
    alternative_candidates: list[ScoredKGLabel] = Field(default_factory=list)
    model_confidence: float = Field(ge=0, le=1)
    uncertainty: Literal["low", "medium", "high"]
    evidence: list[CEAEvidence] = Field(default_factory=list)
    conflicting_evidence: list[CEAEvidence] = Field(default_factory=list)
    requires_review: bool
    explanation: str


class MammoCEABatchResponse(StrictModel):
    task_type: Literal["CEA"]
    predictions: list[MammoCEAGroupPrediction]
