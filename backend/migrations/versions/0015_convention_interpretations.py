"""Structured convention interpretations (versioned) and their compilations (KG snapshots).

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

from alembic import op

from app.db.models import ReferenceCompilation, ReferenceInterpretation, ReferenceInterpretationVersion

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # checkfirst: 0001 creates every table of the current models on a fresh database.
    bind = op.get_bind()
    ReferenceInterpretation.__table__.create(bind=bind, checkfirst=True)
    ReferenceInterpretationVersion.__table__.create(bind=bind, checkfirst=True)
    ReferenceCompilation.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("reference_compilations")
    op.drop_table("reference_interpretation_versions")
    op.drop_table("reference_interpretations")
