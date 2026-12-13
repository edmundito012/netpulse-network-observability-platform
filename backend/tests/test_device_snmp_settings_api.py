from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import devices as module
from app.db.session import get_db
from app.models.user import UserRole

ROUTES = [
    ("GET", "/devices/3/snmp/system", "get_system_info"),
    ("POST", "/devices/3/snmp/system/snapshot", "get_system_info"),
    ("GET", "/devices/3/snmp/sysdescr", "get_sysdescr"),
]


@pytest.fixture
def api(monkeypatch):
    device = SimpleNamespace(
        id=3,
        ip_address="192.0.2.3",
        snmp_enabled=True,
        snmp_port=2161,
    )
    monkeypatch.setattr(module.DeviceRepository, "get_by_id", Mock(return_value=device))
    monkeypatch.setattr(module.DeviceService, "get_device", Mock(return_value=device))

    system = AsyncMock(return_value={"sysname": "test-agent"})
    description = AsyncMock(return_value="Test SNMP agent")
    monkeypatch.setattr(module.SNMPService, "get_system_info", system)
    monkeypatch.setattr(module.SNMPService, "get_sysdescr", description)

    persist = Mock(return_value={"id": 17, "device_id": 3})
    monkeypatch.setattr(module.DeviceSNMPSystemSnapshotRepository, "create", persist)

    app = FastAPI()
    app.include_router(module.router)
    app.include_router(module.router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: object()

    user = SimpleNamespace(id=1, role=UserRole.ADMIN, is_active=True)
    for route in module.router.routes:
        dependant = getattr(route, "dependant", None)
        if dependant:
            for dependency in dependant.dependencies:
                if dependency.name == "current_user":
                    app.dependency_overrides[dependency.call] = lambda: user

    with TestClient(app) as client:
        yield client, device, system, description, persist


@pytest.mark.parametrize("method,path,service", ROUTES)
@pytest.mark.parametrize("prefix", ["", "/api/v1"])
def test_disabled_snmp_returns_conflict_without_polling(
    api, method, path, service, prefix
):
    client, device, system, description, persist = api
    device.snmp_enabled = False

    response = client.request(method, prefix + path)

    assert response.status_code == 409
    assert response.json() == {"detail": "SNMP is disabled for this device"}
    system.assert_not_awaited()
    description.assert_not_awaited()
    persist.assert_not_called()


@pytest.mark.parametrize("method,path,service", ROUTES)
@pytest.mark.parametrize("port", [None, 161, 2161])
def test_manual_snmp_passes_device_port(api, method, path, service, port):
    client, device, system, description, persist = api
    device.snmp_port = port

    response = client.request(method, path)

    assert response.status_code == 200
    reader = system if service == "get_system_info" else description
    reader.assert_awaited_once_with(
        ip_address="192.0.2.3",
        port=port,
    )
    if method == "POST":
        persist.assert_called_once()
    else:
        persist.assert_not_called()
