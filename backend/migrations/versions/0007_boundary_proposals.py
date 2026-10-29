"""Persist non-authorizing machine boundary proposals.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import BoundaryProposal

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    BoundaryProposal.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("boundary_proposals")
