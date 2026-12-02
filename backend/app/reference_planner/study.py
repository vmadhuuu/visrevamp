"""Usability-study sessions: start a case's governance from nothing.

A study session must begin from the same state for every participant, so a reset deletes the case's
conventions, interpretations, compilations, challenges and saved decisions together with their version
history. This is the one place where history is removed rather than appended to, so it runs only when
the server is started with STUDY_RESET_ENABLED=1 and the page asks for it explicitly (?study=fresh);
ordinary undo, revert and retract are unchanged and keep every version (docs/decisions.md 316).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    ReferenceChallenge,
    ReferenceChallengeVersion,
    ReferenceCompilation,
    ReferenceConvention,
    ReferenceConventionVersion,
    ReferenceDecision,
    ReferenceDecisionVersion,
    ReferenceInterpretation,
    ReferenceInterpretationVersion,
)

# The prepared convention each study case can start from (?study=prepared): the recorded walkthrough's exact
# convention, structured reading and accepted examples, so the recorded model and Wikidata answers replay.
PREPARED = {
    "reddit-el-people": Path(__file__).resolve().parents[2] / "tests/fixtures/conventions/contextual/reddit-el-people-walkthrough.json",
}


def prepared(case_id: str) -> dict[str, Any]:
    """The prepared convention, reading and examples of a study case; KeyError when the case has none."""
    spec = json.loads(PREPARED[case_id].read_text(encoding="utf-8"))
    return {"convention": spec["convention"], "body": spec["interpretation"], "examples": spec["examples"]}


# Children before parents (foreign keys): challenge and compilation rows cite interpretations, which cite conventions.
_ORDER = (
    (ReferenceChallenge, ReferenceChallengeVersion, ReferenceChallengeVersion.challenge_id),
    (ReferenceCompilation, None, None),
    (ReferenceInterpretation, ReferenceInterpretationVersion, ReferenceInterpretationVersion.interpretation_id),
    (ReferenceConvention, ReferenceConventionVersion, ReferenceConventionVersion.convention_id),
    (ReferenceDecision, ReferenceDecisionVersion, ReferenceDecisionVersion.decision_id),
)


def reset_case(db: Session, case_id: str) -> dict[str, int]:
    """Delete every governance record of one case (and only that case) in one transaction; returns the counts removed."""
    removed: dict[str, int] = {}
    for parent, child, key in _ORDER:
        ids = list(db.scalars(select(parent.id).where(parent.case_id == case_id)))
        if child is not None and key is not None:
            removed[child.__tablename__] = db.execute(delete(child).where(key.in_(ids))).rowcount if ids else 0
        removed[parent.__tablename__] = db.execute(delete(parent).where(parent.case_id == case_id)).rowcount
    db.commit()
    return removed
