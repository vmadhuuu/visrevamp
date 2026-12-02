"""Versioned, append-only store of human annotation conventions (one ledger per planner case).

A convention is the reviewer's stated intent: recorded text that the planner never reads. Its
lifecycle mirrors the decision ledger (ledger.py, via versioned.py): every change writes a new
immutable version, writers name the version they edited, and undo appends a copy of the previous
version, so history is kept.

- draft: saved text, not authorized. A decision cannot cite it, and it cannot be interpreted.
- authorized: a reviewer authorized this exact text. Revising the text returns it to draft (and
  makes every interpretation of the earlier version stale).
- retracted: withdrawn; undo restores it.
- referenced (derived, never stored): authorized, and cited by at least one active saved decision.
  It says only that a decision names the convention; it is not compiled or verified execution
  (interpretations.py and compilation.py do that, separately).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.db.models import ReferenceConvention, ReferenceConventionVersion

from .ledger import DecisionConflictError, current_decisions
from .schemas import Convention, ConventionDraft
from .versioned import VersionedStore

STORE = VersionedStore(ReferenceConvention, ReferenceConventionVersion, "convention_id", "convention", "conv")


def _convention(row: ReferenceConvention, version: ReferenceConventionVersion, cited_by: list[str]) -> Convention:
    state = "referenced" if version.status == "authorized" and cited_by else version.status
    return Convention.model_validate({**version.payload, "id": row.id, "case_id": row.case_id, "version": version.version,
                                      "status": version.status, "created_at": version.created_at,
                                      "implemented_by": cited_by, "state": state})


def _citing(db: Session, case_id: str) -> dict[str, list[str]]:
    """Convention id -> the active saved decisions that cite it."""
    citing: dict[str, list[str]] = {}
    for decision in current_decisions(db, case_id):
        if decision.status == "active" and decision.convention_id:
            citing.setdefault(decision.convention_id, []).append(decision.id)
    return citing


def _view(db: Session, row: ReferenceConvention, version: ReferenceConventionVersion) -> Convention:
    return _convention(row, version, _citing(db, row.case_id).get(row.id, []))


def get_convention(db: Session, convention_id: str) -> Convention:
    row = STORE.row(db, convention_id)
    return _view(db, row, STORE.current(db, row))


def create_convention(db: Session, case_id: str, draft: ConventionDraft) -> Convention:
    """Save a convention as a draft: recorded text, not authorized."""
    row, item = STORE.create(db, payload=draft.model_dump(mode="json"), status="draft", actor=draft.actor,
                             reason="drafted", case_id=case_id)
    return _view(db, row, item)


def revise_convention(db: Session, convention_id: str, expected_version: int, draft: ConventionDraft, reason: str) -> Convention:
    """New text is a new draft: an authorization covers the text that was authorized, not its edits."""
    row = STORE.row(db, convention_id)
    if row.status == "retracted":
        raise DecisionConflictError("A retracted convention cannot be revised; undo the retraction or write a new one")
    item = STORE.append(db, row, payload=draft.model_dump(mode="json"), status="draft", action="revised",
                        actor=draft.actor, reason=reason, expected_version=expected_version)
    return _view(db, row, item)


def authorize_convention(db: Session, convention_id: str, expected_version: int, actor: str, reason: str) -> Convention:
    row, item = STORE.transition(db, convention_id, expected_version, status="authorized", action="authorized",
                                 actor=actor, reason=reason, allowed_from={"draft"})
    return _view(db, row, item)


def retract_convention(db: Session, convention_id: str, expected_version: int, actor: str, reason: str) -> Convention:
    """Withdraw a convention. Decisions citing it stay as saved (they are what executes) and keep the citation."""
    row, item = STORE.transition(db, convention_id, expected_version, status="retracted", action="retracted",
                                 actor=actor, reason=reason, allowed_from={"draft", "authorized"})
    return _view(db, row, item)


def revert_convention(db: Session, convention_id: str, expected_version: int, actor: str, reason: str) -> Convention:
    row, item = STORE.revert(db, convention_id, expected_version, actor, reason)
    return _view(db, row, item)


def current_conventions(db: Session, case_id: str) -> list[Convention]:
    citing = _citing(db, case_id)
    return [_convention(row, STORE.current(db, row), citing.get(row.id, []))
            for row in STORE.rows(db, ReferenceConvention.case_id == case_id)]


def convention_history(db: Session, convention_id: str) -> list[dict[str, Any]]:
    return STORE.history(db, convention_id, "convention")
