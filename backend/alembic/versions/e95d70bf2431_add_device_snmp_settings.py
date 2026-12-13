"""Add per-device SNMP activation and port.

Revision ID: e95d70bf2431
Revises: d84c6fae1320
"""

import sqlalchemy as sa

from alembic import op

revision = "e95d70bf2431"
down_revision = "d84c6fae1320"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve collection for existing inventory.
    op.add_column(
        "devices",
        sa.Column(
            "snmp_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    # New inventory requires explicit SNMP activation.
    op.alter_column(
        "devices",
        "snmp_enabled",
        server_default=sa.false(),
        existing_type=sa.Boolean(),
        existing_nullable=False,
    )
    op.add_column(
        "devices",
        sa.Column("snmp_port", sa.Integer(), nullable=True),
    )
    op.create_check_constraint(
        "ck_devices_snmp_port",
        "devices",
        "snmp_port IS NULL OR (snmp_port >= 1 AND snmp_port <= 65535)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_devices_snmp_port", "devices", type_="check")
    op.drop_column("devices", "snmp_port")
    op.drop_column("devices", "snmp_enabled")
