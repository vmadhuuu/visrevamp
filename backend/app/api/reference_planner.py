"""HTTP API of the reference-aware repair planner (prefix /api/reference-plans).

Reads and previews never write. Decisions are written only through the explicit create / revise /
revert / retract endpoints, each version-checked. Nothing here applies a repair to annotations.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.reference_planner.cases import case_ids, dataset_of, load_case, load_datasets
from app.reference_planner.context_map import load_context_map
from app.reference_planner.experimental.verification import verification_questions
from app.reference_planner.ledger import (
    DecisionConflictError,
    DecisionNotFoundError,
    create_decision,
    current_decisions,
    decision_history,
    retract_decision,
    revert_decision,
    revise_decision,
)
from app.reference_planner.planner import PlanningError, plan
from app.reference_planner.region_bridge import BridgeDriftError, ensure_region
from app.reference_planner.schemas import Case, Decision, DecisionDraft, Plan
from app.repair_boundaries.service import risk_region_dict

router = APIRouter(prefix="/api/reference-plans", tags=["reference planner"])


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_decisions: list[DecisionDraft] = Field(default_factory=list, max_length=50)
    include_saved: bool = True
    """Ignore these saved decisions in the preview (to see the plan without them)."""
    without_saved_ids: list[str] = Field(default_factory=list, max_length=500)


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: DecisionDraft
    """The occurrence View 3's draft was authored on: scope alternatives are anchored on it."""
    anchor_id: str = Field(min_length=1, max_length=500)
    without_saved_ids: list[str] = Field(default_factory=list, max_length=500)


class RevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    decision: DecisionDraft
    reason: str = Field(min_length=1, max_length=2000)


class VersionedAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    actor: str = Field(default="reviewer", min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=2000)


def _case(case_id: str) -> Case:
    try:
        return load_case(case_id)
    except KeyError as exc:
        raise HTTPException(404, f"Unknown reference-planner case {case_id!r}") from exc


def _errors(fn, *args):
    try:
        return fn(*args)
    except DecisionNotFoundError as exc:
        raise HTTPException(404, f"Decision not found: {exc}") from exc
    except DecisionConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except PlanningError as exc:
        raise HTTPException(422, str(exc)) from exc


def _disputed_occurrence(c, o) -> bool:
    """Some reference or AI prediction disagrees with the working annotation."""
    current = c.current(o).key()
    return any(label.key() != current for label in o.references.values()) or any(p.label.key() != current for p in o.predictions)


def _disputed(c) -> int:
    return sum(_disputed_occurrence(c, o) for o in c.occurrences)


@router.get("/datasets")
def list_datasets() -> list[dict[str, Any]]:
    """The corpora the example cases come from, with their annotation versions and AI sources."""
    return load_datasets()


@router.get("/datasets/{dataset_id}/context-map")
def context_map(dataset_id: str) -> dict[str, Any]:
    """View 1's label-blind context map (MiniLM + UMAP over mention text), precomputed offline by
    scripts/build_text_context_maps.py. Reading it never runs a model."""
    if dataset_id not in {d["id"] for d in load_datasets()}:
        raise HTTPException(404, f"Unknown dataset {dataset_id!r}")
    payload = load_context_map(dataset_id)
    if not payload:
        return {"dataset_id": dataset_id, "available": False, "reason": "Not built yet: run scripts/build_text_context_maps.py"}
    # Evidence is drawn ON the map (never used to place it): per review mention, its item, whether
    # any source disagrees with the annotation under review, whether annotators split, and how many
    # distinct targets are proposed.
    position = {i: (x, y) for i, x, y in zip(payload["review"]["ids"], payload["review"]["xs"], payload["review"]["ys"], strict=True)}
    points = []
    manifest = next(d for d in load_datasets() if d["id"] == dataset_id)
    for case_id in manifest["cases"]:
        c = load_case(case_id)
        for o in c.occurrences:
            if o.id not in position:
                continue
            current = c.current(o).key()
            proposed = {current, *(label.key() for label in o.references.values()), *(p.label.key() for p in o.predictions),
                        *(vote.label.key() for vote in (o.panel.votes if o.panel else []))}
            points.append({"id": o.id, "case_id": case_id, "x": position[o.id][0], "y": position[o.id][1],
                           "disputed": _disputed_occurrence(c, o),
                           "split": o.panel.disagreement if o.panel and o.panel.disagreement != "none" else None,
                           "targets": len(proposed)})
    return {**{k: v for k, v in payload.items() if k != "review"}, "available": True, "review": points}


