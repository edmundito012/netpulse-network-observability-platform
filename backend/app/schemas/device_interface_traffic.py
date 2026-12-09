"""Response schema for latest SNMP interface traffic."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class DeviceInterfaceTrafficRead(BaseModel):
    device_id: int
    interface_index: int
    name: str
    oper_status: int
    collected_at: datetime
    in_bps: Decimal | None
    out_bps: Decimal | None
    in_mbps: Decimal | None
    out_mbps: Decimal | None
    age_seconds: float = Field(ge=0)
    is_stale: bool
    timestamp_in_future: bool
