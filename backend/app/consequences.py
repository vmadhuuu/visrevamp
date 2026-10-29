"""Runtime adapter for the simulation-owned consequence definitions."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.boundary_graph.runtime_observations import load_runtime_observations
from app.core.config import get_settings

# ``sim`` intentionally remains outside the backend package: it is the source of truth shared by
# the offline harness and runtime.  Local backend commands execute with ``backend/`` on sys.path,
# so make the repository package visible without copying any formulas into ``app``.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from sim import metrics  # noqa: E402
from sim.cost import CostModel  # noqa: E402
from sim.loaders.mammotab25 import POLICY_COLUMNS, PolicyView  # noqa: E402
from sim.scope import ScopeModels  # noqa: E402

COST_MODEL_PATH = REPOSITORY_ROOT / "sim/configs/cost_model.yaml"


@lru_cache(maxsize=1)
def mammotab_runtime() -> tuple[Any, ScopeModels]:
    dataset = load_runtime_observations(get_settings().mammotab_data_dir)
    return dataset, ScopeModels(dataset.observations)


def _positions(ids: Iterable[str], population_ids: list[str]) -> list[int]:
    by_id = {target_id: index for index, target_id in enumerate(population_ids)}
    return sorted({by_id[target_id] for target_id in ids if target_id in by_id})


def reviewer_action_costs(events: Iterable[Any], costs: CostModel) -> list[dict[str, float]]:
    """Translate immutable UI interaction events into simulation cost-model actions."""
    actions: list[dict[str, float]] = []
    for event in events:
        event_type = str(event.event_type)
        count = 1
        if event_type == "bulk_membership_changed":
            count = max(1, len((event.metadata_json or {}).get("case_ids", [])))
        if event_type == "case_inspected":
            name = "inspect"
        elif event_type == "positive_example_marked":
            name = "boundary_example"
        elif event_type == "counterexample_marked":
            name = "boundary_counterexample"
        elif event_type == "entity_correction_selected":
            name = "repair_authorize"
        elif event_type in {"case_membership_changed", "bulk_membership_changed"}:
            state = event.new_state or {}
            membership = state.get("membership")
            if membership is None and isinstance(state.get("cases"), dict):
                memberships = [
                    value.get("membership")
                    for value in state["cases"].values()
                    if isinstance(value, dict)
                ]
                for item in memberships:
                    mapped = {
                        "included": "repair_authorize",
                        "excluded": "preserve",
                        "deferred": "defer",
                    }.get(item)
                    if mapped:
                        actions.append({"human_cost": costs.action(mapped)})
                continue
            name = {
                "included": "repair_authorize",
                "excluded": "preserve",
                "deferred": "defer",
            }.get(membership, "")
            if not name:
                continue
        else:
            continue
        actions.extend({"human_cost": costs.action(name)} for _ in range(count))
    return actions


def mammotab_consequence(
    *,
    seed_annotation_id: str,
    proposed_label: str,
    current_authorized_include_ids: list[str],
    current_authorized_exclude_ids: list[str],
    authorized_include_ids: list[str],
    authorized_exclude_ids: list[str],
    deferred_ids: list[str],
    explicitly_deferred_ids: list[str],
    machine_proposed_include_ids: list[str],
    machine_flagged_conflict_ids: list[str],
    corpus_other_authorized_ids: list[str],
    interaction_events: Iterable[Any],
) -> dict[str, Any]:
    """Compute gold-free MAmmoTab25 consequence facts through ``sim.metrics`` and ``sim.scope``."""
    dataset, scopes = mammotab_runtime()
    prefix = "mammotab25:"

    def loader_id(runtime_id: str) -> str:
        return runtime_id.removeprefix(prefix)

    runtime_by_loader_id = {
        loader_id(runtime_id): runtime_id
        for runtime_id in (
            [seed_annotation_id]
            + current_authorized_include_ids
            + current_authorized_exclude_ids
            + authorized_include_ids
            + authorized_exclude_ids
            + deferred_ids
            + explicitly_deferred_ids
            + machine_proposed_include_ids
            + machine_flagged_conflict_ids
        )
    }
    uses_runtime_prefix = seed_annotation_id.startswith(prefix)
    payload = _consequence_from_frame(
        frame=dataset.observations,
        scopes=scopes,
        population_definition=(
            "Annotations sharing the seed's normalized mention in the simulation loader."
        ),
        corpus_size=len(dataset.observations),
        seed_annotation_id=loader_id(seed_annotation_id),
        proposed_label=proposed_label,
        current_authorized_include_ids=[
            loader_id(value) for value in current_authorized_include_ids
        ],
        current_authorized_exclude_ids=[
            loader_id(value) for value in current_authorized_exclude_ids
        ],
        authorized_include_ids=[loader_id(value) for value in authorized_include_ids],
        authorized_exclude_ids=[loader_id(value) for value in authorized_exclude_ids],
        deferred_ids=[loader_id(value) for value in deferred_ids],
        explicitly_deferred_ids=[loader_id(value) for value in explicitly_deferred_ids],
        machine_proposed_include_ids=[loader_id(value) for value in machine_proposed_include_ids],
        machine_flagged_conflict_ids=[loader_id(value) for value in machine_flagged_conflict_ids],
        corpus_other_authorized_ids=[loader_id(value) for value in corpus_other_authorized_ids],
        interaction_events=interaction_events,
    )
    for key in (
        "would_change_annotation_ids",
        "unchanged_annotation_ids",
        "exception_annotation_ids",
        "explicitly_deferred_annotation_ids",
        "unreviewed_annotation_ids",
        "divergent_label_annotation_ids",
        "nil_mismatch_annotation_ids",
        "annotator_disagree_annotation_ids",
    ):
        payload[key] = [
            runtime_by_loader_id.get(
                value,
                f"{prefix}{value}" if uses_runtime_prefix else value,
            )
            for value in payload[key]
        ]
    return payload


def _consequence_from_frame(
    *,
    frame: pd.DataFrame,
    scopes: ScopeModels,
    population_definition: str,
    corpus_size: int,
    seed_annotation_id: str,
    proposed_label: str,
    current_authorized_include_ids: list[str],
    current_authorized_exclude_ids: list[str],
    authorized_include_ids: list[str],
    authorized_exclude_ids: list[str],
    deferred_ids: list[str],
    explicitly_deferred_ids: list[str],
    machine_proposed_include_ids: list[str],
    machine_flagged_conflict_ids: list[str],
    corpus_other_authorized_ids: list[str],
    interaction_events: Iterable[Any],
) -> dict[str, Any]:
    matches = np.flatnonzero(frame["target_id"].astype(str).eq(seed_annotation_id).to_numpy())
    if not len(matches):
        raise KeyError(
            f"Seed annotation is not present in the runtime population: {seed_annotation_id}"
        )
    seed = int(matches[0])
    scope = scopes.authorized_boundary(
        seed,
        correction=proposed_label,
        authorized_include_ids=authorized_include_ids,
        authorized_exclude_ids=authorized_exclude_ids,
        deferred_ids=deferred_ids,
        machine_proposed_include_ids=machine_proposed_include_ids,
    )
    candidate_scope = scopes.authorized_boundary(
        seed,
        correction=None,
        authorized_include_ids=authorized_include_ids,
        authorized_exclude_ids=authorized_exclude_ids,
        deferred_ids=deferred_ids,
        machine_proposed_include_ids=machine_proposed_include_ids,
    )
    population, similarities = scopes.similarities(seed)
    population_ids = frame.loc[population, "target_id"].astype(str).tolist()
    local_by_global = {global_position: local for local, global_position in enumerate(population)}
    local_scope = [local_by_global[int(position)] for position in scope.indices]
    unchanged_scope = np.setdiff1d(candidate_scope.indices, scope.indices)
    local_unchanged = [local_by_global[int(position)] for position in unchanged_scope]
    population_frame = frame.loc[population]
    composition_local = sorted(set(local_scope) | set(local_unchanged))
    scope_ids = set(population_frame.iloc[composition_local]["target_id"].astype(str))
    corpus_other_authorized = set(corpus_other_authorized_ids)
    corpus_current_authorized_count = len(
        corpus_other_authorized
        | set(current_authorized_include_ids)
        | set(current_authorized_exclude_ids)
    )
    corpus_projected_authorized_count = len(
        corpus_other_authorized
        | set(authorized_include_ids)
        | set(authorized_exclude_ids)
        | scope_ids
    )
    cost_model = CostModel.from_yaml(COST_MODEL_PATH)
    authorized_ids = set(authorized_include_ids) | set(authorized_exclude_ids)
    machine_ids = (
        (set(machine_proposed_include_ids) | set(machine_flagged_conflict_ids))
        - authorized_ids
        - set(explicitly_deferred_ids)
    )
    machine_calls = [
        {"call_type": "verify"} for target_id in machine_ids if target_id in set(population_ids)
    ]
    projection = metrics.compute_consequence_facts(
        current_predictions=population_frame["predicted_entity_uri"].astype(str).tolist(),
        seed_current_prediction=str(frame.at[seed, "predicted_entity_uri"]),
        proposed_correction=proposed_label,
        annotator_disagreements=population_frame["system_disagreement"].astype(float).tolist(),
        context_similarities=similarities.tolist(),
        population_size=len(population),
        would_change_positions=local_scope,
        unchanged_positions=local_unchanged,
        exception_positions=_positions(authorized_exclude_ids, population_ids),
        current_authorized_include_positions=_positions(
            current_authorized_include_ids, population_ids
        ),
        current_authorized_exclude_positions=_positions(
            current_authorized_exclude_ids, population_ids
        ),
        authorized_include_positions=_positions(authorized_include_ids, population_ids),
        authorized_exclude_positions=_positions(authorized_exclude_ids, population_ids),
        explicitly_deferred_positions=_positions(explicitly_deferred_ids, population_ids),
        corpus_size=corpus_size,
        corpus_current_authorized_count=corpus_current_authorized_count,
        corpus_projected_authorized_count=corpus_projected_authorized_count,
        ai_calls=machine_calls,
        compute_costs=cost_model.compute,
    )
    payload = asdict(projection)
    masks = {
        name: payload.pop(f"{name}_mask")
        for name in (
            "would_change",
            "unchanged",
            "exception",
            "explicitly_deferred",
            "unreviewed",
            "divergent_label",
            "nil_mismatch",
            "annotator_disagree",
        )
    }
    payload["population"] = {
        "count": {"value": len(population), "basis": "computed"},
        "definition": population_definition,
    }
    for name, selected_mask in masks.items():
        payload[f"{name}_annotation_ids"] = [
            target_id
            for target_id, selected in zip(population_ids, selected_mask, strict=True)
            if selected
        ]
    payload["computation_cost_method"] = (
        "Optional reviewer-initiated verification: one verify call per unresolved machine proposal "
        "or conflict, priced from sim/configs/cost_model.yaml. The repair applies without these "
        "calls; deferring or excluding unresolved members costs nothing."
    )
    return payload


def runtime_consequence(
    *,
    records: Iterable[Any],
    corpus_size: int,
    seed_annotation_id: str,
    proposed_label: str,
    current_authorized_include_ids: list[str],
    current_authorized_exclude_ids: list[str],
    authorized_include_ids: list[str],
    authorized_exclude_ids: list[str],
    deferred_ids: list[str],
    explicitly_deferred_ids: list[str],
    machine_proposed_include_ids: list[str],
    machine_flagged_conflict_ids: list[str],
    corpus_other_authorized_ids: list[str],
    interaction_events: Iterable[Any],
) -> dict[str, Any]:
    """Adapt stored label-blind annotation snapshots to the simulation whitelist."""
    rows: list[dict[str, Any]] = []
    for record in records:
        candidates = record.candidate_entities or []
        scores = sorted(
            (
                float((candidate.get("evidence") or {}).get("ranker_score", 0.0))
                for candidate in candidates
            ),
            reverse=True,
        )
        risk = record.risk_signals or {}
        row_values = (record.row_context or {}).get("values", [])
        headers = (record.table_context or {}).get("headers", [])
        current = record.current_prediction or {}
        normalized_value = " ".join(str(record.surface_value).casefold().split())
        rows.append(
            {
                "target_id": record.id,
                "table_id": record.table_identifier,
                "row_index": record.row_index,
                "column_index": record.column_index,
                "raw_value": record.surface_value,
                "normalized_value": normalized_value,
                "normalized_header": str((record.column_context or {}).get("header", "")),
                "row_context": " | ".join(map(str, row_values)),
                "schema_context": " | ".join(map(str, headers)),
                "predicted_entity_uri": current.get("uri") or current.get("entity_id") or "NIL",
                "luna_predicted_entity_uri": current.get("uri")
                or current.get("entity_id")
                or "NIL",
                "luna_status": "runtime",
                "system_disagreement": float(risk.get("system_disagreement", 0.0)),
                "candidate_count": len(candidates),
                "top1_ranker_score": scores[0] if scores else 0.0,
                "ranker_margin": scores[0] - (scores[1] if len(scores) > 1 else 0.0) if scores else 0.0,
                "candidate_score_variance": float(np.var(scores)) if scores else 0.0,
                "grasp_group_id": str(risk.get("grasp_group_id", normalized_value)),
                "grasp_safe_to_propagate": bool(risk.get("grasp_safe_to_propagate", False)),
                "grasp_context_homogeneity": float(risk.get("grasp_context_homogeneity", 0.0)),
            }
        )
    if not rows:
        raise KeyError("The dataset has no runtime annotation population")
    frame = PolicyView(pd.DataFrame(rows).loc[:, POLICY_COLUMNS])
    return _consequence_from_frame(
        frame=frame,
        scopes=ScopeModels(frame),
        population_definition=("Stored runtime annotations sharing the seed's normalized mention."),
        corpus_size=corpus_size,
        seed_annotation_id=seed_annotation_id,
        proposed_label=proposed_label,
        current_authorized_include_ids=current_authorized_include_ids,
        current_authorized_exclude_ids=current_authorized_exclude_ids,
        authorized_include_ids=authorized_include_ids,
        authorized_exclude_ids=authorized_exclude_ids,
        deferred_ids=deferred_ids,
        explicitly_deferred_ids=explicitly_deferred_ids,
        machine_proposed_include_ids=machine_proposed_include_ids,
        machine_flagged_conflict_ids=machine_flagged_conflict_ids,
        corpus_other_authorized_ids=corpus_other_authorized_ids,
        interaction_events=interaction_events,
    )


def events_since(events: Iterable[Any], session_started_at: datetime | None) -> list[Any]:
    if session_started_at is None:
        return list(events)
    start = (
        session_started_at if session_started_at.tzinfo else session_started_at.replace(tzinfo=UTC)
    )
    return [
        event
        for event in events
        if (
            event.occurred_at if event.occurred_at.tzinfo else event.occurred_at.replace(tzinfo=UTC)
        )
        >= start
    ]
