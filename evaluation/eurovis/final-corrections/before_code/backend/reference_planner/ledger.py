"""Versioned, append-only store of human authority decisions.

Every change writes a new immutable version (created, revised, reverted, retracted); nothing is
updated in place, so the version list is the decision's provenance. Writers must name the version
they edited (`expected_version`); a stale write raises DecisionConflictError, mirroring the
repair-boundary invariants (transactional, version-checked, undo preserves history).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import ReferenceConvention, ReferenceDecision, ReferenceDecisionVersion

from .cases import load_case
from .planner import validate_decisions
from .schemas import Decision, DecisionDraft


class DecisionNotFoundError(KeyError):
    pass


class DecisionConflictError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def _decision(row: ReferenceDecision, version: ReferenceDecisionVersion) -> Decision:
    return Decision.model_validate({**version.payload, "id": row.id, "version": version.version,
                                    "status": version.status, "created_at": version.created_at})


def _version(db: Session, decision_id: str, version: int) -> ReferenceDecisionVersion:
    item = db.scalar(select(ReferenceDecisionVersion).where(
        ReferenceDecisionVersion.decision_id == decision_id, ReferenceDecisionVersion.version == version))
    if item is None:
        raise DecisionNotFoundError(f"{decision_id} v{version}")
    return item


def _row(db: Session, decision_id: str) -> ReferenceDecision:
    row = db.get(ReferenceDecision, decision_id)
    if row is None:
        raise DecisionNotFoundError(decision_id)
    return row


def _check(db: Session, case_id: str, decision_id: str, draft: DecisionDraft) -> None:
    validate_decisions(load_case(case_id), [Decision(**draft.model_dump(), id=decision_id)])
    # A decision may cite only an authorized convention of its own case (conventions.py).
    if draft.convention_id is not None:
        convention = db.get(ReferenceConvention, draft.convention_id)
        if convention is None or convention.case_id != case_id:
            raise DecisionNotFoundError(f"convention {draft.convention_id} in case {case_id}")
        if convention.status != "authorized":
            raise DecisionConflictError(
                f"Convention {draft.convention_id} is {convention.status}; a decision can cite only an authorized convention")


def _append(db: Session, row: ReferenceDecision, *, payload: dict[str, Any], status: str, action: str,
            actor: str, reason: str, expected_version: int | None) -> Decision:
    if expected_version is not None and row.current_version != expected_version:
        raise DecisionConflictError(
            f"Stale decision version {expected_version}; current version is {row.current_version}")
    version = (row.current_version + 1) if expected_version is not None else 1
    timestamp = _now()
    item = ReferenceDecisionVersion(
        id=f"{row.id}:v{version}", decision_id=row.id, version=version, payload=payload, status=status,
        action=action, actor=actor, reason=reason, based_on_version=expected_version, created_at=timestamp)
    row.current_version, row.status, row.updated_at = version, status, timestamp
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:  # a concurrent writer committed the same version first
        db.rollback()
        raise DecisionConflictError(f"Decision {row.id} changed concurrently") from exc
    return _decision(row, item)


def create_decision(db: Session, case_id: str, draft: DecisionDraft) -> Decision:
    decision_id = f"dec_{uuid.uuid4().hex[:12]}"
    _check(db, case_id, decision_id, draft)
    timestamp = _now()
    row = ReferenceDecision(id=decision_id, case_id=case_id, current_version=0, status="active",
                            created_at=timestamp, updated_at=timestamp)
    db.add(row)
    return _append(db, row, payload=draft.model_dump(mode="json"), status="active", action="created",
                   actor=draft.actor, reason=draft.rationale, expected_version=None)


def revise_decision(db: Session, decision_id: str, expected_version: int, draft: DecisionDraft, reason: str) -> Decision:
    row = _row(db, decision_id)
    if row.status == "retracted":
        raise DecisionConflictError("A retracted decision cannot be revised; create a new one")
    _check(db, row.case_id, decision_id, draft)
    return _append(db, row, payload=draft.model_dump(mode="json"), status="active", action="revised",
                   actor=draft.actor, reason=reason, expected_version=expected_version)


def revert_decision(db: Session, decision_id: str, expected_version: int, actor: str, reason: str) -> Decision:
    """Undo the latest change by appending a copy of the previous version (history is kept).

    Undoing a retraction re-activates the decision; undoing an undo re-applies the undone change.
    """
    row = _row(db, decision_id)
    if row.current_version != expected_version:
        raise DecisionConflictError(
            f"Stale decision version {expected_version}; current version is {row.current_version}")
    if expected_version < 2:
        raise DecisionConflictError("Version 1 has no earlier version to revert to")
    previous = _version(db, decision_id, expected_version - 1)
    return _append(db, row, payload=previous.payload, status=previous.status, action="reverted",
                   actor=actor, reason=reason, expected_version=expected_version)


def retract_decision(db: Session, decision_id: str, expected_version: int, actor: str, reason: str) -> Decision:
    row = _row(db, decision_id)
    if row.status == "retracted":
        raise DecisionConflictError("Decision is already retracted")
    current = _version(db, decision_id, row.current_version)
    return _append(db, row, payload=current.payload, status="retracted", action="retracted",
                   actor=actor, reason=reason, expected_version=expected_version)


def current_decisions(db: Session, case_id: str) -> list[Decision]:
    rows = db.scalars(select(ReferenceDecision).where(ReferenceDecision.case_id == case_id)
                      .order_by(ReferenceDecision.created_at, ReferenceDecision.id)).all()
    return [_decision(row, _version(db, row.id, row.current_version)) for row in rows]


def decision_history(db: Session, decision_id: str) -> list[dict[str, Any]]:
    _row(db, decision_id)
    versions = db.scalars(select(ReferenceDecisionVersion).where(ReferenceDecisionVersion.decision_id == decision_id)
                          .order_by(ReferenceDecisionVersion.version)).all()
    return [{"decision_id": v.decision_id, "version": v.version, "action": v.action, "status": v.status,
             "actor": v.actor, "reason": v.reason, "based_on_version": v.based_on_version,
             "created_at": v.created_at, "decision": v.payload} for v in versions]
