"""Add interface counter continuity metadata.

Revision ID: c73b5e9d021f
Revises: b62a4f8c910e
"""

import sqlalchemy as sa

from alembic import op

revision = "c73b5e9d021f"
down_revision = "b62a4f8c910e"
branch_labels = None
depends_on = None

TABLE = "device_snmp_interface_samples"


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column("agent_uptime_ticks", sa.Numeric(10, 0), nullable=True),
    )
    op.add_column(
        TABLE,
        sa.Column("discontinuity_ticks", sa.Numeric(10, 0), nullable=True),
    )


def downgrade() -> None:
    op.drop_column(TABLE, "discontinuity_ticks")
    op.drop_column(TABLE, "agent_uptime_ticks")
