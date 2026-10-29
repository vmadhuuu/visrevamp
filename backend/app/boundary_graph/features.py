"""Explicit runtime whitelist. Unknown metadata and risk scores cannot enter the model."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from app.annotations.grouping import normalize_surface

# These are the only fields read, including inside otherwise unrestricted context dictionaries.
ALLOWED_FEATURE_FIELDS = {
    "case": (
        "annotation_id",
        "dataset_id",
        "surface_value",
        "column_index",
        "current_predicted_entity",
        "candidate_entities",
        "row_context",
        "column_context",
        "table_context",
        "dataset_metadata",
    ),
    "row_context": ("values",),
    "column_context": ("header",),
    "table_context": ("headers", "caption", "display_name"),
    "dataset_metadata": ("annotation_type", "prediction_status"),
    "entity": ("entity_id", "uri", "label"),
    "candidate": ("entity_id", "uri", "label", "description", "aliases", "types", "evidence"),
    "candidate_evidence": ("ranker_score", "retrieval_score"),
}
FEATURE_VERSION = "boundary-runtime-multiview-v1"


def _get(value: Any, key: str, default: Any = None) -> Any:
    return value.get(key, default) if isinstance(value, dict) else getattr(value, key, default)


def _text(value: Any, limit: int = 240) -> str:
    # Never stringify a nested mapping: that could serialize arbitrary evaluation metadata.
    if not isinstance(value, (str, int, float, bool)):
        return ""
    return " ".join(str(value).split())[:limit]


def _texts(value: Any, limit: int = 64) -> tuple[str, ...]:
    return tuple(_text(item) for item in value[:limit]) if isinstance(value, (list, tuple)) else ()


@dataclass(frozen=True)
class CandidateFeatures:
    entity_id: str
    label: str
    description: str
    aliases: tuple[str, ...]
    types: tuple[str, ...]
    score: float | None


@dataclass(frozen=True)
class RuntimeCaseFeatures:
    case_id: str
    dataset_id: str
    annotation_type: str
    mention: str
    normalized_mention: str
    column_name: str
    headers: tuple[str, ...]
    surrounding_pairs: tuple[tuple[str, str], ...]
    table_caption: str
    table_name: str
    prediction_id: str
    prediction_label: str
    prediction_state: str
    candidates: tuple[CandidateFeatures, ...]

    @property
    def semantic_text(self) -> str:
        parts = [f"Mention: {self.mention}", f"Column: {self.column_name}"]
        parts.extend(f"{header}: {value}" for header, value in self.surrounding_pairs)
        if self.table_caption:
            parts.append(f"Table caption: {self.table_caption}")
        if self.table_name:
            parts.append(f"Table name: {self.table_name}")
        return "\n".join(parts)

    @property
    def has_context(self) -> bool:
        return bool(self.schema_text or self.surrounding_pairs or self.table_caption)

    @property
    def schema_text(self) -> str:
        # Positional placeholders are structure, not semantic/schema-name agreement.
        return " ".join(
            text
            for text in (self.column_name, *self.headers)
            if text and not re.fullmatch(r"(?:col|column)\s*\d+", text, re.IGNORECASE)
        )


def runtime_features(case: Any) -> RuntimeCaseFeatures:
    row = _get(case, "row_context", {}) or {}
    column = _get(case, "column_context", {}) or {}
    table = _get(case, "table_context", {}) or {}
    metadata = _get(case, "dataset_metadata", {}) or {}
    task = _text(_get(metadata, "annotation_type", "CEA")).upper()
    task = {
        "ENTITY LINKING": "CEA",
        "CELL ENTITY ANNOTATION": "CEA",
        "COLUMN TYPE ANNOTATION": "CTA",
        "COLUMN TYPE": "CTA",
    }.get(task, task)
    headers = _texts(_get(table, "headers", []))
    values = _texts(_get(row, "values", []))
    index = int(_get(case, "column_index", 0))
    pairs = tuple(
        (headers[i] if i < len(headers) else f"column {i + 1}", text)
        for i, text in enumerate(values)
        if i != index and text
    )
    prediction = _get(case, "current_predicted_entity")
    prediction_id = _text(_get(prediction, "uri") or _get(prediction, "entity_id"))
    status = normalize_surface(_text(_get(metadata, "prediction_status", "")))
    state = (
        "nil"
        if prediction_id.upper() == "NIL"
        else "linked"
        if prediction_id
        else "nil"
        if status in {"nil", "unlinked"}
        else "unknown"
    )
    candidates = []
    for item in _get(case, "candidate_entities", []) or []:
        evidence = _get(item, "evidence", {}) or {}
        score = _get(evidence, "ranker_score", _get(evidence, "retrieval_score"))
        score = float(score) if isinstance(score, (int, float)) and math.isfinite(score) else None
        candidates.append(
            CandidateFeatures(
                entity_id=_text(_get(item, "uri") or _get(item, "entity_id")),
                label=_text(_get(item, "label")),
                description=_text(_get(item, "description")),
                aliases=tuple(sorted(set(_texts(_get(item, "aliases", []))))),
                types=tuple(sorted(set(_texts(_get(item, "types", []))))),
                score=score,
            )
        )
    candidates.sort(
        key=lambda item: (
            item.entity_id,
            item.label,
            item.description,
            item.aliases,
            item.types,
            item.score if item.score is not None else -math.inf,
        )
    )
    mention = _text(_get(case, "surface_value", ""), limit=4096)
    return RuntimeCaseFeatures(
        case_id=_text(_get(case, "annotation_id"), limit=4096),
        dataset_id=_text(_get(case, "dataset_id"), limit=4096),
        annotation_type=task,
        mention=mention,
        normalized_mention=normalize_surface(_get(case, "surface_value", "")),
        column_name=_text(_get(column, "header", headers[index] if index < len(headers) else "")),
        headers=headers,
        surrounding_pairs=pairs,
        table_caption=_text(_get(table, "caption")),
        table_name=_text(_get(table, "display_name")),
        prediction_id=prediction_id,
        prediction_label=_text(_get(prediction, "label")),
        prediction_state=state,
        candidates=tuple(candidates),
    )
