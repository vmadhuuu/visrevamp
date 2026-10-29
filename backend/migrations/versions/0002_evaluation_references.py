"""Separate benchmark answers from interactive annotations.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

from app.db.models import BenchmarkReference

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    BenchmarkReference.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    BenchmarkReference.__table__.drop(bind=op.get_bind(), checkfirst=True)
