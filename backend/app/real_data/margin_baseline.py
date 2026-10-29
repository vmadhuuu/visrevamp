"""Frozen pre-Phase-3 strongest-example/margin baseline for offline comparisons."""

from __future__ import annotations

from typing import Any

from app.schemas import AnnotationCase, BoundaryProposalRequest

from .discovery import (
    DeterministicTfidfRepresentationProvider,
    MultiSignalSimilarity,
    PatternCaseFeatures,
    _normalize,
    extract_pattern_features,
    pattern_config,
)


def _scalar(value: Any) -> str:
    # Auxiliary runtime evidence may never stringify arbitrary nested/evaluation dictionaries.
    return str(value) if isinstance(value, (str, int, float, bool)) else ""


def runtime_margin_features(case: AnnotationCase) -> PatternCaseFeatures:
    headers = [_scalar(value) for value in case.table_context.get("headers", [])]
    values = [_scalar(value) for value in case.row_context.get("values", [])]
    header = _scalar(case.column_context.get("header", ""))
    task = _scalar(case.dataset_metadata.get("annotation_type", "CEA")).upper()
    return PatternCaseFeatures(
        case_id=case.annotation_id,
        annotation_type=task,
        target_text=case.surface_value,
        normalized_target=_normalize(case.surface_value),
        semantic_context_text=" | ".join(
            value
            for value in [
                header,
                *headers,
                *[v for i, v in enumerate(values) if i != case.column_index],
            ]
            if value
        ),
        header_signature=_normalize(" ".join(headers)),
        structural_signature=f"{task}:{_normalize(header)}:{case.column_index}:{len(headers)}",
        current_prediction_signature=case.current_predicted_entity.entity_id
        if case.current_predicted_entity
        else "",
        candidate_signature=tuple(
            sorted(candidate.entity_id for candidate in case.candidate_entities)
        ),
    )


class _TeachingCosines:
    """Exact original semantic cosine, restricted to N by number-of-teachers storage."""

    def __init__(self, matrix, teachers: list[int]):
        self.columns = {teacher: column for column, teacher in enumerate(teachers)}
        self.values = (matrix @ matrix[teachers].T).toarray()

    def __getitem__(self, pair):
        left, right = pair
        return self.values[left, self.columns[right]]


class TeachingPairSimilarity(MultiSignalSimilarity):
    def __init__(self, features, teachers: list[int]):
        self.features = features
        self.weights = pattern_config()["similarity"]
        matrix, _ = DeterministicTfidfRepresentationProvider().fit(features)
        self.semantic = _TeachingCosines(matrix, teachers)


def _condition_matches(case: AnnotationCase, conditions: list[dict[str, Any]]) -> bool:
    for condition in conditions:
        field = str(condition.get("field", "")).casefold().replace("_", " ")
        operator = str(condition.get("operator", "equals")).casefold()
        expected = str(condition.get("value", "")).casefold()
        if "header" in field:
            observed = str(case.column_context.get("header", "")).casefold()
        elif "annotation" in field and "type" in field:
            observed = str(case.dataset_metadata.get("annotation_type", "")).casefold()
        elif "surface" in field or "target" in field:
            observed = case.surface_value.casefold()
        elif "table" in field:
            observed = case.table_id.casefold()
        else:
            continue
        if operator in {"equals", "eq", "is"} and observed != expected:
            return False
        if operator in {"contains", "includes"} and expected not in observed:
            return False
        if operator in {"not equals", "neq", "is not"} and observed == expected:
            return False
    return True


def strongest_example_margin(
    cases: list[AnnotationCase],
    request: BoundaryProposalRequest,
    *,
    teacher_pairs_only: bool = False,
) -> list[dict[str, Any]]:
    if not cases:
        return []
    positives = sorted(set(request.positive_example_ids))
    negatives = sorted(set(request.counterexample_ids))
    features = [
        runtime_margin_features(case) if teacher_pairs_only else extract_pattern_features(case)
        for case in cases
    ]
    indexes = {case.annotation_id: index for index, case in enumerate(cases)}
    similarity = (
        TeachingPairSimilarity(
            features, [indexes[identifier] for identifier in positives + negatives]
        )
        if teacher_pairs_only
        else MultiSignalSimilarity(features)
    )
    config = pattern_config()["proposal"]
    suggestions = []
    for index, case in enumerate(cases):
        if case.annotation_id in positives:
            suggestions.append(
                {
                    "case_id": case.annotation_id,
                    "suggestion": "likely_include",
                    "positive_similarity": 1.0,
                    "negative_similarity": None,
                    "margin": None,
                    "reason": "Human-marked positive example for this repair action.",
                    "similarity_components": {},
                }
            )
            continue
        if case.annotation_id in negatives:
            suggestions.append(
                {
                    "case_id": case.annotation_id,
                    "suggestion": "likely_exclude",
                    "positive_similarity": None,
                    "negative_similarity": 1.0,
                    "margin": None,
                    "reason": "Human-marked counterexample for this repair action.",
                    "similarity_components": {},
                }
            )
            continue
        positive_pairs = [similarity.pair(index, indexes[case_id]) for case_id in positives]
        negative_pairs = [similarity.pair(index, indexes[case_id]) for case_id in negatives]
        positive_best = max(positive_pairs, key=lambda item: item[0]) if positive_pairs else None
        negative_best = max(negative_pairs, key=lambda item: item[0]) if negative_pairs else None
        positive_score = positive_best[0] if positive_best else None
        negative_score = negative_best[0] if negative_best else None
        margin = (
            positive_score - negative_score
            if positive_score is not None and negative_score is not None
            else None
        )
        suggestion = "unresolved"
        reason = "Evidence is too weak or mixed; keep human authorization unresolved."
        if not _condition_matches(case, request.contextual_conditions):
            reason = "The case does not satisfy the current contextual conditions."
        elif positive_score is not None and negative_score is not None:
            if (
                positive_score >= float(config["positive_similarity_threshold"])
                and margin is not None
                and margin >= float(config["margin_threshold"])
            ):
                suggestion, reason = (
                    "likely_include",
                    "Closer to positive examples than counterexamples under the configured multi-signal margin.",
                )
            elif (
                negative_score >= float(config["negative_similarity_threshold"])
                and margin is not None
                and margin <= -float(config["margin_threshold"])
            ):
                suggestion, reason = (
                    "likely_exclude",
                    "Closer to counterexamples than positive examples under the configured multi-signal margin.",
                )
        elif positive_score is not None and positive_score >= float(
            config["positive_only_threshold"]
        ):
            suggestion, reason = (
                "likely_include",
                "Strong similarity to a positive example; absence of counterexamples never implies exclusion.",
            )
        elif negative_score is not None and negative_score >= float(
            config["negative_only_threshold"]
        ):
            suggestion, reason = (
                "likely_exclude",
                "Strong similarity to a counterexample; absence of positives never implies inclusion.",
            )
        components = (positive_best or negative_best or (0.0, {}))[1]
        suggestions.append(
            {
                "case_id": case.annotation_id,
                "suggestion": suggestion,
                "positive_similarity": round(positive_score, 4)
                if positive_score is not None
                else None,
                "negative_similarity": round(negative_score, 4)
                if negative_score is not None
                else None,
                "margin": round(margin, 4) if margin is not None else None,
                "reason": reason,
                "similarity_components": {
                    key: round(value, 4) for key, value in components.items()
                },
            }
        )
    return suggestions
