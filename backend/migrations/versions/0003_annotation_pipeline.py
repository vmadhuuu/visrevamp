"""Persistent offline semantic annotation runs and tasks.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

from app.db.models import AnnotationRun, AnnotationTask, KGCandidateCache, ModelRequestCache

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AnnotationRun.__table__.create(bind=bind, checkfirst=True)
    AnnotationTask.__table__.create(bind=bind, checkfirst=True)
    KGCandidateCache.__table__.create(bind=bind, checkfirst=True)
    ModelRequestCache.__table__.create(bind=bind, checkfirst=True)

    with op.batch_alter_table("annotations") as batch:
        batch.add_column(sa.Column("annotation_run_id", sa.String(), nullable=True))
        batch.add_column(sa.Column("annotation_task_id", sa.String(), nullable=True))
        batch.add_column(sa.Column("conflicting_evidence", sa.JSON(), nullable=True))
        batch.add_column(
            sa.Column(
                "requires_review",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(sa.Column("prompt_version", sa.String(), nullable=True))
        batch.add_column(sa.Column("model_identifier", sa.String(), nullable=True))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key(
            "fk_annotations_annotation_run_id",
            "annotation_runs",
            ["annotation_run_id"],
            ["id"],
        )
        batch.create_foreign_key(
            "fk_annotations_annotation_task_id",
            "annotation_tasks",
            ["annotation_task_id"],
            ["id"],
        )
        batch.create_index(
            "ix_annotations_annotation_run_id", ["annotation_run_id"], unique=False
        )
        batch.create_index(
            "ix_annotations_annotation_task_id", ["annotation_task_id"], unique=False
        )
        batch.create_index(
            "ix_annotations_requires_review", ["requires_review"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("annotations") as batch:
        batch.drop_index("ix_annotations_requires_review")
        batch.drop_index("ix_annotations_annotation_task_id")
        batch.drop_index("ix_annotations_annotation_run_id")
        batch.drop_constraint(
            "fk_annotations_annotation_task_id", type_="foreignkey"
        )
        batch.drop_constraint("fk_annotations_annotation_run_id", type_="foreignkey")
        batch.drop_column("created_at")
        batch.drop_column("model_identifier")
        batch.drop_column("prompt_version")
        batch.drop_column("requires_review")
        batch.drop_column("conflicting_evidence")
        batch.drop_column("annotation_task_id")
        batch.drop_column("annotation_run_id")

    ModelRequestCache.__table__.drop(bind=op.get_bind(), checkfirst=True)
    KGCandidateCache.__table__.drop(bind=op.get_bind(), checkfirst=True)
    AnnotationTask.__table__.drop(bind=op.get_bind(), checkfirst=True)
    AnnotationRun.__table__.drop(bind=op.get_bind(), checkfirst=True)
