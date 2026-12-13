"""Add persistent monitoring task execution state.

Revision ID: d84c6fae1320
Revises: c73b5e9d021f
"""

import sqlalchemy as sa

from alembic import op

revision = "d84c6fae1320"
down_revision = "c73b5e9d021f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monitoring_task_states",
        sa.Column("task_name", sa.String(80), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("attempted_count", sa.Integer(), nullable=False),
        sa.Column("succeeded_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED', 'EMPTY')",
            name="ck_monitoring_task_status",
        ),
        sa.CheckConstraint(
            "attempted_count >= 0 AND succeeded_count >= 0 AND failed_count >= 0",
            name="ck_monitoring_task_counts",
        ),
        sa.CheckConstraint(
            "succeeded_count + failed_count <= attempted_count",
            name="ck_monitoring_task_count_total",
        ),
        sa.CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="ck_monitoring_task_duration",
        ),
        sa.CheckConstraint(
            "consecutive_failures >= 0",
            name="ck_monitoring_task_failures",
        ),
    )


def downgrade() -> None:
    op.drop_table("monitoring_task_states")
