"""Authoritative metric definitions with no UI or web dependencies.

Given initial state S0, current state S, gold G:
benefit           = count(incorrect in S0 AND correct in S)
damage            = count(correct in S0 AND incorrect in S)
net_benefit       = benefit - damage
trusted_coverage  = fraction of annotations with a human-authorized status
(verified, repaired, preserved, nil)
unresolved        = count(status == deferred)
human_effort      = sum of cost-model weights over all reviewer actions
compute_cost      = sum of cost[call_type] over AI calls
accuracy          = fraction correct vs G
annotations_touched = count(status != untouched)
For every repair carrying a scope, log affected-set precision and recall against the gold
scope set, defined as: annotations in the region with the same normalized mention whose
gold label equals the correction being applied.
Also report net_benefit_per_effort_unit as a scalar.
The exact gold-free consequence facts in this module are the deployable layer used by the
application. The rejected risk estimator is retained only for reproducible negative analysis.
Functions that accept ``gold`` remain the simulation-only evaluation wrapper. Keeping these
layers here makes the definitions used by the UI and offline experiments auditable in one place
without exposing benchmark labels to runtime code.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

EstimationBasis = Literal["computed", "estimated", "unavailable"]


@dataclass(frozen=True)
class MetricValue:
    """A numeric result together with the provenance category the UI must display."""

    value: int | float | None
    basis: EstimationBasis


@dataclass(frozen=True)
class CoverageValue:
    count: MetricValue
    fraction: MetricValue


@dataclass(frozen=True)
class SimilaritySpread:
    minimum: MetricValue
    median: MetricValue
    maximum: MetricValue


@dataclass(frozen=True)
class ConsequenceFacts:
    """Gold-free, exactly computed facts for one proposed repair scope."""

    would_change: MetricValue
    exceptions: MetricValue
    explicitly_deferred: MetricValue
    unreviewed: MetricValue
    unchanged: MetricValue
    divergent_label: MetricValue
    nil_mismatch: MetricValue
    annotator_disagree: MetricValue
    similarity_spread: SimilaritySpread
    trusted_coverage_current: CoverageValue
    trusted_coverage_projected: CoverageValue
    trusted_coverage_corpus_current: CoverageValue
    trusted_coverage_corpus_projected: CoverageValue
    verification_calls: MetricValue
    compute_cost: MetricValue
    would_change_mask: tuple[bool, ...]
    unchanged_mask: tuple[bool, ...]
    exception_mask: tuple[bool, ...]
    explicitly_deferred_mask: tuple[bool, ...]
    unreviewed_mask: tuple[bool, ...]
    divergent_label_mask: tuple[bool, ...]
    nil_mismatch_mask: tuple[bool, ...]
    annotator_disagree_mask: tuple[bool, ...]


def _bounded(values: Sequence[float] | np.ndarray) -> np.ndarray:
    return np.clip(np.nan_to_num(np.asarray(values, dtype=float), nan=0.0), 0.0, 1.0)


def estimate_current_error_risk(
    *,
    candidate_counts: Sequence[float],
    top1_ranker_scores: Sequence[float],
    ranker_margins: Sequence[float],
    candidate_score_variances: Sequence[float],
    annotator_disagreements: Sequence[float],
    population_size: int,
) -> np.ndarray:
    """Return the rejected, non-deployed current-label error-risk heuristic.

    This function is retained only to reproduce the negative paper result. Across 84,907
    MAmmoTab25 annotations it produced 25.17% would-fix precision against a 24.30% error base rate,
    46.61% accuracy against a 75.70% majority baseline, and an inverted highest calibration bin
    (0.860 predicted risk versus 0.203 observed error). It is not deployed by the API or UI. See
    ``sim/analysis/results/consequence_estimator_validation.json`` for the frozen audit.
    """
    counts = np.nan_to_num(np.asarray(candidate_counts, dtype=float), nan=0.0)
    scarcity = np.where(counts <= 0, 1.0, 1.0 / np.sqrt(np.maximum(counts, 1.0)))
    top1_uncertainty = 1.0 - _bounded(top1_ranker_scores)
    margin_uncertainty = 1.0 - _bounded(ranker_margins)
    variance = _bounded(candidate_score_variances)
    disagreement = _bounded(annotator_disagreements)
    population_risk = min(1.0, np.log1p(max(0, population_size - 1)) / np.log(51.0))
    return np.clip(
        0.24 * scarcity
        + 0.24 * top1_uncertainty
        + 0.16 * margin_uncertainty
        + 0.11 * variance
        + 0.20 * disagreement
        + 0.05 * population_risk,
        0.0,
        1.0,
    )


def projection_contributions(
    error_risk: Sequence[float] | np.ndarray,
    context_similarities: Sequence[float] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Reproduce the rejected, non-deployed estimator's asymmetric contributions.

    This exists only for the validation analysis documented by
    ``sim/analysis/results/consequence_estimator_validation.json``.
    """
    risk = _bounded(error_risk)
    similarity = _bounded(context_similarities)
    return (
        risk * (0.5 + 0.5 * similarity),
        (1.0 - risk) * (1.0 - 0.75 * similarity),
    )