@router.get("/cases")
def list_cases(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [{"id": c.id, "title": c.title, "description": c.description, "medium": c.medium, "working_reference": c.working_reference,
             "references": c.references, "occurrence_count": len(c.occurrences),
             "document_count": len({o.document_id for o in c.occurrences}), "dataset_id": dataset_of(c.id),
             "prediction_sources": sorted({p.source for o in c.occurrences for p in o.predictions}),
             "disputed_count": _disputed(c),
             "annotator_split_count": sum(1 for o in c.occurrences if o.panel and o.panel.disagreement != "none"),
             "annotator_splits": dict(Counter(o.panel.disagreement for o in c.occurrences
                                              if o.panel and o.panel.disagreement != "none")),
             # Saved, active reference decisions: the item's review status (nothing is applied).
             "decision_count": sum(d.status == "active" for d in current_decisions(db, c.id))}
            for c in map(load_case, case_ids())]


@router.get("/cases/{case_id}", response_model=Case)
def get_case(case_id: str) -> Case:
    return _case(case_id)


@router.post("/cases/{case_id}/region")
def open_case_region(case_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """The case as an ordinary review region (created once; idempotent). Writes the review
    population only: no repair boundary, no reference decision, no annotation change."""
    try:
        return risk_region_dict(db, ensure_region(db, _case(case_id)))
    except BridgeDriftError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/cases/{case_id}/decisions", response_model=list[Decision])
def list_decisions(case_id: str, db: Session = Depends(get_db)) -> list[Decision]:
    _case(case_id)
    return current_decisions(db, case_id)


@router.get("/cases/{case_id}/plan", response_model=Plan)
def saved_plan(case_id: str, db: Session = Depends(get_db)) -> Plan:
    return _errors(plan, _case(case_id), current_decisions(db, case_id))


@router.post("/cases/{case_id}/preview", response_model=Plan)
def preview_plan(case_id: str, request: PreviewRequest, db: Session = Depends(get_db)) -> Plan:
    """Plan saved decisions plus drafts. Read-only: nothing is stored or applied."""
    case = _case(case_id)
    saved = [d for d in current_decisions(db, case_id) if d.id not in request.without_saved_ids] if request.include_saved else []
    drafts = [Decision(**draft.model_dump(), id=f"draft-{index + 1}") for index, draft in enumerate(request.draft_decisions)]
    return _errors(plan, case, saved + drafts)


@router.post("/experimental/cases/{case_id}/verification-questions")
def experimental_verification_questions(case_id: str, request: VerificationRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """EXPERIMENTAL (decision-sensitive verification): a few questions whose answers change the most
    downstream outcomes of the draft, each answer planned counterfactually. Read-only: nothing is
    stored or applied; an answer only becomes a decision through View 3's draft."""
    case = _case(case_id)
    if request.anchor_id not in {o.id for o in case.occurrences}:
        raise HTTPException(422, f"Unknown occurrence {request.anchor_id!r}")
    saved = [d for d in current_decisions(db, case_id) if d.id not in request.without_saved_ids]
    return _errors(verification_questions, case, saved, request.draft, request.anchor_id)


@router.post("/cases/{case_id}/decisions", response_model=Decision, status_code=201)
def save_decision(case_id: str, draft: DecisionDraft, db: Session = Depends(get_db)) -> Decision:
    _case(case_id)
    return _errors(create_decision, db, case_id, draft)


@router.patch("/decisions/{decision_id}", response_model=Decision)
def revise(decision_id: str, request: RevisionRequest, db: Session = Depends(get_db)) -> Decision:
    return _errors(revise_decision, db, decision_id, request.expected_version, request.decision, request.reason)


@router.post("/decisions/{decision_id}/revert", response_model=Decision)
def revert(decision_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Decision:
    return _errors(revert_decision, db, decision_id, request.expected_version, request.actor, request.reason)


@router.post("/decisions/{decision_id}/retract", response_model=Decision)
def retract(decision_id: str, request: VersionedAction, db: Session = Depends(get_db)) -> Decision:
    return _errors(retract_decision, db, decision_id, request.expected_version, request.actor, request.reason)


@router.get("/decisions/{decision_id}/versions")
def versions(decision_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return _errors(decision_history, db, decision_id)
