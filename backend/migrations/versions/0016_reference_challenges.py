"""Reviewer challenges of compiled outcomes and their proposed refinements (versioned).

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import ReferenceChallenge, ReferenceChallengeVersion

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # checkfirst: 0001 creates every table of the current models on a fresh database.
    bind = op.get_bind()
    ReferenceChallenge.__table__.create(bind=bind, checkfirst=True)
    ReferenceChallengeVersion.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("reference_challenge_versions")
    op.drop_table("reference_challenges")
