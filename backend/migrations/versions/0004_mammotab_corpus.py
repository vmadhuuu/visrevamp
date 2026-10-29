"""Parquet-backed corpus annotation runs and review history.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

from app.db.models import CorpusAnnotationRun, CorpusBatchShard, CorpusCorrection

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    CorpusAnnotationRun.__table__.create(bind=bind, checkfirst=True)
    CorpusBatchShard.__table__.create(bind=bind, checkfirst=True)
    CorpusCorrection.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    CorpusCorrection.__table__.drop(bind=bind, checkfirst=True)
    CorpusBatchShard.__table__.drop(bind=bind, checkfirst=True)
    CorpusAnnotationRun.__table__.drop(bind=bind, checkfirst=True)