def compute_consequence_facts(
    *,
    current_predictions: Sequence[object],
    seed_current_prediction: object,
    proposed_correction: object,
    annotator_disagreements: Sequence[float],
    context_similarities: Sequence[float],
    population_size: int,
    would_change_positions: Iterable[int],
    unchanged_positions: Iterable[int] = (),
    exception_positions: Iterable[int] = (),
    current_authorized_include_positions: Iterable[int] = (),
    current_authorized_exclude_positions: Iterable[int] = (),
    authorized_include_positions: Iterable[int] = (),
    authorized_exclude_positions: Iterable[int] = (),
    explicitly_deferred_positions: Iterable[int] = (),
    corpus_size: int | None = None,
    corpus_current_authorized_count: int | None = None,
    corpus_projected_authorized_count: int | None = None,
    ai_calls: Iterable[Mapping[str, object]] = (),
    compute_costs: Mapping[str, float] | None = None,
) -> ConsequenceFacts:
    """Compute exact, gold-free scope composition and observable boundary evidence.

    The deployed View 6 path performs no correctness prediction. Divergent labels, NIL mismatch,
    annotator disagreement, and seed-context similarity are direct observations over members that
    would receive the correction. They are evidence for reviewer inspection, not verdicts about
    whether the proposed repair is correct.
    """
    n = len(current_predictions)
    arrays = [annotator_disagreements, context_similarities]
    if population_size != n or any(len(values) != n for values in arrays):
        raise ValueError("Consequence signal lengths must equal population_size")
    would_change = set(map(int, would_change_positions))
    unchanged = set(map(int, unchanged_positions))
    exceptions = set(map(int, exception_positions))
    explicit_deferred = set(map(int, explicitly_deferred_positions))
    all_supplied = would_change | unchanged | exceptions | explicit_deferred
    if any(position < 0 or position >= n for position in all_supplied):
        raise IndexError("Scope position is outside the annotation population")
    composition_scope = would_change | unchanged
    if (composition_scope & exceptions) or (composition_scope & explicit_deferred):
        raise ValueError("Scope composition categories must be disjoint")
    explicit_deferred -= exceptions
    unreviewed = set(range(n)) - composition_scope - exceptions - explicit_deferred

    predictions = np.asarray(current_predictions, dtype=object)
    disagreement = _bounded(annotator_disagreements)
    similarities = _bounded(context_similarities)
    change_array = np.asarray(sorted(would_change), dtype=int)
    divergent = {
        int(position)
        for position in change_array
        if predictions[position] != seed_current_prediction
    }
    correction_is_nil = str(proposed_correction) == "NIL"
    nil_mismatch = {
        int(position)
        for position in change_array
        if (str(predictions[position]) == "NIL") != correction_is_nil
    }
    disagreed = {int(position) for position in change_array if disagreement[position] > 0.0}
    spread_values = similarities[change_array] if len(change_array) else np.asarray([])

    def mask(positions: set[int]) -> tuple[bool, ...]:
        return tuple(index in positions for index in range(n))

    def spread_metric(value: float | None) -> MetricValue:
        return MetricValue(round(value, 4), "computed") if value is not None else MetricValue(None, "unavailable")

    current_authorized = set(map(int, current_authorized_include_positions)) | set(
        map(int, current_authorized_exclude_positions)
    )
    authorized = set(map(int, authorized_include_positions)) | set(
        map(int, authorized_exclude_positions)
    )
    projected_authorized = authorized | composition_scope
    costs = compute_costs or {}
    calls = list(ai_calls)
    computation_available = all(
        "cost" in call or str(call.get("call_type", "")) in costs for call in calls
    )
    computed_cost = compute_cost(calls, costs) if computation_available else None

    return ConsequenceFacts(
        would_change=MetricValue(len(would_change), "computed"),
        exceptions=MetricValue(len(exceptions), "computed"),
        explicitly_deferred=MetricValue(len(explicit_deferred), "computed"),
        unreviewed=MetricValue(len(unreviewed), "computed"),
        unchanged=MetricValue(len(unchanged), "computed"),
        divergent_label=MetricValue(len(divergent), "computed"),
        nil_mismatch=MetricValue(len(nil_mismatch), "computed"),
        annotator_disagree=MetricValue(len(disagreed), "computed"),
        similarity_spread=SimilaritySpread(
            minimum=spread_metric(float(np.min(spread_values)) if len(spread_values) else None),
            median=spread_metric(float(np.median(spread_values)) if len(spread_values) else None),
            maximum=spread_metric(float(np.max(spread_values)) if len(spread_values) else None),
        ),
        trusted_coverage_current=CoverageValue(
            MetricValue(len(current_authorized), "computed"),
            MetricValue(len(current_authorized) / n if n else 0.0, "computed"),
        ),
        trusted_coverage_projected=CoverageValue(
            MetricValue(len(projected_authorized), "computed"),
            MetricValue(len(projected_authorized) / n if n else 0.0, "computed"),
        ),
        trusted_coverage_corpus_current=CoverageValue(
            MetricValue(
                corpus_current_authorized_count
                if corpus_current_authorized_count is not None
                else len(current_authorized),
                "computed",
            ),
            MetricValue(
                (
                    corpus_current_authorized_count
                    if corpus_current_authorized_count is not None
                    else len(current_authorized)
                )
                / (corpus_size if corpus_size is not None else n)
                if (corpus_size if corpus_size is not None else n)
                else 0.0,
                "computed",
            ),
        ),
        trusted_coverage_corpus_projected=CoverageValue(
            MetricValue(
                corpus_projected_authorized_count
                if corpus_projected_authorized_count is not None
                else len(projected_authorized),
                "computed",
            ),
            MetricValue(
                (
                    corpus_projected_authorized_count
                    if corpus_projected_authorized_count is not None
                    else len(projected_authorized)
                )
                / (corpus_size if corpus_size is not None else n)
                if (corpus_size if corpus_size is not None else n)
                else 0.0,
                "computed",
            ),
        ),
        verification_calls=MetricValue(
            len(calls) if computation_available else None,
            "computed" if computation_available else "unavailable",
        ),
        compute_cost=MetricValue(
            round(computed_cost, 3) if computed_cost is not None else None,
            "computed" if computation_available else "unavailable",
        ),
        would_change_mask=mask(would_change),
        unchanged_mask=mask(unchanged),
        exception_mask=mask(exceptions),
        explicitly_deferred_mask=mask(explicit_deferred),
        unreviewed_mask=mask(unreviewed),
        divergent_label_mask=mask(divergent),
        nil_mismatch_mask=mask(nil_mismatch),
        annotator_disagree_mask=mask(disagreed),
    )


