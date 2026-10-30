"""Versioned human authority decisions for the reference-aware repair planner.

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import ReferenceDecision, ReferenceDecisionVersion

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # checkfirst: 0001 creates every table of the current models on a fresh database.
    bind = op.get_bind()
    ReferenceDecision.__table__.create(bind=bind, checkfirst=True)
    ReferenceDecisionVersion.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("reference_decision_versions")
    op.drop_table("reference_decisions")
