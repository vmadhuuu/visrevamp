"""Add canonical provisional patterns for suspicious regions.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import ProvisionalPattern

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    ProvisionalPattern.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_index("ix_provisional_patterns_region_id", table_name="provisional_patterns")
    op.drop_table("provisional_patterns")
