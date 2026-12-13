import pytest
from pydantic import ValidationError

from app.schemas.device import DeviceCreate, DeviceUpdate


def create_data(**changes):
    return {
        "name": "SNMP test device",
        "ip_address": "192.0.2.10",
        "device_type": "router",
        **changes,
    }


def test_new_device_requires_explicit_snmp_activation():
    device = DeviceCreate(**create_data())

    assert device.snmp_enabled is False
    assert device.snmp_port is None


@pytest.mark.parametrize("port", [1, 161, 1161, 65535])
def test_create_accepts_explicit_snmp_port(port):
    device = DeviceCreate(**create_data(snmp_enabled=True, snmp_port=port))

    assert device.snmp_enabled is True
    assert device.snmp_port == port


@pytest.mark.parametrize("port", [0, -1, 65536, True, 161.5, "161"])
@pytest.mark.parametrize("schema", [DeviceCreate, DeviceUpdate])
def test_invalid_snmp_port_is_rejected(schema, port):
    data = (
        create_data(snmp_port=port) if schema is DeviceCreate else {"snmp_port": port}
    )

    with pytest.raises(ValidationError):
        schema(**data)


@pytest.mark.parametrize("value", [None, 0, 1, "true", "false"])
@pytest.mark.parametrize("schema", [DeviceCreate, DeviceUpdate])
def test_activation_requires_a_boolean(schema, value):
    data = (
        create_data(snmp_enabled=value)
        if schema is DeviceCreate
        else {"snmp_enabled": value}
    )

    with pytest.raises(ValidationError):
        schema(**data)


def test_empty_update_does_not_change_snmp_settings():
    update = DeviceUpdate(name="Renamed")

    assert update.model_dump(exclude_unset=True) == {"name": "Renamed"}


def test_update_can_disable_snmp():
    update = DeviceUpdate(snmp_enabled=False)

    assert update.model_dump(exclude_unset=True) == {"snmp_enabled": False}


def test_update_can_reset_port_to_global_default():
    update = DeviceUpdate(snmp_port=None)

    assert update.model_dump(exclude_unset=True) == {"snmp_port": None}


def test_update_can_change_port_without_changing_activation():
    update = DeviceUpdate(snmp_port=1161)

    assert update.model_dump(exclude_unset=True) == {"snmp_port": 1161}
