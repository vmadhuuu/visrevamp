"""Repair-boundary workspace persistence and interaction events.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

from app.db.models import (
    AnnotationCaseRecord,
    BoundaryInteractionEvent,
    RepairBoundary,
    RepairBoundaryProvenance,
    RepairBoundaryVersion,
    RiskRegion,
)

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AnnotationCaseRecord.__table__.create(bind=bind, checkfirst=True)
    RiskRegion.__table__.create(bind=bind, checkfirst=True)
    RepairBoundary.__table__.create(bind=bind, checkfirst=True)
    RepairBoundaryVersion.__table__.create(bind=bind, checkfirst=True)
    RepairBoundaryProvenance.__table__.create(bind=bind, checkfirst=True)
    BoundaryInteractionEvent.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    BoundaryInteractionEvent.__table__.drop(bind=bind, checkfirst=True)
    RepairBoundaryProvenance.__table__.drop(bind=bind, checkfirst=True)
    RepairBoundaryVersion.__table__.drop(bind=bind, checkfirst=True)
    RepairBoundary.__table__.drop(bind=bind, checkfirst=True)
    RiskRegion.__table__.drop(bind=bind, checkfirst=True)
    AnnotationCaseRecord.__table__.drop(bind=bind, checkfirst=True)
