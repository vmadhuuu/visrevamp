"""Persist action-specific repair opportunities.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import RepairOpportunity

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    RepairOpportunity.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("repair_opportunities")
