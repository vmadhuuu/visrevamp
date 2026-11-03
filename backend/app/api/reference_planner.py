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


def _disputed(c) -> int:
    """Mentions where some reference or AI prediction disagrees with the working annotation."""
    def disputed(o) -> bool:
        current = c.current(o).key()
        return any(label.key() != current for label in o.references.values()) or any(p.label.key() != current for p in o.predictions)
    return sum(disputed(o) for o in c.occurrences)


@router.get("/datasets")
def list_datasets() -> list[dict[str, Any]]:
    """The corpora the example cases come from, with their annotation versions and AI sources."""
    return load_datasets()


@router.get("/cases")
def list_cases() -> list[dict[str, Any]]:
    return [{"id": c.id, "title": c.title, "description": c.description, "working_reference": c.working_reference,
             "references": c.references, "occurrence_count": len(c.occurrences),
             "document_count": len({o.document_id for o in c.occurrences}), "dataset_id": dataset_of(c.id),
             "prediction_sources": sorted({p.source for o in c.occurrences for p in o.predictions}),
             "disputed_count": _disputed(c),
             "annotator_split_count": sum(1 for o in c.occurrences if o.panel and o.panel.disagreement != "none"),
             "annotator_splits": dict(Counter(o.panel.disagreement for o in c.occurrences
                                              if o.panel and o.panel.disagreement != "none"))}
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
