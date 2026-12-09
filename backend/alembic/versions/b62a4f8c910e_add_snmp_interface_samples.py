"""Add SNMP interface counter samples.

Revision ID: b62a4f8c910e
Revises: e9b7c4a12d63
"""

import sqlalchemy as sa

from alembic import op

revision = "b62a4f8c910e"
down_revision = "e9b7c4a12d63"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_snmp_interface_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "device_id",
            sa.Integer(),
            sa.ForeignKey("devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("interface_index", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("oper_status", sa.Integer(), nullable=False),
        sa.Column("in_octets", sa.Numeric(20, 0), nullable=False),
        sa.Column("out_octets", sa.Numeric(20, 0), nullable=False),
        sa.Column(
            "collected_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "interface_index > 0",
            name="ck_snmp_interface_positive_index",
        ),
        sa.CheckConstraint(
            "oper_status BETWEEN 1 AND 7",
            name="ck_snmp_interface_oper_status",
        ),
        sa.CheckConstraint(
            "in_octets BETWEEN 0 AND 18446744073709551615",
            name="ck_snmp_interface_in_octets",
        ),
        sa.CheckConstraint(
            "out_octets BETWEEN 0 AND 18446744073709551615",
            name="ck_snmp_interface_out_octets",
        ),
    )
    op.create_index(
        "ix_snmp_interface_device_index_collected",
        "device_snmp_interface_samples",
        ["device_id", "interface_index", "collected_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_snmp_interface_device_index_collected",
        table_name="device_snmp_interface_samples",
    )
    op.drop_table("device_snmp_interface_samples")
