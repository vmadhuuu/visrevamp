"""Versioned human annotation conventions for the reference-aware repair planner.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import ReferenceConvention, ReferenceConventionVersion

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # checkfirst: 0001 creates every table of the current models on a fresh database.
    bind = op.get_bind()
    ReferenceConvention.__table__.create(bind=bind, checkfirst=True)
    ReferenceConventionVersion.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("reference_convention_versions")
    op.drop_table("reference_conventions")
