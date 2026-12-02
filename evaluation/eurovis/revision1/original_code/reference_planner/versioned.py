"""An append-only, version-checked store shared by the convention and interpretation ledgers.

The invariants are the decision ledger's (ledger.py): every change writes a new immutable version
row, a writer names the version it edited (a stale write raises DecisionConflictError), and undo
appends a copy of the previous version, so the version list is the item's provenance.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .ledger import DecisionConflictError, DecisionNotFoundError


def now() -> datetime:
    return datetime.now(UTC)


class VersionedStore:
    """`row_model` holds the current version and status; `version_model` one immutable row per
    version, linked by its `owner` column. `noun` names the item in errors."""

    def __init__(self, row_model: Any, version_model: Any, owner: str, noun: str, prefix: str) -> None:
        self.row_model, self.version_model, self.owner, self.noun, self.prefix = row_model, version_model, owner, noun, prefix

    def row(self, db: Session, item_id: str) -> Any:
        row = db.get(self.row_model, item_id)
        if row is None:
            raise DecisionNotFoundError(item_id)
        return row

    def version(self, db: Session, item_id: str, version: int) -> Any:
        item = db.scalar(select(self.version_model).where(
            getattr(self.version_model, self.owner) == item_id, self.version_model.version == version))
        if item is None:
            raise DecisionNotFoundError(f"{item_id} v{version}")
        return item

    def current(self, db: Session, row: Any) -> Any:
        return self.version(db, row.id, row.current_version)

    def append(self, db: Session, row: Any, *, payload: dict[str, Any], status: str, action: str, actor: str,
               reason: str, expected_version: int | None) -> Any:
        if expected_version is not None and row.current_version != expected_version:
            raise DecisionConflictError(
                f"Stale {self.noun} version {expected_version}; current version is {row.current_version}")
        version = (row.current_version + 1) if expected_version is not None else 1
        timestamp = now()
        item = self.version_model(id=f"{row.id}:v{version}", **{self.owner: row.id}, version=version, payload=payload,
                                  status=status, action=action, actor=actor, reason=reason,
                                  based_on_version=expected_version, created_at=timestamp)
        row.current_version, row.status, row.updated_at = version, status, timestamp
        db.add(item)
        try:
            db.commit()
        except IntegrityError as exc:  # a concurrent writer committed the same version first
            db.rollback()
            raise DecisionConflictError(f"{self.noun.capitalize()} {row.id} changed concurrently") from exc
        return item

    def create(self, db: Session, *, payload: dict[str, Any], status: str, actor: str, reason: str, **columns: Any) -> tuple[Any, Any]:
        timestamp = now()
        row = self.row_model(id=f"{self.prefix}_{uuid.uuid4().hex[:12]}", current_version=0, status=status,
                             created_at=timestamp, updated_at=timestamp, **columns)
        db.add(row)
        return row, self.append(db, row, payload=payload, status=status, action="created", actor=actor, reason=reason,
                                expected_version=None)

    def transition(self, db: Session, item_id: str, expected_version: int, *, status: str, action: str, actor: str,
                   reason: str, allowed_from: set[str]) -> tuple[Any, Any]:
        """A new version with the same payload and another status (authorize, approve, reject, retract)."""
        row = self.row(db, item_id)
        if row.status not in allowed_from:
            raise DecisionConflictError(f"A {row.status} {self.noun} cannot be {action}")
        payload = self.current(db, row).payload
        return row, self.append(db, row, payload=payload, status=status, action=action, actor=actor, reason=reason,
                                expected_version=expected_version)

    def revert(self, db: Session, item_id: str, expected_version: int, actor: str, reason: str) -> tuple[Any, Any]:
        """Undo the latest change by appending a copy of the previous version (history is kept)."""
        row = self.row(db, item_id)
        if row.current_version != expected_version:
            raise DecisionConflictError(
                f"Stale {self.noun} version {expected_version}; current version is {row.current_version}")
        if expected_version < 2:
            raise DecisionConflictError("Version 1 has no earlier version to revert to")
        previous = self.version(db, item_id, expected_version - 1)
        return row, self.append(db, row, payload=previous.payload, status=previous.status, action="reverted",
                                actor=actor, reason=reason, expected_version=expected_version)

    def rows(self, db: Session, *where: Any) -> list[Any]:
        return list(db.scalars(select(self.row_model).where(*where).order_by(self.row_model.created_at, self.row_model.id)).all())

    def history(self, db: Session, item_id: str, payload_key: str) -> list[dict[str, Any]]:
        self.row(db, item_id)
        versions = db.scalars(select(self.version_model).where(getattr(self.version_model, self.owner) == item_id)
                              .order_by(self.version_model.version)).all()
        return [{self.owner: getattr(v, self.owner), "version": v.version, "action": v.action, "status": v.status,
                 "actor": v.actor, "reason": v.reason, "based_on_version": v.based_on_version,
                 "created_at": v.created_at, payload_key: v.payload} for v in versions]