def benefit(initial: Iterable[object], current: Iterable[object], gold: Iterable[object]) -> int:
    """benefit = count(incorrect in S0 AND correct in S)"""
    initial, current, gold = map(np.asarray, (initial, current, gold))
    return int(np.sum((initial != gold) & (current == gold)))


def damage(initial: Iterable[object], current: Iterable[object], gold: Iterable[object]) -> int:
    """damage = count(correct in S0 AND incorrect in S)"""
    initial, current, gold = map(np.asarray, (initial, current, gold))
    return int(np.sum((initial == gold) & (current != gold)))


def net_benefit(
    initial: Iterable[object], current: Iterable[object], gold: Iterable[object]
) -> int:
    """net_benefit = benefit - damage"""
    return benefit(initial, current, gold) - damage(initial, current, gold)


def trusted_coverage(statuses: Iterable[str]) -> float:
    """trusted_coverage = fraction of annotations with a human-authorized status
    (verified, repaired, preserved, nil)"""
    statuses = np.asarray(list(statuses), dtype=object)
    return (
        float(np.mean(np.isin(statuses, ["verified", "repaired", "preserved", "nil"])))
        if len(statuses)
        else 0.0
    )


def unresolved(statuses: Iterable[str]) -> int:
    """unresolved = count(status == deferred)"""
    return int(np.sum(np.asarray(list(statuses), dtype=object) == "deferred"))


def human_effort(actions: Iterable[Mapping[str, object]]) -> float:
    """human_effort = sum of cost-model weights over all reviewer actions"""
    return float(sum(float(action.get("human_cost", 0.0)) for action in actions))


def compute_cost(
    calls: Iterable[Mapping[str, object]], costs: Mapping[str, float] | None = None
) -> float:
    """compute_cost = sum of cost[call_type] over AI calls"""
    costs = costs or {}
    return float(
        sum(float(call.get("cost", costs.get(str(call["call_type"]), 0.0))) for call in calls)
    )


def accuracy(current: Iterable[object], gold: Iterable[object]) -> float:
    """accuracy = fraction correct vs G"""
    current, gold = map(np.asarray, (current, gold))
    return float(np.mean(current == gold)) if len(gold) else 0.0


def annotations_touched(statuses: Iterable[str]) -> int:
    """annotations_touched = count(status != untouched)"""
    return int(np.sum(np.asarray(list(statuses), dtype=object) != "untouched"))


def affected_set_precision_recall(
    affected: Iterable[object], gold_scope: Iterable[object]
) -> tuple[float, float]:
    """For every repair carrying a scope, log affected-set precision and recall against the gold
    scope set, defined as: annotations in the region with the same normalized mention whose
    gold label equals the correction being applied."""
    affected, gold_scope = set(affected), set(gold_scope)
    overlap = len(affected & gold_scope)
    return overlap / len(affected) if affected else 0.0, overlap / len(
        gold_scope
    ) if gold_scope else 0.0


def net_benefit_per_effort_unit(net: int, effort: float) -> float:
    """Report net_benefit_per_effort_unit as a scalar."""
    return float(net / effort) if effort else 0.0
