from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    IPvAnyAddress,
    StrictBool,
    field_validator,
)

from app.models.device import DeviceStatus


class DeviceBase(BaseModel):
    snmp_enabled: StrictBool = False
    snmp_port: int | None = Field(default=None, ge=1, le=65535, strict=True)

    name: str
    ip_address: IPvAnyAddress
    hostname: str | None = None
    device_type: str
    location: str | None = None


class DeviceCreate(DeviceBase):
    status: DeviceStatus = DeviceStatus.UNKNOWN


class DeviceUpdate(BaseModel):
    snmp_enabled: StrictBool | None = None
    snmp_port: int | None = Field(default=None, ge=1, le=65535, strict=True)

    @field_validator("snmp_enabled")
    @classmethod
    def reject_null_snmp_enabled(cls, value):
        if value is None:
            raise ValueError("snmp_enabled cannot be null")
        return value

    name: str | None = None
    ip_address: str | None = None
    hostname: str | None = None
    device_type: str | None = None
    location: str | None = None
    status: DeviceStatus | None = None


class DeviceRead(DeviceBase):
    id: int
    status: DeviceStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
    )
