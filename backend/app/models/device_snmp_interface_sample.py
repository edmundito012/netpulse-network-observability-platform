"""Persisted SNMP interface counter samples."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.sql import func

from app.models.base import Base


class DeviceSNMPInterfaceSample(Base):
    __tablename__ = "device_snmp_interface_samples"

    __table_args__ = (
        Index(
            "ix_snmp_interface_device_index_collected",
            "device_id",
            "interface_index",
            "collected_at",
        ),
        CheckConstraint(
            "interface_index > 0",
            name="ck_snmp_interface_positive_index",
        ),
        CheckConstraint(
            "oper_status BETWEEN 1 AND 7",
            name="ck_snmp_interface_oper_status",
        ),
        CheckConstraint(
            "in_octets BETWEEN 0 AND 18446744073709551615",
            name="ck_snmp_interface_in_octets",
        ),
        CheckConstraint(
            "out_octets BETWEEN 0 AND 18446744073709551615",
            name="ck_snmp_interface_out_octets",
        ),
    )

    id = Column(Integer, primary_key=True)
    device_id = Column(
        Integer,
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    interface_index = Column(Integer, nullable=False)
    description = Column(String, nullable=False)
    name = Column(String, nullable=False)
    oper_status = Column(Integer, nullable=False)
    in_octets = Column(Numeric(20, 0), nullable=False)
    out_octets = Column(Numeric(20, 0), nullable=False)
    agent_uptime_ticks = Column(Numeric(10, 0), nullable=True)
    discontinuity_ticks = Column(Numeric(10, 0), nullable=True)
    collected_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
